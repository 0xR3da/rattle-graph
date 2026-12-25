"""Static checks of native/. They compile nothing and prove nothing.

Only native/check.sh, on a machine with the bootstrapped compiler, does that.
"""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.native_csr import NATIVE_TESTS, ROOT, expected_degree, load_fixtures, render

NATIVE = ROOT / "native"
CHECK = NATIVE / "check.sh"
PIN = "3237c1496bb7566637d2bacf51c67d8c984d4e56"


def without_comments(path):
    marker = {".antt": "--", ".rt": "//"}.get(path.suffix, "#")
    text = path.read_text(encoding="utf-8")
    return "\n".join(line.partition(marker)[0] for line in text.splitlines())


class NativeTests(unittest.TestCase):
    def test_generated_tests_match_the_fixtures(self):
        self.assertEqual(NATIVE_TESTS.read_text(encoding="utf-8"), render(load_fixtures()))

    def test_expected_degrees_match_the_hand_computed_ones(self):
        for case in load_fixtures()["valid"]:
            with self.subTest(case["name"]):
                edges, n = len(case["targets"]), case["vertex_count"]
                degrees = [expected_degree(case["offsets"], edges, u) for u in range(n)]
                self.assertEqual(degrees, case["degrees"])
                self.assertIsNone(expected_degree(case["offsets"], edges, n))


class NoBypass(unittest.TestCase):
    def test_build_file_skips_no_proof(self):
        text = without_comments(NATIVE / "BUILD.bazel")
        for word in ("proved", "unproved", "unproved_tests", "axioms", "cc_deps", "rust_deps"):
            self.assertNotRegex(text, rf"\b{word}\b")

    def test_proofs_have_no_hole_or_axiom(self):
        files = [*NATIVE.glob("proofs/**/*.antt"), *NATIVE.glob("specs/**/*.antt")]
        self.assertTrue(files)
        for path in files:
            text = without_comments(path).replace("get_elem?", "")
            self.assertNotRegex(text, r"\?|\baxiom\b", path)

    def test_source_is_total_and_safe(self):
        text = without_comments(NATIVE / "src" / "lib.rt")
        self.assertNotRegex(text, r"\bunsafe\b|dialect|#\[partial\]|\bextern\b")
        self.assertEqual(len(re.findall(r"^#\[total\]\npub fn ", text, re.M)), text.count("fn "))

    def test_all_non_test_native_sources_are_total_and_safe(self):
        sources = [p for p in NATIVE.glob("src/**/*.rt") if p.name != "tests.rt"]
        self.assertTrue(sources)
        for path in sources:
            text = without_comments(path)
            self.assertNotRegex(text, r"\bunsafe\b|dialect|#\[partial\]|\bextern\b", path)
            self.assertEqual(
                len(re.findall(r"^#\[total\]\npub fn ", text, re.M)), text.count("fn "), path
            )

    def test_copy_derives_also_derive_clone(self):
        # Rattle requires every `Copy` type to implement `Clone` (see upstream `#[derive(Clone, Copy)]`).
        sources = list(NATIVE.glob("src/**/*.rt"))
        self.assertTrue(sources)
        for path in sources:
            text = without_comments(path)
            for match in re.finditer(r"#\[derive\(([^)]*)\)\]", text):
                traits = {t.strip() for t in match.group(1).split(",") if t.strip()}
                if "Copy" in traits:
                    self.assertIn("Clone", traits, f"{path}: {match.group(0)} must also derive Clone")

    def test_antt_clause_arities_are_consistent(self):
        def tokenize_lhs(expr):
            tokens, i, n = [], 0, len(expr)
            while i < n:
                while i < n and expr[i].isspace():
                    i += 1
                if i >= n:
                    break
                if expr[i] in "({":
                    open_ch, close_ch = expr[i], ")" if expr[i] == "(" else "}"
                    depth, start, i = 1, i, i + 1
                    while i < n and depth > 0:
                        if expr[i] == open_ch:
                            depth += 1
                        elif expr[i] == close_ch:
                            depth -= 1
                        i += 1
                    tokens.append(expr[start:i])
                else:
                    start = i
                    while i < n and not expr[i].isspace() and expr[i] not in "(){}":
                        i += 1
                    tokens.append(expr[start:i])
            return tokens

        files = [*NATIVE.glob("specs/**/*.antt"), *NATIVE.glob("proofs/**/*.antt")]
        self.assertTrue(files)
        for path in files:
            lines = without_comments(path).splitlines()
            clauses = {}
            i = 0
            while i < len(lines):
                line = lines[i]
                # Match top-level or mod-indented defining equations (skip type sigs, keywords, records).
                m = re.match(r"^(  )?([a-zA-Z_][a-zA-Z0-9_-]*)\s+([^:=]*?)(?:=(.*))?$", line)
                if m and m.group(2) not in (
                    "from", "pub", "use", "mod", "abbrev", "unfolding", "let", "in", "where", "record", "elim"
                ):
                    name = m.group(2)
                    lhs = m.group(3)
                    has_eq = m.group(4) is not None
                    # Handle multi-line clause headers before `=`.
                    j = i
                    while not has_eq and j + 1 < len(lines) and lines[j + 1].startswith("    "):
                        j += 1
                        nxt = lines[j].strip()
                        if "=" in nxt:
                            lhs += " " + nxt.split("=", 1)[0]
                            has_eq = True
                        else:
                            lhs += " " + nxt
                    if has_eq:
                        toks = tokenize_lhs(lhs.strip())
                        clauses.setdefault(name, []).append((i + 1, len(toks)))
                        i = j
                i += 1
            for name, entries in clauses.items():
                arities = {count for _, count in entries}
                self.assertEqual(
                    len(arities),
                    1,
                    f"{path}: inconsistent clause arities for `{name}`: {entries}",
                )

    def test_invariants_measures_reference_live_names(self):
        lib_text = without_comments(NATIVE / "src" / "lib.rt")
        inv_text = without_comments(NATIVE / "proofs" / "Invariants.antt")
        # Extract each function body from lib.rt and check its loop measures in Invariants.antt.
        fn_blocks = re.split(r"(?=^#\[total\]\npub fn )", lib_text, flags=re.M)
        fn_map = {}
        for block in fn_blocks:
            m = re.match(r"^#\[total\]\npub fn ([a-zA-Z0-9_]+)(?:<[^>]*>)?\(([^)]*)\)", block)
            if m:
                params = {
                    p.split(":")[0].strip().removeprefix("mut ").strip()
                    for p in m.group(2).split(",")
                    if ":" in p
                }
                fn_map[m.group(1)] = (params, block)

        for inv_match in re.finditer(
            r"abbrev pub ([a-zA-Z0-9_]+)\s*:.*?=\s*record\s*\{(.*?)\n\}", inv_text, re.S
        ):
            fn_name, rec_body = inv_match.group(1), inv_match.group(2)
            self.assertIn(fn_name, fn_map)
            params, fn_body = fn_map[fn_name]
            for m_match in re.finditer(
                r"([a-zA-Z0-9_]+)-measure\s*=\s*λ\s*([a-zA-Z0-9_]+)\.\s*([^;]+);", rec_body
            ):
                label, var, expr = m_match.group(1), m_match.group(2), m_match.group(3)
                loop_m = re.search(rf"'{re.escape(label)}:\s*while\b(.*)", fn_body, re.S)
                self.assertIsNotNone(loop_m, f"loop '{label} not found in {fn_name}")
                loop_tail = loop_m.group(1)
                for field in re.findall(rf"\b{re.escape(var)}\.([a-zA-Z0-9_]+)\b", expr):
                    if field == "args":
                        continue
                    self.assertTrue(
                        field in params or re.search(rf"\b{re.escape(field)}\b", loop_tail),
                        f"Invariants.antt: {fn_name}.{label}-measure uses `{var}.{field}`, "
                        f"which is neither a parameter nor live in loop '{label}",
                    )

    def test_native_csr_and_bfs_artifacts_present(self):
        lib = without_comments(NATIVE / "src" / "lib.rt")
        for symbol in (
            "pub const MAX_BFS_VERTICES: usize = 64;",
            "pub struct Csr<'a>",
            "pub struct BoundedBfs",
            "pub fn degree(",
            "pub fn row_degree(",
            "pub fn build_csr<'a>(",
            "pub fn csr_row_degree<'a>(",
            "pub fn csr_row_targets<'a>(",
            "pub fn bfs_relax_row<'a>(",
            "pub fn bfs_expand_level<'a>(",
            "pub fn bfs_into<'a>(",
            "pub fn bfs_bounded<'a>(",
        ):
            self.assertIn(symbol, lib)

        specs = without_comments(NATIVE / "specs" / "Lib.antt")
        for definition in (
            "IsRow",
            "HasDegree",
            "HasNoRow",
            "IsValidCsr",
            "IsRowDegree",
            "HasEdgeAt",
            "HasEdge",
            "Path",
            "count_some",
            "EdgesRelaxed",
            "GroundedBy",
            "IsBfsResult",
        ):
            self.assertRegex(specs, rf"\b{definition}\b")

        invariants = NATIVE / "proofs" / "Invariants.antt"
        self.assertTrue(invariants.is_file())
        inv_text = without_comments(invariants)
        for fn_name in ("build_csr", "bfs_relax_row", "bfs_expand_level", "bfs_into"):
            self.assertRegex(inv_text, rf"\b{fn_name}\b")

        proofs = without_comments(NATIVE / "proofs" / "Lib.antt")
        for theorem in (
            "row_degree-returns",
            "offset_le_edges",
            "valid_csr_has_degree",
            "dist_le_path",
            "path_of_dist",
            "unreachable_no_path",
        ):
            self.assertRegex(proofs, rf"\b{theorem}\b")


class CheckScript(unittest.TestCase):
    def run_check(self, *arguments):
        return subprocess.run([CHECK, *arguments], capture_output=True, text=True, timeout=30)

    def test_pins(self):
        self.assertIn(PIN, CHECK.read_text(encoding="utf-8"))
        self.assertEqual((NATIVE / ".bazelversion").read_text(encoding="utf-8").strip(), "9.3.1")

    def test_reads_no_rc_file_and_takes_no_recorded_proof(self):
        text = without_comments(CHECK)
        runs = re.findall(r'^"\$bazel" (.*)$', text, re.M)
        self.assertEqual(len(runs), 2)
        for run in runs:
            self.assertTrue(run.startswith("--ignore_all_rc_files "), run)
            self.assertIn('"${options[@]}"', run)
        self.assertNotIn("bazelrc", text)
        self.assertRegex(text, r"(?m)^options=\($(?s:.*?)^  --define=checked=off$")
        self.assertIn("--test_output=errors", runs[1])

    def test_passes_on_only_jobs(self):
        for option in ("--define=checked=take", "--jobs=0", "--bazelrc=x", "--jobs=2 --config=x"):
            with self.subTest(option):
                self.assertEqual(self.run_check(str(ROOT), option).returncode, 2)

    def test_needs_a_checkout(self):
        self.assertEqual(self.run_check().returncode, 2)
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as folder:
            result = self.run_check(folder)
            self.assertEqual(result.returncode, 1)
            self.assertIn("no Rattle module", result.stderr)

    def test_refuses_another_commit(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as folder:
            Path(folder, "MODULE.bazel").write_text('module(name = "rattle")\n')
            git = ["git", "-C", folder, "-c", "user.name=t", "-c", "user.email=t@example.com"]
            subprocess.run([*git, "init", "-q"], check=True, capture_output=True)
            subprocess.run([*git, "add", "MODULE.bazel"], check=True, capture_output=True)
            subprocess.run([*git, "commit", "-qm", "other"], check=True, capture_output=True)
            result = self.run_check(folder)
            self.assertEqual(result.returncode, 1)
            self.assertIn(PIN, result.stderr)


if __name__ == "__main__":
    unittest.main()
