import unittest

from deployment.local_rua.offline.prepare_paco_subset import select_parts


def document():
    return {
        "categories": [{"id": 1, "name": "mug"}, {"id": 2, "name": "mug:handle"}],
        "images": [{"id": 10}],
        "annotations": [
            {"id": 101, "image_id": 10, "category_id": 1},
            {
                "id": 102,
                "image_id": 10,
                "category_id": 2,
                "obj_ann_id": 101,
                "area": 20,
                "segmentation": [[1, 1, 2, 1, 1, 2]],
            },
        ],
    }


class PacoSubsetTests(unittest.TestCase):
    def test_part_mask_and_exact_parent_annotation_are_retained(self):
        source = document()
        subset, stats = select_parts(source)
        self.assertEqual(len(subset["annotations"]), 2)
        part = next(row for row in subset["annotations"] if row["id"] == 102)
        self.assertEqual(part, source["annotations"][1])
        self.assertEqual(stats["part_counts"]["mug:handle"], 1)

    def test_parent_on_different_image_is_rejected(self):
        source = document()
        source["annotations"][0]["image_id"] = 11
        with self.assertRaisesRegex(ValueError, "Invalid parent linkage"):
            select_parts(source)

    def test_parent_of_wrong_object_category_is_rejected(self):
        source = document()
        source["categories"][0]["name"] = "bottle"
        with self.assertRaisesRegex(ValueError, "Invalid parent linkage"):
            select_parts(source)


if __name__ == "__main__":
    unittest.main()
