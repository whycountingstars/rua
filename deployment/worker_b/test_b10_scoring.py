import unittest

from b10_analyze import ALIASES, extract, wilson


class EntityScoring(unittest.TestCase):
    def test_color_and_multiple_targets_preserved(self):
        self.assertEqual(extract('{"targets":["yellow_and_blue_cup","frame"]}',{}),
                         ['yellow_and_blue_cup','frame'])
        self.assertNotEqual(set(extract('{"targets":["yellow_cup","blue_cup"]}',{})),
                            {'yellow_and_blue_cup'})
        self.assertEqual(extract('{"targets":[]}',{}),[])

    def test_schema_and_duplicate_aliases_rejected(self):
        for raw in ['{"targets":["red cube"]}',
                    '{"targets":["milk","milk_carton"]}',
                    '{"targets":["frame"],"complete":true}',
                    '```json {"targets":[]} ```']:
            with self.assertRaises(ValueError):
                extract(raw,ALIASES)

    def test_small_sample_uncertainty(self):
        low,high=wilson(10,12)
        self.assertLess(low,.9)
        self.assertGreater(high,10/12)
        low,high=wilson(113,113)
        self.assertLess(low,1)
        self.assertAlmostEqual(high,1)


if __name__=='__main__':
    unittest.main()
