"""The published archives have to go through the release gate as it is, with only the READMEs' overrides added.

As in test_release_gate.py, Bazel and the other tools are stand-ins, and here curl is too. So these tests download
nothing, and check no proof.
"""

import ast
import base64
import shutil
import unittest
from pathlib import Path

from tests import test_release_gate as gate

CI = gate.ROOT / "ci"
PUBLISHED = CI / "published"

# What each README says to add to a MODULE.bazel.
SNIPPET = """\
bazel_dep(name = "rattle")
bazel_dep(name = "{module}", version = "0.1.0")

archive_override(
    module_name = "{module}",
    integrity = "{integrity}",
    strip_prefix = "{module}-0.1.0",
    urls = ["{url}"],
)
"""

STAND_INS = {
    # It serves the files in STUB_SERVED, and answers as `curl -f` does if there is no such file.
    "curl": r"""
url=${!#}
while [ "$1" != -o ]; do shift; done
cp "$STUB_SERVED/${url##*/}" "$2" 2> /dev/null || exit 22
""",
    # Like Bazel, it takes a module from its override. STUB_IGNORES is a module for which it doesn't.
    "bazel": r"""
if [[ $* == *" mod show_repo "* ]]; then
  for module in rattle_graph rattle_linalg; do
    [ "$module" = "$STUB_IGNORES" ] || sed -n "/module_name = \"$module\"/,/^)/p" MODULE.bazel
  done
fi
"""
    + gate.STAND_INS["bazel"],
}


def url_of(module):
    project = module.replace("_", "-")
    return f"https://github.com/0xR3da/{project}/releases/download/v0.1.0/{module}-0.1.0.tar.gz"


def files_in(folder):
    return {path.relative_to(folder): path.read_bytes() for path in folder.rglob("*") if path.is_file()}


class Overrides(unittest.TestCase):
    def setUp(self):
        self.text = (PUBLISHED / "overrides.MODULE.bazel").read_text()
        self.snippets = []
        for line in (gate.MIRROR / "SHA256SUMS").read_text().splitlines():
            digest, name = line.split()
            module = name.removesuffix("-0.1.0.tar.gz")
            integrity = "sha256-" + base64.b64encode(bytes.fromhex(digest)).decode()
            self.snippets.append(SNIPPET.format(module=module, integrity=integrity, url=url_of(module)))

    def test_have_the_hashes_that_the_gate_passed(self):
        self.assertEqual(len(self.snippets), 2)
        blocks = "\n".join(snippet.partition("\n\n")[2] for snippet in self.snippets)
        self.assertEqual(self.text.partition("\n\n")[2], blocks)

    def test_complete_both_snippets(self):
        """With them, the consumer's MODULE.bazel has all that each README says to add, and all of it once."""
        consumer = (gate.GATE / "consumer" / "MODULE.bazel").read_text()
        wanted = {ast.dump(it) for snippet in self.snippets for it in ast.parse(snippet).body}
        # The first two are its docstring and `module`.
        added = [ast.dump(it) for it in ast.parse(consumer + self.text).body[2:]]
        self.assertEqual(sorted(added), sorted(wanted))


class ChecksWhatIsPublished(gate.CheckCase):
    def setUp(self):
        super().setUp()
        for name, script in STAND_INS.items():
            (self.tools / name).write_text(f"#!/bin/bash\n{script}\n")
            (self.tools / name).chmod(0o755)
        self.served = self.tmp / "served"
        self.served.mkdir()
        for path in gate.MIRROR.glob("*.tar.gz"):
            shutil.copy(path, self.served)

    def check(self, *arguments, script=PUBLISHED / "check.sh", **options):
        stub = {"STUB_SERVED": str(self.served), "STUB_IGNORES": ""} | options
        return super().check(*arguments, script=script, **stub)

    def test_adds_only_the_overrides_to_the_gate(self):
        before = files_in(CI)
        run = self.passes(self.upstream, "--jobs=2")
        self.assertIn("check.sh: consumer passed\n", run.stdout)
        self.assertEqual(files_in(CI), before)

        # What Bazel had is the gate's consumer, and what it was told to do is what the gate tells it.
        consumer = files_in(self.seen / "consumer")
        expected = files_in(gate.GATE / "consumer")
        expected[Path("MODULE.bazel")] += (PUBLISHED / "overrides.MODULE.bazel").read_bytes()
        self.assertEqual(consumer, expected)

        calls = self.calls()
        self.passes(self.upstream, self.folder, "--jobs=2", "consumer", script=gate.GATE / "check.sh")
        self.assertEqual(calls, self.calls())

    def test_relative_path_and_no_jobs(self):
        self.passes("upstream")

    def test_not_public_yet(self):
        for module in gate.MODULES:
            with self.subTest(module):
                (self.served / f"{module}-0.1.0.tar.gz").rename(self.tmp / "draft")
                self.fails(f"can't download {url_of(module)}", self.upstream)
                self.assertEqual(self.calls(), [])
                (self.tmp / "draft").rename(self.served / f"{module}-0.1.0.tar.gz")

    def test_other_bytes(self):
        for module in gate.MODULES:
            with self.subTest(module):
                path = self.served / f"{module}-0.1.0.tar.gz"
                listed = path.read_bytes()
                path.write_bytes(self.archives[module])
                self.fails("SHA256SUMS has to be exactly the hashes", self.upstream)
                self.assertEqual(self.calls(), [])
                path.write_bytes(listed)

    def test_an_override_that_bazel_does_not_use(self):
        for module in gate.MODULES:
            with self.subTest(module):
                run = self.fails(
                    f"Bazel didn't use the override with {url_of(module)}", self.upstream, STUB_IGNORES=module
                )
                self.assertNotIn("both archives passed", run.stdout)

    def test_any_step_of_the_gate(self):
        for stub in (
            {"STUB_HEAD": "0" * 40},
            {"STUB_FAILS": " mod show_repo "},
            {"STUB_FAILS": " //:consumer"},
            {"STUB_FAILS": " //:consumer_test"},
            {"STUB_REFUSED_STATUS": "0"},
        ):
            with self.subTest(stub):
                run = self.fails("", self.upstream, **stub)
                self.assertNotIn("passed", run.stdout)

    def test_arguments(self):
        for arguments in ((), ("",), ("--jobs=0",), ("--nobuild",), ("consumer",), ("--jobs=2", "rattle_graph")):
            with self.subTest(arguments):
                run = self.check(*([self.upstream, *arguments] if arguments else []))
                self.assertEqual((run.returncode, self.calls()), (2, []))
                self.assertIn("usage: check.sh PATH_TO_UPSTREAM_ROOT [--jobs=N]\n", run.stderr)


class PublishedWorkflow(gate.Workflows):
    """What the gates' tests ask of every workflow has to hold with this one too."""

    def setUp(self):
        super().setUp()
        self.texts["published"] = (gate.WORKFLOWS / "published.yml").read_text()

    def test_runs_only_for_its_own_files(self):
        self.assertRegex(
            self.texts["published"],
            r"\non:\n  push:\n    branches: \[ci/source-toolchain\]\n    paths:\n(      - .+\n)+\npermissions:\n",
        )
        own = [gate.WORKFLOWS / "published.yml", *PUBLISHED.rglob("*")]
        others = [path for path in (*gate.WORKFLOWS.iterdir(), *CI.rglob("*")) if path not in own]
        for path in (*own, *others):
            name = str(path.relative_to(gate.ROOT))
            with self.subTest(name):
                self.assertEqual(self.runs_after("published", name), path in own)
                if path in own:
                    self.assertFalse(any(self.runs_after(gates, name) for gates in ("consumer", "native", "release")))


if __name__ == "__main__":
    unittest.main()
