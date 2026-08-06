import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from repair_pdf import looks_like_quartz_offset, quartz_mapping


class RepairProfileTests(unittest.TestCase):
    def test_preview_profile_maps_shifted_printable_characters(self):
        cids = {3, 36, 37, 44, 68, 72, 76, 81, 86, 87, 88, 98}
        self.assertTrue(looks_like_quartz_offset(cids))
        mapping = quartz_mapping(cids)
        self.assertEqual(mapping[36], "A")
        self.assertEqual(mapping[68], "a")
        self.assertEqual(mapping[3], " ")
        self.assertEqual(mapping[98], "•")

    def test_non_preview_cids_are_not_misclassified(self):
        cids = {3, 36, 37, 44, 68, 72, 76, 81, 86, 87, 88, 98, 512}
        self.assertFalse(looks_like_quartz_offset(cids))


if __name__ == "__main__":
    unittest.main()
