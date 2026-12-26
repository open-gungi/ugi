"""Tests copy_spec.py.    python tools/test_copy_spec.py"""

import pathlib
import re
import shutil
import tempfile
import unittest

import copy_spec


class CopyTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.library = pathlib.Path(folder.name, "library")
        self.spec = self.library / "spec"
        self.library.mkdir()
        copy_spec.copy(self.library)
        # Another state of this repository, to be changed.
        self.root = pathlib.Path(folder.name, "root")
        for name in copy_spec.SHARED:
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(copy_spec.ROOT / name, self.root / name)

    def append(self, path, data):
        path.write_bytes(path.read_bytes() + data)

    def test_a_new_copy(self):
        self.assertEqual(copy_spec.check(self.library), [])
        self.assertEqual(copy_spec.copy(self.library), [])

    def test_what_a_library_sees_by_itself(self):
        """With SHA256SUMS alone every kind of damage is found."""
        self.append(self.spec / "ugi.md", b"\n")
        self.append(self.spec / "SOURCE", b"\n")
        (self.spec / "conformance/cases.json").unlink()
        (self.spec / "client/more.json").touch()
        wrong = [
            "SOURCE has been changed",
            "client/more.json does not belong here",
            "conformance/cases.json is missing",
            "ugi.md has been changed",
        ]
        self.assertEqual(copy_spec.damage(copy_spec.files_in(self.spec)), wrong)
        self.assertEqual(copy_spec.check(self.library), wrong)
        shutil.rmtree(self.spec)
        self.assertEqual(copy_spec.check(self.library), ["there is no SHA256SUMS"])

    def test_other_ends_of_lines(self):
        for path in (self.spec / name for name in ("ugi.md", "SHA256SUMS")):
            path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
        self.assertEqual(copy_spec.check(self.library), ["ugi.md has been changed"])
        copy_spec.copy(self.library)
        self.assertEqual(copy_spec.check(self.library), [])
        self.append(self.root / "ugi.md", b"\r\n")
        with self.assertRaisesRegex(SystemExit, "ends of lines"):
            copy_spec.copy(self.library, self.root)

    def test_an_old_copy(self):
        self.append(self.root / "client/client.md", b"More.\n")
        self.assertEqual(copy_spec.damage(copy_spec.files_in(self.spec)), [])
        changed = ["SHA256SUMS", "SOURCE", "client/client.md"]
        old = f"the copy is whole, but not that of today: {', '.join(changed)}"
        wrong = copy_spec.check(self.library, self.root)
        self.assertEqual(wrong[0], old)
        self.assertRegex(wrong[1], "the same date")
        self.assertEqual(copy_spec.copy(self.library, self.root), changed)
        self.assertEqual(copy_spec.check(self.library, self.root), [])

    def test_an_old_copy_with_another_date(self):
        text = (self.root / "ugi.md").read_text(encoding="utf-8")
        text = re.sub(r"draft of [\d-]+", "draft of 2100-01-01", text, count=1)
        (self.root / "ugi.md").write_text(text, encoding="utf-8", newline="\n")
        self.assertEqual(len(copy_spec.check(self.library, self.root)), 1)

    def test_files_that_go(self):
        """What came from here and is no longer shared goes; what did not come from here stays."""
        shared = copy_spec.SHARED.copy()
        self.addCleanup(copy_spec.SHARED.extend, shared)
        self.addCleanup(copy_spec.SHARED.clear)
        copy_spec.SHARED.remove("client/vectors.json")
        (self.spec / "notes.txt").touch()
        with self.assertRaisesRegex(SystemExit, r"not from here: notes\.txt"):
            copy_spec.copy(self.library)
        self.assertTrue((self.spec / "client/vectors.json").exists())
        (self.spec / "notes.txt").unlink()
        copy_spec.copy(self.library)
        self.assertFalse((self.spec / "client/vectors.json").exists())

    def test_nothing_is_forgotten(self):
        """Every file in the shared folders is in the list."""
        folders = {pathlib.PurePath(name).parts[0] for name in copy_spec.SHARED if "/" in name}
        paths = [path for folder in folders for path in (copy_spec.ROOT / folder).rglob("*")]
        found = [path.relative_to(copy_spec.ROOT).as_posix() for path in paths if path.is_file()]
        found += [path.name for path in copy_spec.ROOT.glob("ugi*")]
        self.assertEqual(sorted(found), sorted(copy_spec.SHARED))


if __name__ == "__main__":
    unittest.main()
