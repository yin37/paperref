import unittest

from paperref.parser import ParseError, find_doi, parse_document


class ParserTests(unittest.TestCase):
    def test_parse_basic(self):
        text = (
            "# T\n\n正文 [1]。\n\n## 参考文献\n\n"
            "[1] Alpha. 2020. DOI: 10.1000/abc.\n"
            "- [2] Beta. 2021.\n"
            "\n[3] Gamma\n continuation line\n"
        )
        doc = parse_document("x.md", text)
        self.assertEqual([r.number for r in doc.references], [1, 2, 3])
        self.assertEqual(doc.references[2].text, "Gamma continuation line")
        self.assertEqual(doc.ref_heading_line, 5)
        self.assertEqual(find_doi(doc.references[0].text), "10.1000/abc")
        self.assertIsNone(find_doi(doc.references[1].text))
        self.assertIn("正文", doc.body_lines[2])
        self.assertEqual(doc.body_lines[4], "")

    def test_missing_heading(self):
        with self.assertRaises(ParseError):
            parse_document("x.md", "no heading\n\n[1] a\n")

    def test_duplicate_numbers(self):
        text = "## 参考文献\n\n[1] A\n[1] B\n"
        doc = parse_document("x.md", text)
        self.assertEqual(doc.duplicate_numbers, [1])
        self.assertEqual(len(doc.references), 2)

    def test_code_fence_is_ignored(self):
        text = "# T\n\n```\n[1] not a citation\n```\n\n真引用[2]\n\n## 参考文献\n\n[1] A\n[2] B\n"
        doc = parse_document("x.md", text)
        self.assertNotIn("[1]", doc.body_lines[2])
        self.assertIn("真引用[2]", doc.body_lines[6])

    def test_english_heading(self):
        doc = parse_document("x.md", "body\n\n## References\n\n[1] A\n")
        self.assertEqual(doc.references[0].number, 1)


if __name__ == "__main__":
    unittest.main()
