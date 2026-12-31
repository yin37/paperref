import unittest

from paperref.crossref import CrossrefMeta, compare, status_of
from paperref.parser import find_doi

REF = (
    "HE K, ZHANG X, REN S, et al. Deep residual learning for image recognition[C]//"
    "2016 IEEE Conference on Computer Vision and Pattern Recognition (CVPR). 2016: 770-778. "
    "DOI: 10.1109/CVPR.2016.90."
)
META = CrossrefMeta(
    doi="10.1109/CVPR.2016.90",
    title="Deep residual learning for image recognition",
    year="2016",
)


class CrossrefCompareTests(unittest.TestCase):
    def test_find_doi_strips_trailing_dot(self):
        self.assertEqual(find_doi(REF), "10.1109/CVPR.2016.90")

    def test_match(self):
        cmp = compare(REF, META)
        self.assertTrue(cmp["title_ok"])
        self.assertTrue(cmp["year_ok"])
        self.assertEqual(status_of(cmp), "ok")

    def test_year_mismatch(self):
        meta = CrossrefMeta(doi=META.doi, title=META.title, year="2019")
        cmp = compare(REF, meta)
        self.assertFalse(cmp["year_ok"])
        self.assertEqual(status_of(cmp), "mismatch")

    def test_missing_year_in_ref_is_not_failure(self):
        cmp = compare("HE K. Deep residual learning for image recognition. 2016.", META)
        self.assertTrue(cmp["year_ok"])

    def test_chinese_ref_with_english_meta_is_not_mismatch(self):
        ref = (
            "曹家乐, 李亚利, 孙汉卿, 等. 基于深度学习的视觉目标检测技术综述[J]. 中国图象图形学报, "
            "2022, 27(6): 1697-1722. DOI: 10.11834/jig.220069."
        )
        meta = CrossrefMeta(
            doi="10.11834/jig.220069",
            title="A survey on deep learning based visual object detection",
            year="2022",
            volume="27",
            issue="6",
            page="1697-1722",
        )
        cmp = compare(ref, meta)
        self.assertIsNone(cmp["title_ok"])
        self.assertEqual(status_of(cmp), "ok")
        self.assertTrue(cmp["volume_ok"])
        self.assertTrue(cmp["page_ok"])


if __name__ == "__main__":
    unittest.main()
