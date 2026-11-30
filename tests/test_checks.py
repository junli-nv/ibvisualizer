import copy
import unittest
from fixture import fabric
from ibvisualizer.parser import parse
from ibvisualizer.checks import compare, consistency, intent, operational

class CheckTests(unittest.TestCase):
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

    def test_explicit_plan_detects_actual_rewiring(self):
        findings=compare(self.bad,intent(self.good))
        self.assertEqual(len(findings),2)
        self.assertTrue(all(f["status"]=="rewired" and f["severity"]=="error" for f in findings))
        self.assertEqual(compare(self.good,intent(self.good)),[])

    def test_baseline_changes_are_not_confirmed_miswires(self):
        findings=compare(self.bad,self.good,baseline=True)
        self.assertTrue(any(f["status"]=="added" for f in findings))
        self.assertFalse(any(f["severity"]=="error" for f in findings))

    def test_absent_endpoint_is_unknown_not_missing_cable(self):
        plan=intent(self.good)
        self.good["ports"]=[]
        self.good["links"]=[]
        self.assertTrue(all(f["status"]=="unobserved" for f in compare(self.good,plan)))

    def test_one_sided_link_is_not_verified_plan_match(self):
        self.good["links"][0]["reciprocal"]=False
        finding=compare(self.good,intent(parse(fabric())))
        self.assertEqual(finding[0]["status"],"one-sided")

    def test_conflicting_plan_is_rejected(self):
        plan=intent(self.good)
        wrong=copy.deepcopy(plan["links"][0])
        wrong["b"]["port"]=99
        plan["links"].append(wrong)
        with self.assertRaises(ValueError):
            compare(self.good,plan)

    def test_majority_is_suspected_with_votes(self):
        findings=consistency(self.bad)
        self.assertEqual(len(findings),1)
        self.assertEqual(findings[0]["host"],"demo-03")
        self.assertEqual(findings[0]["votes"],2)
        self.assertEqual(findings[0]["status"],"suspected")
        self.assertEqual(consistency(self.good),[])

    def test_tie_does_not_invent_a_reference(self):
        self.assertEqual(consistency(parse(fabric(swapped=True,count=2))),[])
