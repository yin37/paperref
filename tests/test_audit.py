import unittest

from paperref.audit import audit, expand_citation
from paperref.parser import parse_document

SAMPLE = """# T

第一句 [1]，第二句 [2-3]。行内 `[2]` 不算。引用缺失 [9]。

## 参考文献

[1] A
[2] B
[3] C
[4] D
"""


class ExpandTests(unittest.TestCase):
    def test_ranges_and_commas(self):
        self.assertEqual(expand_citation("1,2,5-7"), [1, 2, 5, 6, 7])
        self.assertEqual(expand_citation("3–5"), [3, 4, 5])
        self.assertEqual(expand_citation("8"), [8])


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.doc = parse_document("x.md", SAMPLE)
        self.res = audit(self.doc, context=26)

    def test_counts(self):
        # [1], [2-3] 展开为 2、3，[9]；行内代码里的 [2] 不算
        self.assertEqual([c.ref for c in self.res.citations], [1, 2, 3, 9])

    def test_dangling_and_uncited(self):
        self.assertEqual(self.res.dangling, [9])
        self.assertEqual(self.res.uncited, [4])
        self.assertEqual(self.res.cited_numbers, [1, 2, 3])

    def test_prefix_context(self):
        first = self.res.citations[0]
        self.assertIn("第一句", first.prefix)
        self.assertIn("第二句", self.res.citations[1].prefix)

    def test_missing_numbers(self):
        doc = parse_document("x.md", "x [1]\n\n## 参考文献\n\n[1] A\n[3] C\n")
        res = audit(doc)
        self.assertEqual(res.missing_numbers, [2])
        self.assertEqual(res.uncited, [3])


if __name__ == "__main__":
    unittest.main()
