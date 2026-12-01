import unittest
from fixture import fabric
from ibvisualizer.parser import parse
from ibvisualizer.checks import consistency, operational

class CheckTests(unittest.TestCase):
    def test_different_endpoint_states_do_not_split_an_observed_connection(self):
        baseline = parse(fabric())
        for state in ('Down', 'Initialize', 'Armed', 'NoChange', '?(5)'):
            with self.subTest(state=state):
                snapshot = parse(fabric().replace('Active/', state+'/', 1))
                self.assertEqual(len(snapshot['links']), len(baseline['links']))
                findings = operational(snapshot)
                self.assertEqual(len(findings), 1)
                link = findings[0]['observed'][0]
                self.assertTrue(link['reciprocal'])
                self.assertEqual({r['state'] for r in link['observations']}, {'Active', state})

    def test_rdma_swaps_are_checked_and_coverage_is_explicit(self):
        snapshot = parse(fabric(swapped=True).replace('HCA-1', 'rdma_0').replace('HCA-2', 'rdma_1'))
        self.assertEqual(len(consistency(snapshot)), 1)
        self.assertEqual(snapshot['check_coverage']['checked_hosts'], 3)
        snapshot = parse(fabric().replace('demo-01', 'localhost'))
        consistency(snapshot)
        self.assertEqual(snapshot['check_coverage']['ambiguous_adapters'], 2)
        self.assertEqual(snapshot['check_coverage']['ungrouped_adapters'], 2)
        self.assertEqual(snapshot['check_coverage']['recognized_hosts'], 2)

    def test_initialize_peers_are_observations_and_idle_down_is_not_a_fault(self):
        snapshot = parse(fabric().replace('Active/', 'Initialize/'))
        findings = operational(snapshot)
        self.assertEqual(len(findings), 6)
        self.assertTrue(all(f['category'] == 'observation' and f['severity'] == 'warning' for f in findings))
        self.assertEqual(operational(parse(fabric())), [])

    def setUp(self):
        self.good=parse(fabric())
        self.bad=parse(fabric(swapped=True))

    def test_majority_is_suspected_with_votes(self):
        findings=consistency(self.bad)
        self.assertEqual(len(findings),1)
        self.assertEqual(findings[0]["host"],"demo-03")
        self.assertEqual(findings[0]["votes"],2)
        self.assertEqual(findings[0]["status"],"suspected")
        self.assertEqual(consistency(self.good),[])

    def test_tie_does_not_invent_a_reference(self):
        self.assertEqual(consistency(parse(fabric(swapped=True,count=2))),[])
