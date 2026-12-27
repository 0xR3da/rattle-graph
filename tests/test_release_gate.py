"""The release gate has to refuse all but the listed archives, and to hand Bazel only the bytes that it checked.

Bazel, git, grep and lscpu are stand-ins here, and each archive is made up in a temporary folder. So these tests
check no proof, and say nothing of the real archives.
"""

import base64
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GATE = ROOT / "ci" / "release"
MIRROR = ROOT / "ci" / "consumer"
WORKFLOWS = ROOT / ".github" / "workflows"
MODULES = ("rattle_graph", "rattle_linalg")
COMMIT = "3237c1496bb7566637d2bacf51c67d8c984d4e56"

# Each notes its call, or answers from the variables that `GateCase.check` sets.
STAND_INS = {
    "bazel": r"""
if [ "$*" = --version ]; then echo "$STUB_VERSION"; exit; fi
echo "$PWD $*" >> "$STUB_LOG"
for word; do
  case $word in --registry=file://*) cp -R "${word#--registry=file://}/.." "$STUB_SEEN" 2> /dev/null ;; esac
done
if [[ $* == *" //refused" ]]; then echo "$STUB_REFUSED" >&2; exit "$STUB_REFUSED_STATUS"; fi
[ -z "$STUB_FAILS" ] || [[ $* != *"$STUB_FAILS"* ]]
""",
    "git": r"""
case $* in
  *" rev-parse HEAD") echo "$STUB_HEAD" ;;
  *" status --porcelain --untracked-files=no") echo -n "$STUB_CHANGES" ;;
  *) exit 1 ;;
esac
""",
    "grep": f'exec {shutil.which("grep")} "${{@/#\\/proc\\/cpuinfo/$STUB_CPU}}"',
    "lscpu": 'cat "$STUB_CPU"',
}
REFUSED = "    goal csr_row_degree-requires, line 9 : ..\n    goal dot_bounded-requires, line 13 : .."


spec = importlib.util.spec_from_file_location("unpack", GATE / "unpack.py")
unpack = importlib.util.module_from_spec(spec)
spec.loader.exec_module(unpack)


def member(name, data="", kind=tarfile.REGTYPE, link=""):
    info = tarfile.TarInfo(name)
    info.type, info.linkname, info.size = kind, link, len(data)
    return info, io.BytesIO(data.encode())


def package(module, changes={}, top=None, extra=()):
    """An archive as release_tool.py lays it out, after `changes` to its files. None removes one."""
    top = top or f"{module}-0.1.0"
    files = {
        "BUILD.bazel": '# Its proofs are proved, not unproved.\nrattle_library(name = "crate")\n',
        "MODULE.bazel": f'module(name = "{module}", version = "0.1.0")\n\nbazel_dep(name = "rattle")\n',
        "check.sh": 'echo "$0 $* BAZEL=${BAZEL-}" >> "$STUB_LOG"\n[ "$STUB_FAILS" != "$(basename "${0%/*}")" ]\n',
        "src/lib.rt": f"//! {module}\n",
    } | changes
    members = [member(top, kind=tarfile.DIRTYPE), member(f"{top}/src", kind=tarfile.DIRTYPE)]
    members += [member(f"{top}/{name}", text) for name, text in files.items() if text is not None]

    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz", format=tarfile.GNU_FORMAT) as archive:
        for info, data in [*members, *extra]:
            archive.addfile(info, data)
    return buffer.getvalue()


def sums_of(archives):
    return "".join(f"{hashlib.sha256(data).hexdigest()}  {name}-0.1.0.tar.gz\n" for name, data in archives.items())


class GateCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        self.folder, self.out = self.tmp / "supplied", self.tmp / "out"
        self.supply()

    def supply(self, sums=None, **archives):
        """Puts both archives and their SHA256SUMS in a new folder."""
        shutil.rmtree(self.folder, ignore_errors=True)
        self.folder.mkdir()
        self.archives = {module: archives.get(module, package(module)) for module in MODULES}
        for module, data in self.archives.items():
            (self.folder / f"{module}-0.1.0.tar.gz").write_bytes(data)
        text = sums_of(self.archives) if sums is None else sums
        (self.folder / "SHA256SUMS").write_bytes(text.encode())

    def refuses(self, message):
        """unpack.py fails with this message, and leaves nothing that a later step could use."""
        output, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            status = unpack.main([str(self.folder), str(self.out)])
        self.assertEqual((status, output.getvalue()), (1, ""))
        self.assertRegex(errors.getvalue(), message)
        self.assertFalse(self.out.exists())


class Unpacks(GateCase):
    def unpack(self, *arguments):
        """Runs it as check.sh does."""
        command = [sys.executable, "-I", GATE / "unpack.py", *(arguments or (self.folder, self.out))]
        return subprocess.run(command, capture_output=True, text=True)

    def test_gives_only_the_bytes_that_it_checked(self):
        run = self.unpack()
        self.assertEqual((run.returncode, run.stderr), (0, ""))

        names = {it.name for it in self.out.iterdir()}
        self.assertEqual(names, {"archives", "registry", "rattle_graph-0.1.0", "rattle_linalg-0.1.0"})
        for module, data in self.archives.items():
            with self.subTest(module):
                copy = self.out / "archives" / f"{module}-0.1.0.tar.gz"
                self.assertEqual(copy.read_bytes(), data)
                self.assertEqual((self.out / f"{module}-0.1.0/src/lib.rt").read_text(), f"//! {module}\n")

                digest = hashlib.sha256(data)
                integrity = "sha256-" + base64.b64encode(digest.digest()).decode()
                entry = self.out / "registry/modules" / module / "0.1.0"
                self.assertEqual(
                    json.loads((entry / "source.json").read_text()),
                    {"url": f"file://{copy}", "integrity": integrity, "strip_prefix": f"{module}-0.1.0"},
                )
                self.assertEqual(
                    (entry / "MODULE.bazel").read_bytes(), (self.out / f"{module}-0.1.0/MODULE.bazel").read_bytes()
                )
                # These are what the release's notes and source.json have to say too.
                self.assertIn(digest.hexdigest(), run.stdout)
                self.assertIn(integrity, run.stdout)

    def test_ignores_what_the_sums_do_not_list(self):
        # package_both.py puts these beside the archives.
        (self.folder / "rattle_graph-0.1.0.source.json").write_text("{}")
        (self.folder / "RELEASE_NOTES_rattle-graph_v0.1.0.DRAFT.md").write_text("draft")
        self.assertEqual(self.unpack().returncode, 0)

    def test_needs_all_three_files(self):
        for name in ("SHA256SUMS", "rattle_graph-0.1.0.tar.gz", "rattle_linalg-0.1.0.tar.gz"):
            with self.subTest(name):
                self.supply()
                (self.folder / name).unlink()
                self.refuses(f"No such file or directory: .*{name}")
        shutil.rmtree(self.folder)
        self.refuses("No such file or directory")

    def test_needs_an_empty_folder(self):
        self.out.mkdir()
        (self.out / "left").write_text("from another run")
        run = self.unpack()
        self.assertEqual(run.returncode, 1)
        self.assertIn("isn't empty", run.stderr)
        self.assertEqual([it.name for it in self.out.iterdir()], ["left"])

    def test_needs_two_arguments(self):
        run = self.unpack(self.folder)
        self.assertEqual((run.returncode, run.stderr), (2, "usage: unpack.py ARCHIVE_DIR OUT\n"))


class RefusesOtherBytes(GateCase):
    def test_changed_after_the_sums(self):
        for module in MODULES:
            with self.subTest(module):
                self.supply()
                path = self.folder / f"{module}-0.1.0.tar.gz"
                data = bytearray(path.read_bytes())
                data[-1] ^= 1
                path.write_bytes(data)
                self.refuses("SHA256SUMS has to be exactly the hashes")

    def test_other_sums(self):
        graph, linalg = sums_of(self.archives).splitlines(keepends=True)
        swapped = graph[:64] + linalg[64:] + linalg[:64] + graph[64:]
        cases = {
            "empty": "",
            "only one": graph,
            "one twice": graph + graph + linalg,
            "a third file": graph + linalg + "0" * 64 + "  rattle_other-0.1.0.tar.gz\n",
            "each other's hash": swapped,
            "another hash": "0" * 64 + graph[64:] + linalg,
            "upper case": graph.upper() + linalg,
            "a path": graph.replace("  ", "  ../") + linalg,
            "another separator": graph.replace("  ", " ") + linalg,
            "a comment": "# sums\n" + graph + linalg,
            "no last newline": (graph + linalg).rstrip("\n"),
        }
        for name, sums in cases.items():
            with self.subTest(name):
                self.supply(sums=sums)
                self.refuses("SHA256SUMS has to be exactly the hashes")

    def test_listed_but_swapped(self):
        graph, linalg = (package(module) for module in MODULES)
        self.supply(rattle_graph=linalg, rattle_linalg=graph)
        self.refuses("rattle_graph-0.1.0.tar.gz: .*isn't a plain path inside rattle_graph-0.1.0/")

    def test_listed_but_unreadable(self):
        whole = package("rattle_graph")
        for name, data in {"empty": b"", "not gzip": b"text", "cut off": whole[: len(whole) // 2]}.items():
            with self.subTest(name):
                self.supply(rattle_graph=data)
                self.refuses("rattle_graph-0.1.0.tar.gz: ")


class RefusesOtherContents(GateCase):
    """In each of these, SHA256SUMS matches. The second archive is the bad one, so the first must not be left either."""

    def refuses_archive(self, message, *arguments, **options):
        self.supply(rattle_linalg=package("rattle_linalg", *arguments, **options))
        self.refuses(f"rattle_linalg-0.1.0.tar.gz: {message}")

    def test_members_that_could_land_elsewhere(self):
        top = "rattle_linalg-0.1.0"
        outside = "isn't a plain path inside rattle_linalg-0.1.0/"
        cases = {
            "absolute": (member("/etc/passwd"), outside),
            "above": (member("../MODULE.bazel"), outside),
            "up and out": (member(f"{top}/../rattle_graph-0.1.0/src/lib.rt"), outside),
            "beside": (member("rattle_graph-0.1.0/src/lib.rt"), outside),
            "same start": (member(f"{top}.old/lib.rt"), outside),
            "dotted": (member(f"./{top}/a"), outside),
            "two slashes": (member(f"{top}//a"), outside),
            "symbolic link": (member(f"{top}/a", kind=tarfile.SYMTYPE, link="/etc"), "is neither a plain file"),
            "hard link": (member(f"{top}/a", kind=tarfile.LNKTYPE, link=f"{top}/check.sh"), "is neither a plain file"),
            "pipe": (member(f"{top}/a", kind=tarfile.FIFOTYPE), "is neither a plain file"),
            "device": (member(f"{top}/a", kind=tarfile.CHRTYPE), "is neither a plain file"),
            "a second copy": (member(f"{top}/src/lib.rt", "other"), "is there twice"),
        }
        for name, (extra, message) in cases.items():
            with self.subTest(name):
                self.refuses_archive(f".*{message}", extra=[extra])

    def test_a_layout_of_githubs(self):
        self.refuses_archive(".*isn't a plain path inside", top="rattle-linalg-0.1.0/native")

    def test_another_module_or_version(self):
        cases = {
            "name": 'module(name = "rattle_graph", version = "0.1.0")',
            "version": 'module(name = "rattle_linalg", version = "0.1.1")',
            "no version": 'module(name = "rattle_linalg")',
            "computed": 'module(name = "rattle_" + "linalg", version = "0.1.0")',
            "in a comment": '# module(name = "rattle_linalg", version = "0.1.0")',
            "twice": 'module(name = "rattle_linalg", version = "0.1.0")\n' * 2,
        }
        for name, text in cases.items():
            with self.subTest(name):
                self.refuses_archive("MODULE.bazel doesn't declare rattle_linalg at .* 0.1.0", {"MODULE.bazel": text})

        for name in ("MODULE.bazel", "check.sh"):
            with self.subTest(f"no {name}"):
                self.refuses_archive(f"it has no {name}", {name: None})

    def test_rules_that_leave_out_a_proof(self):
        cases = {
            "proved": "proved = False",
            "unproved": 'unproved = ["hard"]',
            "unproved_tests": 'unproved_tests = ["tests"]',
            "proves_on_build": "proves_on_build = False",
            "axioms": 'axioms = ["Prim.Axiom.lem"]',
            "**": '**{"proved": False}',
        }
        for word, attribute in cases.items():
            rule = f'rattle_library(\n    name = "crate",\n    {attribute},\n)\n'
            for path in ("BUILD.bazel", "dense/BUILD", "rules.bzl"):
                with self.subTest(attribute, path=path):
                    self.refuses_archive(f"{path}:3 has `{re.escape(word)}`", {path: rule})
        self.refuses_archive("can't parse BUILD.bazel", {"BUILD.bazel": "rattle_library("})


@unittest.skipUnless(sys.platform == "linux", "check.sh is only for Linux")
class CheckCase(GateCase):
    def setUp(self):
        super().setUp()
        self.temporary, self.seen, self.log = self.tmp / "tmp", self.tmp / "seen", self.tmp / "log"
        self.temporary.mkdir()

        self.tools = self.tmp / "tools"
        self.tools.mkdir()
        for name, script in STAND_INS.items():
            (self.tools / name).write_text(f"#!/bin/bash\n{script}\n")
            (self.tools / name).chmod(0o755)

        self.upstream = self.tmp / "upstream"
        rattle = self.upstream / "rattle"
        (rattle / "build").mkdir(parents=True)
        (rattle / "MODULE.bazel").write_text('module(name = "rattle")\n')
        (rattle / ".bazelversion").write_text("9.3.1\n")
        (rattle / "build/rattle").write_text("")
        (rattle / "build/rattle").chmod(0o755)

    def check(self, *arguments, script=GATE / "check.sh", cpu="avx avx2", **stub):
        (self.tmp / "cpu").write_text(f"flags : fpu {cpu} sse\n")
        self.log.write_text("")
        shutil.rmtree(self.seen, ignore_errors=True)
        environment = {
            "PATH": f"{self.tools}:{os.environ['PATH']}",
            "TMPDIR": str(self.temporary),
            "BAZEL": "another-bazel",
            "STUB_CPU": str(self.tmp / "cpu"),
            "STUB_LOG": str(self.log),
            "STUB_SEEN": str(self.seen),
            "STUB_VERSION": "bazel 9.3.1",
            "STUB_HEAD": COMMIT,
            "STUB_CHANGES": "",
            "STUB_FAILS": "",
            "STUB_REFUSED": REFUSED,
            "STUB_REFUSED_STATUS": "1",
        } | stub
        command = ["bash", script, *arguments]
        run = subprocess.run(command, env=environment, capture_output=True, text=True, cwd=self.tmp)
        # Whatever happens, no unpacked copy stays behind.
        self.assertEqual(list(self.temporary.iterdir()), [])
        return run

    def calls(self):
        """What ran, with each temporary folder as WORK."""
        return re.sub(rf"{self.temporary}/tmp\.\w+", "WORK", self.log.read_text()).splitlines()

    def passes(self, *arguments, **options):
        run = self.check(*arguments, **options)
        self.assertEqual(run.returncode, 0, run.stderr)
        return run

    def fails(self, message, *arguments, status=1, **options):
        run = self.check(*(arguments or (self.upstream, self.folder)), **options)
        self.assertEqual(run.returncode, status, run.stderr)
        self.assertIn(message, run.stderr)
        return run


class ChecksEachPart(CheckCase):
    def library(self, module, jobs="--jobs=2 "):
        top = f"WORK/{module}-0.1.0"
        return [
            f"{top}/check.sh {self.upstream} {jobs}BAZEL=",
            f"{top} --ignore_all_rc_files clean --expunge",
        ]

    def consumer(self):
        modules = (
            f"--override_module=rattle={self.upstream}/rattle --registry=file://WORK/registry"
            " --registry=https://bcr.bazel.build/ --lockfile_mode=off"
        )
        options = (
            f"{modules} --define=checked=off --incompatible_strict_action_env"
            " --sandbox_default_allow_network=false --symlink_prefix=/ --verbose_failures --jobs=2"
        )
        steps = (
            f"mod show_repo {modules} @rattle_graph @rattle_linalg",
            f"build {options} @rattle_graph//:csr @rattle_linalg//dense:dense //:consumer",
            f"test {options} --nocache_test_results --test_output=all //:consumer_test",
            f"build {options} //refused",
            "clean --expunge",
        )
        return [f"WORK/consumer --ignore_all_rc_files {step}" for step in steps]

    def test_all_parts(self):
        run = self.passes(self.upstream, self.folder, "--jobs=2")
        self.assertEqual(self.calls(), self.library(MODULES[0]) + self.library(MODULES[1]) + self.consumer())
        for part in (*MODULES, "consumer"):
            self.assertIn(f"check.sh: {part} passed\n", run.stdout)

    def test_one_part(self):
        for module in MODULES:
            with self.subTest(module):
                run = self.passes(self.upstream, self.folder, module)
                self.assertEqual(self.calls(), self.library(module, jobs=""))
                self.assertEqual(run.stdout.count(" passed\n"), 1)
        self.passes(self.upstream, self.folder, "--jobs=2", "consumer")
        self.assertEqual(self.calls(), self.consumer())

    def test_relative_paths(self):
        self.passes("upstream", "supplied", "rattle_graph")

    def test_bazel_gets_the_listed_bytes(self):
        """These are the files that the consumer and the first registry had while Bazel ran."""
        self.passes(self.upstream, self.folder, "consumer")
        for path in (GATE / "consumer").rglob("*"):
            if path.is_file():
                copy = self.seen / "consumer" / path.relative_to(GATE / "consumer")
                self.assertEqual(copy.read_bytes(), path.read_bytes(), path)

        for module, data in self.archives.items():
            source = json.loads((self.seen / "registry/modules" / module / "0.1.0/source.json").read_text())
            self.assertRegex(source["url"], rf"^file://{self.temporary}/tmp\.\w+/archives/{module}-0\.1\.0\.tar\.gz$")
            self.assertEqual((self.seen / "archives" / f"{module}-0.1.0.tar.gz").read_bytes(), data)
            self.assertEqual(
                source["integrity"], "sha256-" + base64.b64encode(hashlib.sha256(data).digest()).decode()
            )


class ChecksItsInput(CheckCase):
    def refuses_to_start(self, message, *arguments, **options):
        self.fails(message, *arguments, **options)
        self.assertEqual(self.calls(), [])

    def test_arguments(self):
        paths = (self.upstream, self.folder)
        cases = [
            (),
            (self.upstream,),
            (*paths, ""),
            (*paths, "graph"),
            (*paths, "--jobs=0"),
            (*paths, "--jobs"),
            (*paths, "--nobuild"),
            (*paths, "--define=checked=take"),
            (*paths, "--jobs=2", "--nobuild"),
            (*paths, "--jobs=2 --nobuild"),
            (*paths, "consumer", "--jobs=2"),
            (*paths, "--jobs=2", "consumer", "rattle_graph"),
        ]
        for arguments in cases:
            with self.subTest(arguments[2:]):
                run = self.check(*arguments)
                self.assertEqual(run.returncode, 2, run.stderr)
                self.assertIn("usage: check.sh", run.stderr)
                self.assertEqual(self.calls(), [])

    def test_archives_come_first(self):
        # The upstream doesn't exist, so this is the archives' error and not its own.
        self.supply(sums="")
        self.refuses_to_start("SHA256SUMS has to be exactly the hashes", self.tmp / "nowhere", self.folder)
        self.refuses_to_start("No such file or directory", self.upstream, self.tmp / "nowhere")

    def test_upstream(self):
        self.refuses_to_start("has no rattle folder", self.tmp, self.folder)
        self.refuses_to_start(f"but this needs {COMMIT}", STUB_HEAD="0" * 40)
        self.refuses_to_start("has edited files:\n M rattle/x", STUB_CHANGES=" M rattle/x")
        self.refuses_to_start("needs a processor with AVX2", cpu="avx avx512")
        self.refuses_to_start("bazel is bazel 9.3.0, and not bazel 9.3.1", STUB_VERSION="bazel 9.3.0")

        (self.upstream / "rattle/.bazelversion").write_text("9.3.0\n")
        self.refuses_to_start(".bazelversion isn't Rattle's")
        (self.upstream / "rattle/build/rattle").unlink()
        self.refuses_to_start("build/rattle is missing")


class FailsWithAnyStep(CheckCase):
    def test_a_library(self):
        self.fails("", STUB_FAILS="rattle_linalg-0.1.0")
        self.assertEqual(len([call for call in self.calls() if "/check.sh " in call]), 2)
        self.assertNotIn("consumer", self.log.read_text())
        self.assertEqual(self.calls()[-1], "WORK/rattle_linalg-0.1.0 --ignore_all_rc_files clean --expunge")

    def test_the_consumer(self):
        # Its resolving, its proofs, and its tests.
        for step, after in ((" mod show_repo ", 0), (" //:consumer", 1), (" //:consumer_test", 2)):
            with self.subTest(step):
                run = self.fails("", self.upstream, self.folder, "consumer", STUB_FAILS=step)
                self.assertNotIn("passed", run.stdout)
                self.assertEqual(len(self.calls()), after + 2)
                self.assertTrue(self.calls()[-1].endswith(" clean --expunge"))

    def test_a_control_that_does_not_fail_as_it_should(self):
        consumer = (self.upstream, self.folder, "consumer")
        self.fails("//refused built", *consumer, STUB_REFUSED="", STUB_REFUSED_STATUS="0")
        self.fails("//refused built", *consumer, STUB_REFUSED_STATUS="0")
        self.fails("not at csr_row_degree-requires", *consumer, STUB_REFUSED="ERROR: no such package")
        for line, other in zip(REFUSED.splitlines(), ("dot_bounded", "csr_row_degree")):
            self.fails(f"not at {other}-requires", *consumer, STUB_REFUSED=line)


class KeepsTheMirrorApart(CheckCase):
    def test_the_mirrors_check_uses_no_archive(self):
        self.passes(self.upstream, "--jobs=2", script=MIRROR / "check.sh")
        calls = self.calls()
        self.assertEqual(len(calls), 3)
        for call in calls:
            self.assertTrue(call.startswith(f"{MIRROR} "), call)
            self.assertNotIn("file://", call)
            self.assertNotIn("0.1.0", call)

    def test_each_consumer_has_one_source(self):
        mirror, release = ((folder / "MODULE.bazel").read_text() for folder in (MIRROR, GATE / "consumer"))
        self.assertEqual(mirror.count('"0.0.0-20261222"'), 2)
        self.assertIn('LEGS_REGISTRY = "https://rattle.onle.gs"', mirror)
        for module in MODULES:
            self.assertIn(f'bazel_dep(name = "{module}", version = "0.1.0")\n', release)
        self.assertNotIn("override(", release)
        self.assertNotIn("onle.gs", release)


class Workflows(unittest.TestCase):
    def setUp(self):
        self.texts = {name: (WORKFLOWS / f"{name}.yml").read_text() for name in ("consumer", "native", "release")}

    def value(self, name, key):
        return re.search(rf"^ +{key}: (.+)$", self.texts[name], re.M)[1]

    def runs_after(self, name, path):
        """Whether a push that changes this file runs this workflow. The last pattern that matches decides."""
        runs = False
        block = re.search(r"^    paths:\n((?: {6}.+\n)+)", self.texts[name], re.M)[1]
        for exclude, pattern in re.findall(r"^ +- '?(!?)([^'\n]+)'?$", block, re.M):
            if re.fullmatch(re.escape(pattern).replace(r"\*\*", ".*").replace(r"\*", "[^/]*"), path):
                runs = not exclude
        return runs

    def test_one_rattle_and_one_compiler(self):
        for key in ("UPSTREAM_SHA", "EXPECTED_SHA256", "CACHE_KEY"):
            self.assertEqual(len({self.value(name, key) for name in self.texts}), 1, key)
        self.assertEqual(self.value("release", "UPSTREAM_SHA"), COMMIT)
        for script in (GATE / "check.sh", MIRROR / "check.sh"):
            self.assertIn(f"\ncommit={COMMIT}\n", script.read_text())
        versions = {(folder / ".bazelversion").read_text() for folder in (MIRROR, GATE / "consumer")}
        self.assertEqual(versions, {"9.3.1\n"})

    def test_every_part_has_a_job(self):
        self.assertEqual(self.value("release", "part"), f"[{', '.join((*MODULES, 'consumer'))}]")

    def test_archives_run_the_gate_and_not_the_mirrors_test(self):
        folder = self.value("release", "ARCHIVE_DIR")
        for name in ("SHA256SUMS", "rattle_graph-0.1.0.tar.gz", "rattle_linalg-0.1.0.tar.gz"):
            self.assertTrue(self.runs_after("release", f"{folder}/{name}"), name)
            self.assertFalse(self.runs_after("consumer", f"{folder}/{name}"), name)

        for path in MIRROR.rglob("*"):
            path = str(path.relative_to(ROOT))
            if not path.endswith((".tar.gz", "SHA256SUMS")):
                self.assertTrue(self.runs_after("consumer", path), path)
                self.assertFalse(self.runs_after("release", path), path)
        for path in GATE.rglob("*"):
            path = str(path.relative_to(ROOT))
            self.assertTrue(self.runs_after("release", path), path)
            self.assertFalse(self.runs_after("consumer", path), path)


if __name__ == "__main__":
    unittest.main()
