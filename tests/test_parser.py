import unittest
from fixture import fabric
from ibvisualizer.parser import parse

class ParserTests(unittest.TestCase):
    def test_bidirectional_dedup_and_down_ports(self):
        s = parse(fabric())
        self.assertEqual(len(s["nodes"]), 8)
        self.assertEqual(len(s["links"]), 6)
        self.assertEqual(len(s["ports"]), 14)
        self.assertTrue(all(l["reciprocal"] for l in s["links"]))
        self.assertEqual(s["issues"], [])
        self.assertEqual(s["ports"][0]["reported_rate_gbps"], 106.25)
        self.assertEqual(sum(p["state"] == "Down" for p in s["ports"]), 2)

    def test_unknown_input_retained_as_partial(self):
        s = parse(fabric() + "unexpected firmware message\n")
        self.assertEqual(s["coverage"], "partial")
        self.assertEqual(s["issues"][0]["raw"], "unexpected firmware message")
        with self.assertRaises(ValueError):
            parse("nothing useful")

    def test_repeated_observation_does_not_duplicate_links(self):
        s = parse(fabric() + fabric())
        self.assertEqual(len(s["links"]), 6)

    def test_missing_reverse_side_is_not_confirmed(self):
        text = fabric()
        text = text[:text.index("CA:")]
        s = parse(text)
        self.assertFalse(s["links"])
        self.assertTrue(s["issues"])

    def test_conflicting_peer_is_reported(self):
        s = parse(fabric() + fabric(swapped=True))
        self.assertTrue(s["issues"])
        self.assertTrue(any(l["conflict"] for l in s["links"]))

    def test_one_sided_peer_keeps_a_visible_warning(self):
        lines=fabric().splitlines()
        target=next(i for i,line in enumerate(lines) if "0x0000000000000011 " in line)
        lines[target]=' 0x0000000000000011 17 2[ ] ==( Down/ Polling)==> [ ] "" ( )'
        s=parse("\n".join(lines))
        self.assertTrue(any(not l["reciprocal"] for l in s["links"]))
        self.assertTrue(any("Only one endpoint" in i["message"] for i in s["issues"]))
