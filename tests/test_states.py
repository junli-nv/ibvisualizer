"""State interpretation uses synthetic records; no actual fabric validation."""
import json
import unittest

from fixture import ibdiagnet
from ibvisualizer.checks import operational, consistency
from ibvisualizer.parser import parse
from ibvisualizer.render import render
from ibvisualizer.states import state_ready, link_ready, evidence, differences
from ibvisualizer.topology import infer


def changed_uplink(logical='Active', physical='LinkUp'):
    raw = ibdiagnet()
    row = next(line for line in raw.splitlines() if line.startswith(' 1 sw37p1'))
    return raw.replace(row, row.replace('Active/', logical+'/').replace('LinkUp', physical), 1)


class StateTests(unittest.TestCase):
    def test_every_known_pair_and_unknown_values_get_specific_guidance(self):
        logical = ('Down', 'Initialize', 'Armed', 'Active', 'NoChange', '?(5)', 'FutureLogical')
        physical = ('Sleep', 'Polling', 'Disabled', 'PortConfigurationTraining',
                    'LinkUp', 'LinkErrorRecovery', 'PhyTest', 'Disabled by chassis manager',
                    'NoChange', '?(8)', 'FuturePhysical')
        for lstate in logical:
            for pstate in physical:
                with self.subTest(logical=lstate, physical=pstate):
                    snapshot = parse(changed_uplink(lstate, pstate))
                    findings = operational(snapshot)
                    ready = lstate == 'Active' and pstate == 'LinkUp'
                    self.assertEqual(len(findings), 0 if ready else 1)
                    if not ready:
                        finding = findings[0]
                        self.assertEqual(finding['status'], 'physical-state-review' if lstate == 'Active' else 'not-active')
                        row = next(r for r in finding['state_evidence'] if r['node'].endswith('0001'))
                        self.assertEqual((row['state'], row['physical_state']), (lstate, pstate))
                        self.assertTrue(row['interpretation'])
                        self.assertTrue(row['guidance'])
                        self.assertTrue(row['lines'])
                        if 'Future' in lstate+pstate or '?' in lstate+pstate:
                            self.assertIn('unrecognized', row['interpretation'])
                        if 'NoChange' in (lstate, pstate):
                            self.assertIn('sentinel', row['interpretation'])
                        if pstate == 'LinkErrorRecovery':
                            self.assertIn('error counters', row['guidance'])
                        if lstate in ('Initialize', 'Armed'):
                            self.assertIn('Subnet Manager', row['guidance'])

    def test_active_with_bad_physical_state_stays_observed_but_not_in_capacity(self):
        for phy in ('Polling', 'Disabled', 'LinkErrorRecovery', 'Phy Test', 'NoChange', '?(8)'):
            with self.subTest(physical=phy):
                snapshot = parse(changed_uplink(physical=phy))
                self.assertEqual(len(snapshot['links']), 7)
                bad = operational(snapshot)[0]['observed'][0]
                self.assertTrue(bad['active'], 'logical Active must remain a distinct observation')
                self.assertFalse(bad['state_ready'])
                self.assertFalse(link_ready(bad))
                topology = infer(snapshot)
                capacity = next(c for c in topology['capacity'] if c['node'].endswith('0001'))
                self.assertEqual(capacity['uplink_ports'], 1)
                self.assertEqual(capacity['active_uplink_ports'], 0)
                self.assertEqual(capacity['active_downlink_ports'], 1)
                self.assertEqual(capacity['status'], 'no-active-uplink')

    def test_idle_unconnected_states_are_explained_without_inventing_faults(self):
        for phy in ('Polling', 'Sleep', 'Disabled', 'Disabled by chassis manager'):
            raw = 'Switch: 0x1 switch:\n 1 1[ ] ==(Down/ '+phy+')==> [ ] "" ( )\n'
            snapshot = parse(raw)
            self.assertEqual(snapshot['links'], [])
            self.assertEqual(operational(snapshot), [])
            self.assertTrue(evidence(snapshot['ports'])[0]['interpretation'])

    def test_unconnected_recovery_test_unknown_and_logical_up_are_reviewed(self):
        for logical, phy in (('Down', 'LinkErrorRecovery'), ('Down', 'PhyTest'),
                             ('Down', '?(8)'), ('NoChange', 'Polling'), ('Active', 'LinkUp')):
            raw = 'Switch: 0x1 switch:\n 1 1[ ] ==('+logical+'/ '+phy+')==> [ ] "" ( )\n'
            snapshot = parse(raw)
            self.assertEqual(snapshot['links'], [])
            findings = operational(snapshot)
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0]['status'], 'port-state-review')
            self.assertNotIn('observed', findings[0])
            self.assertIn('No resolved peer', findings[0]['state_notes'][-1])

    def test_both_endpoint_and_repeated_state_differences_are_retained(self):
        snapshot = parse(changed_uplink('Armed'))
        finding = operational(snapshot)[0]
        self.assertIn('endpoints report different states', ' '.join(finding['state_notes']))
        records = finding['observed'][0]['observations']
        records = records + [dict(records[0], state='Initialize', line=999)]
        self.assertIn('Repeated records', ' '.join(differences(records)))
        self.assertEqual(len(evidence(records)), 3)
        self.assertFalse(state_ready(records))

    def test_superseded_unconnected_state_records_survive_html_and_diagnosis(self):
        raw = ('Switch: 0x1 switch:\n'
               ' 1 1[ ] ==(Down/ Polling)==> [ ] "" ( )\n'
               ' 1 1[ ] ==(Down/ Disabled)==> [ ] "" ( )\n')
        snapshot = parse(raw)
        self.assertEqual(len(snapshot['ports']), 1)
        self.assertEqual(len(snapshot['extra_observations']), 1)
        finding = operational(snapshot)[0]
        self.assertEqual(len(finding['state_evidence']), 2)
        self.assertIn('Repeated records', ' '.join(finding['state_notes']))
        html = render(snapshot)
        data = json.loads(html.split('<script id="data" type="application/json">')[1].split('</script>')[0])
        self.assertEqual({p['physical_state'] for p in data['ports']+data['extra_observations']}, {'Polling', 'Disabled'})

    def test_state_and_count_assessments_use_different_observed_and_ready_sets(self):
        snapshot = parse(changed_uplink('Initialize'))
        finding = operational(snapshot)[0]
        self.assertEqual(finding['status'], 'not-active')
        self.assertEqual(len(finding['observed']), 1)
        self.assertTrue(finding['observed'][0]['reciprocal'])
        consistency(snapshot)
        topology = infer(snapshot)
        self.assertFalse(any(f['status'] == 'unobserved-peer-pattern' for f in topology['findings']))
