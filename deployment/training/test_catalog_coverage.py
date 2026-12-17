import unittest

from catalog_coverage import parse_objects


class CatalogCoverageTest(unittest.TestCase):
    def test_typed_bddl_group_can_name_multiple_same_class_instances(self):
        result = parse_objects("(:objects\n bowl_1 bowl_2 - bowl\n plate_1 - plate\n )")
        self.assertEqual(result, {"bowl_1": "bowl", "bowl_2": "bowl", "plate_1": "plate"})


if __name__ == "__main__":
    unittest.main()
