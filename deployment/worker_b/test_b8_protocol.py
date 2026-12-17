import unittest

from b8_protocol import parse_compact, parse_full


class SemanticContract(unittest.TestCase):
    def test_strict_contract_and_no_repair(self):
        self.assertEqual(parse_compact('direct_vla|none')['targets'],[])
        self.assertEqual(parse_compact('plan_sequence|soup,milk')['targets'],['soup','milk'])
        for raw in ['```direct_vla|none```','direct_vla|drawer|extra',
                    'invent|cup','direct_vla|drawer name']:
            with self.assertRaises(ValueError):
                parse_compact(raw)
        for raw in ['```{} ```','{"route":"invent","targets":["cup"]}',
                    '{"route":"direct_vla","targets":[],"extra":1}']:
            with self.assertRaises(ValueError):
                parse_full(raw)


if __name__=='__main__':
    unittest.main()
