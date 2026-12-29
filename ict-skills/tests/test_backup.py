"""Offline tests for backup.py: keeping notes sections another session added to the private repo."""
import importlib.util
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ict-india"))
spec = importlib.util.spec_from_file_location("backup", os.path.join(ROOT, "ict-india", "backup.py"))
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)

BEFORE = "# Notes\n\n## 1 Dec\n- a\n\n## 2 Dec\n- b\n"


class TestSharedNotes(unittest.TestCase):
    def test_sections_keep_headings_with_their_lines(self):
        self.assertEqual(B.sections(BEFORE), ["# Notes\n\n", "## 1 Dec\n- a\n\n", "## 2 Dec\n- b\n"])

    def test_a_section_added_elsewhere_is_kept(self):
        after = BEFORE + "\n## Desk test\n- rules\n"
        local = BEFORE + "\n## 3 Dec\n- c\n"
        self.assertEqual(B.remote_additions(BEFORE, after, local), ["## Desk test\n- rules\n"])

    def test_our_own_edit_of_a_section_wins(self):
        after = BEFORE.replace("- b", "- b (old wording)")
        local = BEFORE.replace("- b", "- b, corrected")
        self.assertEqual(B.remote_additions(BEFORE, after, local), [])

    def test_nothing_new(self):
        self.assertEqual(B.remote_additions(BEFORE, BEFORE, BEFORE), [])


if __name__ == "__main__":
    unittest.main()


class TestCopySkip(unittest.TestCase):
    def test_skipped_folder_is_left_out(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = os.path.join(tmp, "research"), os.path.join(tmp, "out")
            os.makedirs(os.path.join(src, "reports"))
            for rel in ("log.jsonl", os.path.join("reports", "x.pdf")):
                with open(os.path.join(src, rel), "w") as f:
                    f.write("1")
            B.copy(src, dst, skip={os.path.abspath(os.path.join(src, "reports"))})
            self.assertTrue(os.path.exists(os.path.join(dst, "log.jsonl")))
            self.assertFalse(os.path.exists(os.path.join(dst, "reports")))
