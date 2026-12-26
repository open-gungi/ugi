"""Copies the protocol into a client library, or looks whether the copy there is still good.

    python tools/copy_spec.py LIBRARY...
    python tools/copy_spec.py --check LIBRARY...

LIBRARY is the folder of a library; the copy is its folder spec/. Besides the files it has

- SOURCE: which version of the protocol it is, and the hash of its content;
- SHA256SUMS: the hash of every other file, as `sha256sum --check SHA256SUMS` wants it.

With these two a library sees by itself, without this repository, whether its copy is whole and
unchanged. Whether it is old can only be seen here, with --check.

The hash of the content is the SHA-256 of all lines of SHA256SUMS but the one for SOURCE.
"""

import argparse
import hashlib
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SHARED = [
    "client/client.md",
    "client/scenarios.json",
    "client/vectors.json",
    "conformance/cases.json",
    "examples/methods.jsonl",
    "examples/session.jsonl",
    "ugi.md",
    "ugi.schema.json",
    "ugi.types.schema.json",
]
SOURCE = """\
version: {version}
sha256: {content}

This folder is a copy from the repository of the Universal Gungi Interface (UGI),
https://github.com/open-gungi/ugi. Do not change anything here: change it there, and copy it again
with tools/copy_spec.py of that repository.
"""


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def write_sums(sums):
    return "".join(f"{sums[name]}  ./{name}\n" for name in sorted(sums))


def read_sums(data):
    # A checkout may have changed the ends of the lines. Then the names are still to be read.
    lines = re.findall(r"^(\w{64})  \./(.+?)\r?$", data.decode(), re.MULTILINE)
    return {name: sum_ for sum_, name in lines}


def version(files):
    """The version and the date, as ugi.md has them at its top."""
    return re.search(r"^\*\*Version (.+?)\.\*\*", files["ugi.md"].decode(), re.MULTILINE)[1]


def copy_of(root):
    """All files of a copy of this repository, as bytes by name."""
    files = {name: (root / name).read_bytes() for name in SHARED}
    for name, data in files.items():
        if b"\r" in data:
            sys.exit(f"{root / name} has not the ends of lines that it has in the repository")
    content = sha256(write_sums({name: sha256(data) for name, data in files.items()}).encode())
    files["SOURCE"] = SOURCE.format(version=version(files), content=content).encode()
    sums = {name: sha256(data) for name, data in files.items()}
    return {**files, "SHA256SUMS": write_sums(sums).encode()}


def files_in(folder):
    found = (path for path in folder.rglob("*") if path.is_file())
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in found}


def damage(files):
    """What a copy has that its own SHA256SUMS does not say. This needs no other files."""
    if "SHA256SUMS" not in files:
        return ["there is no SHA256SUMS"]
    sums = read_sums(files["SHA256SUMS"])
    wrong = []
    for name in sorted(sums.keys() | files.keys() - {"SHA256SUMS"}):
        if name not in files:
            wrong.append(f"{name} is missing")
        elif name not in sums:
            wrong.append(f"{name} does not belong here")
        elif sha256(files[name]) != sums[name]:
            wrong.append(f"{name} has been changed")
    return wrong


def check(library, root=ROOT):
    """What is wrong with the copy in this library. Nothing, if it is whole and that of today."""
    here, there = copy_of(root), files_in(library / "spec")
    wrong = damage(there)
    if wrong or here == there:
        return wrong
    names = [
        name for name in sorted(here.keys() | there.keys()) if here.get(name) != there.get(name)
    ]
    wrong = [f"the copy is whole, but not that of today: {', '.join(names)}"]
    if "ugi.md" in there and version(here) == version(there):
        wrong.append("ugi.md has the same date in both, which should move with every change")
    return wrong


def copy(library, root=ROOT):
    """Make the copy, or make it new. Files that did not come from here are left, and an error."""
    here, folder = copy_of(root), library / "spec"
    there = files_in(folder)
    came_from_here = read_sums(there.get("SHA256SUMS", b"")).keys() | here.keys()
    strange = sorted(there.keys() - came_from_here)
    if strange:
        sys.exit(f"{folder} has files that are not from here: {', '.join(strange)}")
    for name in there.keys() - here.keys():
        (folder / name).unlink()
    for name, data in here.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(data)
    return sorted(name for name in here.keys() | there.keys() if here.get(name) != there.get(name))


def main():
    about, _, more = __doc__.partition("\n\n")
    parser = argparse.ArgumentParser(
        description=about, epilog=more, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("library", nargs="+", type=pathlib.Path)
    parser.add_argument("--check", action="store_true", help="copy nothing, only look")
    args = parser.parse_args()
    failed = False
    for library in args.library:
        if not library.is_dir():
            sys.exit(f"there is no folder {library}")
        if args.check:
            wrong = check(library)
            failed = failed or bool(wrong)
            print(f"{library}: {'; '.join(wrong) or 'the copy is whole, and that of today'}")
        else:
            print(f"{library}: {', '.join(copy(library)) or 'nothing'} changed")
    sys.exit(failed)


if __name__ == "__main__":
    main()
