import unittest
from fixture import fabric, ibdiagnet
from ibvisualizer.parser import parse

class ParserTests(unittest.TestCase):
    def test_logical_and_physical_state_spellings_are_preserved(self):
        # Format coverage, not a claim that every Cartesian pair is a valid
        # operating state. Names follow rdma-core dump.c and NVOS telemetry.
        logical = ('NoChange', 'Down', 'Initialize', 'Armed', 'Active', '?(5)',
                   'No State Change', 'Future-State (9)')
        physical = ('NoChange', 'Sleep', 'Polling', 'Disabled',
                    'PortConfigurationTraining', 'LinkUp', 'LinkErrorRecovery',
                    'PhyTest', 'Phy Test', 'Disabled by chassis manager', '?(8)')
        for state in logical:
            for phy in physical:
                for prefix in ('1X 212.5 Gbps', '1X 212.5 Gbps ', '1X ', ''):
                    with self.subTest(state=state, physical=phy, prefix=prefix):
                        raw = ibdiagnet().replace('1X 212.5 Gbps Active/ LinkUp',
                                                 prefix + state + '/ ' + phy)
                        snapshot = parse(raw)
                        record = snapshot['ports'][0]
                        self.assertEqual((record['state'], record['physical_state']), (state, phy))
                        self.assertIn(prefix + state + '/ ' + phy, record['raw'])
                        link = next(l for l in snapshot['links'] if any(
                            r['line'] == record['line'] for r in l['observations']))
                        self.assertEqual(link['active'], state == 'Active')

    def test_repeated_physical_state_conflict_is_not_silently_ignored(self):
        raw = ibdiagnet()
        row = next(line for line in raw.splitlines() if '1 sw1p1[ ]' in line)
        raw = raw.replace(row, row + '\n' + row.replace('LinkUp', 'LinkErrorRecovery'), 1)
        snapshot = parse(raw)
        self.assertTrue(any(i['message'] == 'Conflicting observations for one local port'
                            for i in snapshot['issues']))
        records = [p for l in snapshot['links'] for p in l['observations'] if p['node'] == '0x0000000000000001'
                   and p['port'] == 'sw1p1']
        self.assertEqual({p['physical_state'] for p in records}, {'LinkUp', 'LinkErrorRecovery'})

    def test_ibdiagnet_rate_unit_may_touch_logical_state(self):
        for state in ('Initialize', 'Active', 'UnknownState'):
            raw = ibdiagnet().replace('Gbps Active/', 'Gbps'+state+'/')
            snapshot = parse(raw)
            rated = [p for p in snapshot['ports'] if p['reported_rate_gbps'] is not None]
            self.assertEqual({p['state'] for p in rated}, {state})
            self.assertTrue(all(p['physical_state'] == 'LinkUp' for p in rated))
            self.assertTrue(all(('Gbps'+state+'/') in p['raw'] for p in rated))
            self.assertTrue(all(l['active'] == (state == 'Active') for l in snapshot['links']))

    def test_ibdiagnet_named_ports_preserve_every_record_and_unit_context(self):
        raw = ibdiagnet(); s = parse(raw)
        self.assertEqual(len(s['ports']), 16)
        self.assertEqual(len(s['links']), 7)
        self.assertEqual(s['issues'], [])
        self.assertTrue(all(l['reciprocal'] and not l['conflict'] for l in s['links']))
        self.assertEqual(s['collected_at'], '2026-12-01T07:41:12+00:00')
        self.assertEqual(len(s['source_comments']), sum(line.startswith('#') for line in raw.splitlines()))
        self.assertEqual(s['source_metadata']['Running version'], ['"IBDIAGNET synthetic"'])
        host = [p for p in s['ports'] if p['node'] == '0x0000000000000011']
        self.assertEqual(len(host), 2)
        self.assertEqual({p['port'] for p in host}, {'ibB3D0F0HCA0p1s3'})
        self.assertEqual({p['port_context'] for p in host}, {'0x0000000000000001', '0x0000000000000002'})
        self.assertTrue(any(p['port'] == 149 and isinstance(p['port'], int) for p in s['ports']))
        self.assertTrue(any(p['port'] == 'FNM1' and p['remote_port'] is None for p in s['ports']))
        source_rows = [line for line in raw.splitlines() if '==(' in line]
        self.assertEqual([p['raw'] for p in s['ports']], source_rows)

    def test_named_port_unit_context_does_not_hide_unrelated_conflicting_peers(self):
        raw = ibdiagnet().replace('MF0;demo-leaf:Q3400_RA/U2', 'MF0;different-switch:Q3400_RA/U2')
        s = parse(raw)
        self.assertTrue(any(l['conflict'] for l in s['links']))
        self.assertTrue(any(i['message'] == 'One port is associated with conflicting peers' for i in s['issues']))

    def test_named_port_one_sided_unit_keeps_its_own_warning(self):
        raw = ibdiagnet()
        raw = '\n'.join(line for line in raw.splitlines()
                        if not (line.startswith(' 0x0000000000000011') and '==> 2 ' in line))
        s = parse(raw)
        self.assertEqual(sum(not l['reciprocal'] for l in s['links']), 1)
        self.assertFalse(any(l['conflict'] for l in s['links']))
        self.assertTrue(any(i['message'] == 'Only one endpoint confirms this connection' for i in s['issues']))

    def test_conflicting_capture_times_remain_unknown(self):
        s = parse(ibdiagnet() + '# Running timestamp : 2026-12-02 07:41:12 UTC +0000\n')
        self.assertNotIn('collected_at', s)
        self.assertEqual(len(s['source_metadata']['Running timestamp']), 2)

    def test_mixed_named_and_numeric_adapter_slots_can_be_checked(self):
        raw = ibdiagnet().replace('==> 11 ibB3D0F0HCA0p1s3', '==> 11 1', 1)
        raw = raw.replace('0x0000000000000011 11 ibB3D0F0HCA0p1s3', '0x0000000000000011 11 1', 1)
        s = parse(raw)
        self.assertEqual(s['issues'], [])
        self.assertEqual({p['port'] for p in s['ports'] if p['node'] == '0x0000000000000011'},
                         {1, 'ibB3D0F0HCA0p1s3'})
        from ibvisualizer.checks import consistency
        from ibvisualizer.topology import infer
        self.assertEqual(consistency(s), [])
        self.assertEqual(infer(s)['unresolved_switches'], 0)

    def test_rdma_names_group_without_equating_other_naming_families(self):
        s = parse(fabric().replace('HCA-1', 'rdma_0').replace('HCA-2', 'rdma_1'))
        self.assertEqual(len({n['host'] for n in s['nodes'] if n['host']}), 3)
        self.assertEqual({n['adapter'] for n in s['nodes'] if n['host']}, {'rdma_0', 'rdma_1'})

    def test_generic_and_duplicate_adapter_host_names_stay_separate(self):
        for text in (fabric().replace('demo-01', 'localhost'),
                     fabric().replace('demo-02', 'demo-01')):
            with self.subTest(text=text):
                s = parse(text)
                ambiguous = [n for n in s['nodes'] if n['host_ambiguous']]
                self.assertTrue(ambiguous)
                self.assertTrue(all(n['host'] is None and n['host_candidate'] for n in ambiguous))
                self.assertTrue(any(i['category'] == 'identity' for i in s['issues']))
                from ibvisualizer.parser import normalize_hosts
                original_issues = list(s['issues'])
                self.assertEqual(normalize_hosts(s)['issues'], original_issues)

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
