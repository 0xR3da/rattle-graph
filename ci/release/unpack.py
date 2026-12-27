#!/usr/bin/env python3
"""unpack.py ARCHIVE_DIR OUT: checks the two v0.1.0 archives, and unpacks the very bytes that it checked.

ARCHIVE_DIR has SHA256SUMS and the two archives that it lists. Each file is read once. OUT has to be new or
empty. If all is well, it gets these, and otherwise nothing:

  archives/MODULE-0.1.0.tar.gz  a copy of the bytes that match SHA256SUMS
  MODULE-0.1.0/                 what those bytes hold
  registry/                     a Bazel registry of just these two modules, which gives each copy's URL and hash
"""

import ast
import base64
import hashlib
import io
import json
import sys
import tarfile
import zlib
from pathlib import Path, PurePosixPath

VERSION = "0.1.0"
MODULES = ("rattle_graph", "rattle_linalg")
# With one of these attributes, a crate can build with a proof left out, or with something assumed.
SHORTCUTS = {"axioms", "proved", "proves_on_build", "unproved", "unproved_tests"}


class Refused(Exception):
    """The archives aren't ones that the gate may go on with."""


def read_archives(folder: Path) -> dict[str, bytes]:
    """Each module's archive, if SHA256SUMS lists these two files with these bytes, and nothing else."""
    archives = {module: (folder / f"{module}-{VERSION}.tar.gz").read_bytes() for module in MODULES}
    listed = (folder / "SHA256SUMS").read_bytes()
    actual = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {module}-{VERSION}.tar.gz\n" for module, data in archives.items()
    )
    if listed != actual.encode():
        raise Refused(
            f"{folder}/SHA256SUMS has to be exactly the hashes of the two archives. It has\n"
            f"{listed.decode(errors='replace')}and the archives have\n{actual}"
        )
    return archives


def open_archive(data: bytes) -> tarfile.TarFile:
    return tarfile.open(fileobj=io.BytesIO(data), mode="r:gz")


def read_members(data: bytes, top: str) -> dict[str, bytes]:
    """The archive's files, if it has only plain files and folders, each once and inside `top`."""
    files, seen = {}, set()
    with open_archive(data) as archive:
        for member in archive:
            path = PurePosixPath(member.name)
            if path.parts[:1] != (top,) or ".." in path.parts or str(path) != member.name:
                raise Refused(f"{member.name!r} isn't a plain path inside {top}/")
            if member.type not in (tarfile.REGTYPE, tarfile.DIRTYPE):
                raise Refused(f"{member.name!r} is neither a plain file nor a folder")
            if path in seen:
                raise Refused(f"{member.name!r} is there twice")
            seen.add(path)
            if member.isreg():
                files[str(path.relative_to(top))] = archive.extractfile(member).read()
    return files


def calls_in(files: dict[str, bytes], name: str) -> list[ast.Call]:
    """The calls in a MODULE.bazel, BUILD or .bzl file, which are close enough to Python for its parser."""
    try:
        tree = ast.parse(files[name])
    except (SyntaxError, ValueError) as error:
        raise Refused(f"can't parse {name}: {error}") from error
    return [node for node in ast.walk(tree) if isinstance(node, ast.Call)]


def check_files(files: dict[str, bytes], module: str) -> None:
    """The archive has to be this version of this module, and to ask for all of its proofs."""
    for name in ("MODULE.bazel", "check.sh"):
        if name not in files:
            raise Refused(f"it has no {name}")

    declared = [
        {word.arg: getattr(word.value, "value", None) for word in call.keywords}
        for call in calls_in(files, "MODULE.bazel")
        if getattr(call.func, "id", None) == "module"
    ]
    if [(it.get("name"), it.get("version")) for it in declared] != [(module, VERSION)]:
        raise Refused(f"MODULE.bazel doesn't declare {module} at version {VERSION}")

    for name in files:
        if PurePosixPath(name).name not in ("BUILD", "BUILD.bazel") and not name.endswith(".bzl"):
            continue
        for call in calls_in(files, name):
            for word in call.keywords:
                if word.arg is None or word.arg in SHORTCUTS:
                    raise Refused(f"{name}:{word.value.lineno} has `{word.arg or '**'}`, which can leave out a proof")


def unpack(folder: Path, out: Path) -> None:
    archives = read_archives(folder)
    files = {}
    for module, data in archives.items():
        try:
            files[module] = read_members(data, f"{module}-{VERSION}")
            check_files(files[module], module)
        except (Refused, OSError, EOFError, tarfile.TarError, zlib.error) as error:
            raise Refused(f"{module}-{VERSION}.tar.gz: {error}") from error

    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise Refused(f"{out} isn't empty")
    (out / "archives").mkdir()
    for module, data in archives.items():
        name = f"{module}-{VERSION}"
        copy = out / "archives" / f"{name}.tar.gz"
        copy.write_bytes(data)
        with open_archive(data) as archive:
            archive.extractall(out, filter="data")

        digest = hashlib.sha256(data)
        integrity = "sha256-" + base64.b64encode(digest.digest()).decode()
        entry = out / "registry" / "modules" / module / VERSION
        entry.mkdir(parents=True)
        (entry / "MODULE.bazel").write_bytes(files[module]["MODULE.bazel"])
        source = {"url": copy.resolve().as_uri(), "integrity": integrity, "strip_prefix": name}
        (entry / "source.json").write_text(json.dumps(source, indent=4) + "\n", encoding="utf-8")
        print(f"{copy.name} is as listed: sha256 {digest.hexdigest()}, integrity {integrity}")


def main(arguments: list[str]) -> int:
    if len(arguments) != 2:
        print("usage: unpack.py ARCHIVE_DIR OUT", file=sys.stderr)
        return 2
    try:
        unpack(*map(Path, arguments))
    except (Refused, OSError) as error:
        print(f"unpack.py: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
