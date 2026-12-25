import unittest

from tools.render_references import NOTES, pages


class ReferenceTests(unittest.TestCase):
    def test_shipped_apis_match_discovery(self):
        for path, generated in pages():
            with self.subTest(path=path):
                content = path.read_text(encoding="utf-8")
                header, marker, notes = content.partition(NOTES)
                if marker:
                    self.assertTrue(notes.strip())
                    self.assertEqual(header + marker + "\n", generated)
                else:
                    self.assertEqual(content, generated)
