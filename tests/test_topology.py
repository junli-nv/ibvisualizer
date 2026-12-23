"""Build-stage hierarchy, wiring hypotheses and explicit role constraints."""
from collections import defaultdict
from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import tempfile
import unittest

from ibvisualizer.cli import main
from ibvisualizer.parser import parse
from ibvisualizer.topology import infer, name_role_candidates
from fixture import ibdiagnet_management


def network(names, edges):
    """Create real parser input with arbitrary names and explicit endpoint ports."""
    ids = {name: i + 1 for i, name in enumerate(names)}
    ports = defaultdict(list)
    for a, ap, b, bp in edges:
        ports[a].append((ap, b, bp)); ports[b].append((bp, a, ap))
    lines = []
    for name, (kind, description) in names.items():
        prefix = '0x%016x ' % ids[name]
        lines.append(kind + ': ' + (prefix if kind == 'Switch' else '') + description + ':')
        for port, peer, peer_port in sorted(ports[name]):
            lines.append((' ' + (prefix if kind == 'CA' else '') +
                          '%d %d[ ] ==( 1X 212.5 Gbps Active/ LinkUp)==> %d %d[ ] "%s" ( )') %
                         (ids[name], port, ids[peer], peer_port, names[peer][1]))
    return '\n'.join(lines), {name: '0x%016x' % number for name, number in ids.items()}


def two_tier(extra=(), removed=()):
    # Misleading names deliberately say SPINE on the host-facing tier.
    names = {**{'l%d' % i: ('Switch', 'wrong-SPINE-%d' % i) for i in range(4)},
             **{'s%d' % i: ('Switch', 'wrong-LEAF-%d' % i) for i in range(4)},
             **{'h%d' % i: ('CA', 'host-%d rdma_0' % i) for i in range(4)}}
    edges = [('l%d' % i, j + 1, 's%d' % j, i + 1) for i in range(4) for j in range(4)]
    edges += [('l%d' % i, 20, 'h%d' % i, 1) for i in range(4)]
    edges = [edge for edge in edges if edge not in removed] + list(extra)
    return network(names, edges)


def sparse_two_sided(cx7=True):
    # Names deliberately carry no role hints; only one far-side Leaf has a CA.
    names = {'c%d' % i: ('Switch', 'middle-%d' % i) for i in range(4)}
    edges = []
    for side in ('a', 'b'):
        for i in range(4):
            names[side + 'l%d' % i] = ('Switch', '%s-edge-%d' % (side, i))
            names[side + 's%d' % i] = ('Switch', '%s-transit-%d' % (side, i))
            for j in range(4):
                edges.append((side + 'l%d' % i, j + 1, side + 's%d' % j, i + 1))
                edges.append((side + 's%d' % i, j + 10, 'c%d' % j,
                              i + (1 if side == 'a' else 10)))
        for i in range(4 if side == 'a' else int(cx7)):
            names[side + 'h%d' % i] = ('CA', 'host-%d rdma_0' % i if side == 'a'
                                      else 'MT4129 ConnectX7   Mellanox Technologies')
            edges.append((side + 'l%d' % i, 30, side + 'h%d' % i, 1))
    return network(names, edges)


class TopologyTests(unittest.TestCase):
    def test_accepted_names_fill_unknown_roles_without_replacing_structural_or_manual_roles(self):
        text, ids = two_tier(removed=[('l0', 20, 'h0', 1)])
        # The empty edge now has a useful name; all other names deliberately
        # disagree with structural roles and must remain only review clues.
        text = text.replace('wrong-SPINE-0', 'MF0;box-LF-00:Q3400_RA/U1')
        snapshot = parse(text)
        original_ports = [dict(p) for p in snapshot['ports']]
        original_links = json.dumps(snapshot['links'], sort_keys=True)
        baseline = infer(snapshot)
        candidates = name_role_candidates(snapshot)
        self.assertEqual(candidates, {ids['l0']: 'leaf'})
        self.assertIsNone(next(n for n in baseline['switches'] if n['node'] == ids['l0'])['layer'])
        self.assertNotIn('name_role_assumptions', snapshot)

        named = infer(snapshot, name_roles=candidates)
        leaf = next(n for n in named['switches'] if n['node'] == ids['l0'])
        self.assertEqual(leaf['layer'], 0)
        self.assertEqual(leaf['role_source'], 'name-inferred')
        self.assertEqual(leaf['name_role_evidence']['structural_alternatives'], [0, 2])
        self.assertIsNone(leaf['name_role_evidence']['structural_layer'])
        self.assertEqual(snapshot['role_overrides'], {})
        self.assertEqual(snapshot['name_role_assumptions'], candidates)
        before = {n['node']: n for n in baseline['switches']}
        for record in named['switches']:
            if record['node'] != ids['l0']:
                self.assertEqual(record, before[record['node']])
        self.assertEqual(snapshot['ports'], original_ports)
        self.assertEqual(json.dumps(snapshot['links'], sort_keys=True), original_links)
        self.assertEqual(infer(snapshot), named, 'accepted hypotheses survive re-analysis')
        manual = infer(snapshot, {ids['l0']: 'core'})
        explicit = next(n for n in manual['switches'] if n['node'] == ids['l0'])
        self.assertEqual(explicit['layer'], 2)
        self.assertEqual(explicit['role_source'], 'specified')
        self.assertEqual(snapshot['name_role_assumptions'], {})

    def test_name_candidates_require_distinct_tokens_and_ignore_model_and_ca_names(self):
        descriptions = ['LF', 'site-lf01', 'site-SP-02', 'site.spine03', 'CORE-1',
                        'MF0;box:SPINE/U1', 'SPARE', 'LEAFLET', 'LF-SP-01', 'worker',
                        'MF0;box-LEAF-01:CORE/U1']
        names = {'s%d' % i: ('Switch', description) for i, description in enumerate(descriptions)}
        names['h'] = ('CA', 'worker HCA-1')
        edges = [('s%d' % i, 1, 'h', i + 1) for i in range(len(descriptions))]
        text, ids = network(names, edges)
        snapshot = parse(text)
        infer(snapshot)
        # Make all switches unresolved to isolate recognition from hierarchy.
        for record in snapshot['topology']['switches']:
            record['layer'] = None
        expected = {ids['s%d' % i]: role for i, role in
                    [(0, 'leaf'), (1, 'leaf'), (2, 'spine'), (3, 'spine'), (4, 'core'), (10, 'leaf')]}
        self.assertEqual(name_role_candidates(snapshot), expected)
        self.assertNotIn(ids['h'], expected)

    def test_sparse_multi_host_twins_anchor_without_access_majority(self):
        names = {**{'l%d' % i: ('Switch', 'edge-%d' % i) for i in range(4)},
                 **{'s%d' % i: ('Switch', 'transit-%d' % i) for i in range(3)},
                 **{'h%d' % i: ('CA', 'host-%d mlx5_0' % i) for i in range(4)}}
        edges = [('l%d' % i, j + 1, 's%d' % j, i + 1)
                 for i in range(4) for j in range(3)]
        edges += [('l%d' % i, 20 + j, 'h%d' % (2 * i + j), 1)
                  for i in range(2) for j in range(2)]
        text, ids = network(names, edges)
        snapshot = parse(text)
        topology = infer(snapshot)
        records = {n['node']: n for n in topology['switches']}
        for i in range(2):
            self.assertEqual(records[ids['l%d' % i]]['layer'], 0)
            self.assertEqual(records[ids['l%d' % (i + 2)]]['layer_alternatives'], [0, 2])
            self.assertIsNone(records[ids['l%d' % (i + 2)]]['layer'])
        self.assertTrue(all(records[ids['s%d' % i]]['layer'] == 1 for i in range(3)))
        self.assertEqual(topology['unresolved_switches'], 2)
        self.assertFalse(any(n['layer'] == 2 for n in topology['switches']))
        self.assertEqual(topology['findings'], [])

        # Explicit non-Leaf assignments cannot serve as access references.
        overridden = infer(snapshot, {ids['l0']: 'spine'})
        self.assertEqual(next(n for n in overridden['switches'] if n['node'] == ids['l0'])['layer'], 1)
        self.assertFalse(any(n['layer'] == 0 for n in overridden['switches']))

        # Adapter multiplicity, generic CA labels and unreliable links do not
        # establish replicated multi-host attachments.
        for case in ('one-host', 'generic', 'one-sided', 'conflict', 'management', 'aggregation'):
            with self.subTest(case=case):
                current = parse(text)
                for node in current['nodes']:
                    if node['kind'] == 'CA':
                        if case == 'one-host':
                            node['host'] = 'same-host'
                        elif case == 'generic':
                            node['host'] = None
                        elif case == 'aggregation':
                            node['internal'] = True
                if case in ('one-sided', 'conflict', 'management'):
                    host_ids = {ids['h%d' % i] for i in range(4)}
                    for link in current['links']:
                        if any(e['node'] in host_ids for e in (link['a'], link['b'])):
                            if case == 'management':
                                switch = next(e for e in (link['a'], link['b'])
                                              if e['node'] not in host_ids)
                                switch['port'] = 'FNM1'
                            else:
                                link['reciprocal'] = case != 'one-sided'
                                link['conflict'] = case == 'conflict'
                self.assertEqual(infer(current)['unresolved_switches'], 7)

    def test_fnm_management_is_preserved_but_not_counted_as_data_demand(self):
        snapshot = parse(ibdiagnet_management())
        original_links = list(snapshot['links'])
        topology = infer(snapshot)
        self.assertEqual(len(snapshot['ports']), 18)
        self.assertEqual(len(snapshot['links']), 9)
        self.assertEqual(len(topology['management_links']), 2)
        self.assertEqual(topology['link_counts']['host'], 2)
        for capacity in topology['capacity']:
            self.assertEqual(capacity['active_uplink_ports'], 1)
            self.assertEqual(capacity['active_downlink_ports'], 1)
            self.assertEqual(capacity['management_ports'], 1)
            self.assertEqual(capacity['reported_capacity_ratio'], 1)
            self.assertEqual(capacity['risk_level'], 'none')
        self.assertEqual(topology['findings'], [])
        self.assertEqual(snapshot['links'], original_links)

    def test_fnm_exclusion_does_not_hide_real_data_rate_oversubscription(self):
        raw = '\n'.join(line.replace('1X 212.5', '2X 212.5')
                        if '"ufm-data mlx5_0"' in line or line.startswith(' 0x0000000000000011') else line
                        for line in ibdiagnet_management().splitlines())
        topology = infer(parse(raw))
        for capacity in topology['capacity']:
            self.assertEqual(capacity['reported_capacity_ratio'], 2)
            self.assertEqual(capacity['management_ports'], 1)
            self.assertEqual(capacity['risk_level'], 'high')
        self.assertEqual(sum(f['status'] == 'potential-oversubscription' for f in topology['findings']), 2)

    def test_numeric_fnm_reference_requires_exact_supported_switch_model(self):
        raw = ibdiagnet_management().replace('FNM1[', '145[')
        snapshot = parse(raw)
        topology = infer(snapshot)
        self.assertEqual(len(topology['management_links']), 2)
        self.assertTrue(all(e['basis'] == 'Q3400_RA-model-reference'
                            for e in topology['management_evidence'].values()))
        self.assertEqual(snapshot['issues'], [])
        self.assertTrue(any(p['port'] == 145 for p in snapshot['ports']))
        self.assertTrue(all(c['reported_capacity_ratio'] == 1 for c in topology['capacity']))
        unknown = infer(parse(raw.replace('Q3400_RA', 'Q9999')))
        self.assertNotIn('management_links', unknown)
        self.assertTrue(all(c['reported_capacity_ratio'] == 1.5 for c in unknown['capacity']))
        regular = infer(parse(ibdiagnet_management().replace('FNM1[', '32[').replace('Q3400_RA', 'MQM9700')))
        self.assertNotIn('management_links', regular, 'ordinary data port 32 is not a dedicated FNM port even with a management-looking peer name')
        self.assertTrue(all(c['active_downlink_ports'] == 2 for c in regular['capacity']))

    def test_partial_hostless_leaf_uses_access_neighbors_not_hop_count(self):
        text, ids = two_tier(removed=[('l0', 20, 'h0', 1), ('l0', 1, 's0', 1)])
        snapshot = parse(text)
        original_ports = [dict(p) for p in snapshot['ports']]
        topology = infer(snapshot)
        records = {n['node']: n for n in topology['switches']}
        leaf = records[ids['l0']]
        self.assertEqual(leaf['layer'], 0)
        self.assertEqual(leaf['role_source'], 'inferred')
        self.assertEqual(leaf['layer_alternatives'], [0, 2])
        self.assertEqual(leaf['layer_support']['votes'], 3)
        self.assertEqual(leaf['host_adapters'], 0)
        self.assertIsNone(leaf['distance_parent'])
        self.assertEqual(topology['components'][0]['layers'], [{'layer': 0, 'count': 4}, {'layer': 1, 'count': 4}])
        self.assertTrue(any(f['status'] == 'unobserved-peer-pattern' for f in topology['findings']))
        self.assertFalse(any(f['status'] in ('no-active-uplink', 'potential-oversubscription') for f in topology['findings']))
        self.assertEqual(snapshot['ports'], original_ports)
        manual = infer(snapshot, {ids['l0']: 'core'})
        explicit = next(n for n in manual['switches'] if n['node'] == ids['l0'])
        self.assertEqual(explicit['layer'], 2)
        self.assertEqual(explicit['role_source'], 'specified')

    def test_equal_access_neighbor_sets_remain_unresolved_instead_of_core(self):
        text, ids = two_tier(removed=[('l0', 20, 'h0', 1)])
        topology = infer(parse(text))
        record = next(n for n in topology['switches'] if n['node'] == ids['l0'])
        self.assertIsNone(record['layer'])
        self.assertEqual(record['role'], 'unknown')
        self.assertEqual(record['layer_alternatives'], [0, 2])
        self.assertEqual(topology['unresolved_switches'], 1)

    def test_sparse_cx7_side_is_inferred_as_access_without_host_name(self):
        text, ids = sparse_two_sided()
        snapshot = parse(text)
        original_ports = [dict(p) for p in snapshot['ports']]
        topology = infer(snapshot)
        records = {n['node']: n for n in topology['switches']}
        for side in ('a', 'b'):
            for i in range(4):
                self.assertEqual(records[ids[side + 'l%d' % i]]['layer'], 0)
                self.assertEqual(records[ids[side + 's%d' % i]]['layer'], 1)
        self.assertTrue(all(records[ids['c%d' % i]]['layer'] == 2 for i in range(4)))
        for i in range(4):
            leaf = records[ids['bl%d' % i]]
            self.assertEqual(leaf['layer_alternatives'], [0, 4])
            self.assertEqual(leaf['role_source'], 'inferred')
            self.assertEqual(leaf['layer_support']['votes'], 1)
            self.assertEqual(leaf['layer_support']['total'], 4)
        self.assertFalse(any(f['status'] in ('host-on-upper-tier', 'layer-link-outlier')
                             for f in topology['findings']))
        ca = next(n for n in snapshot['nodes'] if n['id'] == ids['bh0'])
        self.assertIsNone(ca['host'])
        self.assertIsNone(ca['adapter'])
        self.assertEqual(snapshot['ports'], original_ports)
        capacity = {c['node']: c for c in topology['capacity']}
        self.assertEqual(capacity[ids['bl0']]['active_downlink_ports'], 1)
        self.assertEqual(capacity[ids['bl0']]['active_uplink_ports'], 4)
        self.assertEqual(capacity[ids['bs0']]['active_downlink_ports'], 4)
        self.assertEqual(capacity[ids['bs0']]['active_uplink_ports'], 4)
        self.assertEqual(infer(snapshot)['switches'], topology['switches'])

    def test_distant_hostless_or_unreliable_ca_side_is_not_folded(self):
        for ca in ('absent', 'one-sided', 'conflicting', 'aggregation'):
            with self.subTest(ca=ca):
                text, ids = sparse_two_sided(cx7=ca != 'absent')
                snapshot = parse(text)
                if ca == 'aggregation':
                    next(n for n in snapshot['nodes'] if n['id'] == ids['bh0'])['internal'] = True
                elif ca != 'absent':
                    link = next(l for l in snapshot['links']
                                if ids['bh0'] in (l['a']['node'], l['b']['node']))
                    link['reciprocal'] = ca != 'one-sided'
                    link['conflict'] = ca == 'conflicting'
                topology = infer(snapshot)
                records = {n['node']: n for n in topology['switches']}
                self.assertTrue(all(records[ids['bl%d' % i]]['layer'] == 4 for i in range(4)))

    def test_distant_access_cohort_does_not_override_manual_upper_role(self):
        text, ids = sparse_two_sided()
        topology = infer(parse(text), {ids['bl1']: 'core'})
        records = {n['node']: n for n in topology['switches']}
        self.assertEqual(records[ids['bl1']]['layer'], 2)
        self.assertEqual(records[ids['bl1']]['role_source'], 'specified')
        self.assertEqual(records[ids['bl0']]['layer'], 4)

    def test_multiunit_two_tier_preserves_scope_layers_and_capacity(self):
        names, edges = {}, []
        for i in range(4):
            names['h%d' % i] = ('CA', 'host-%d rdma_0' % i)
        for unit in range(1, 5):
            for i in range(4):
                for tier in ('l', 's'):
                    names['%s%d-u%d' % (tier, i, unit)] = (
                        'Switch', 'MF0;box-%s%d:model/U%d' % (tier, i, unit))
                edges.append(('l%d-u%d' % (i, unit), 20, 'h%d' % i, unit))
                for j in range(4):
                    edges.append(('l%d-u%d' % (i, unit), j + 1,
                                  's%d-u%d' % (j, unit), i + 1))
        text, ids = network(names, edges)
        topology = infer(parse(text))
        self.assertEqual(len(topology['chassis']), 8)
        self.assertEqual(len(topology['components']), 4)
        self.assertEqual({c['unit'] for c in topology['components']}, {'U1', 'U2', 'U3', 'U4'})
        for component in topology['components']:
            self.assertEqual(component['layers'], [{'layer': 0, 'count': 4}, {'layer': 1, 'count': 4}])
            self.assertEqual(component['unresolved'], 0)
        for switch in topology['switches']:
            is_leaf = switch['node'] in {ids['l%d-u%d' % (i, u)] for i in range(4) for u in range(1, 5)}
            self.assertEqual(switch['layer'], 0 if is_leaf else 1)
            self.assertEqual(switch['layer_alternatives'], [])
        self.assertEqual(len(topology['capacity']), 16)
        for capacity in topology['capacity']:
            self.assertEqual(capacity['active_uplink_ports'], 4)
            self.assertEqual(capacity['active_downlink_ports'], 1)
            self.assertEqual(capacity['reported_capacity_ratio'], .25)
        self.assertEqual(topology['findings'], [])

    def test_topology_overrides_misleading_role_names(self):
        text, ids = two_tier(); snapshot = parse(text); topology = infer(snapshot)
        layers = {n['node']: n['layer'] for n in topology['switches']}
        self.assertTrue(all(layers[ids['l%d' % i]] == 0 for i in range(4)))
        self.assertTrue(all(layers[ids['s%d' % i]] == 1 for i in range(4)))
        hints = {n['node']: n['name_role_hint'] for n in topology['switches']}
        self.assertEqual(hints[ids['l0']], 'spine')
        self.assertEqual(hints[ids['s0']], 'leaf')
        self.assertEqual(topology['findings'], [])

    def test_hostless_leaf_keeps_access_and_upper_tier_alternatives(self):
        text, ids = two_tier(removed=[('l0', 20, 'h0', 1)])
        topology = infer(parse(text)); records = {n['node']: n for n in topology['switches']}
        self.assertEqual(records[ids['l0']]['layer_alternatives'], [0, 2])
        self.assertEqual(records[ids['l0']]['role_source'], 'inferred')

    def test_stray_host_does_not_turn_spine_into_leaf(self):
        text, ids = two_tier(extra=[('s0', 30, 'h0', 2)])
        topology = infer(parse(text)); records = {n['node']: n for n in topology['switches']}
        self.assertEqual(records[ids['s0']]['layer'], 1)
        self.assertTrue(any(f['status'] == 'host-on-upper-tier' for f in topology['findings']))

    def test_missing_spine_leaf_connection_is_hypothesis_with_unknown_ports(self):
        text, ids = two_tier(removed=[('l0', 1, 's0', 1)])
        topology = infer(parse(text))
        gaps = [f for f in topology['findings'] if f['status'] == 'unobserved-peer-pattern']
        self.assertEqual(len(gaps), 1)
        self.assertEqual(set(gaps[0]['nodes']), {ids['l0'], ids['s0']})
        self.assertIn('Unknown', gaps[0]['topology_evidence']['ports'])
        self.assertNotIn('expected', gaps[0])

    def test_same_layer_miswire_and_one_sided_evidence(self):
        text, ids = two_tier(extra=[('l0', 31, 'l1', 31)])
        snapshot = parse(text); topology = infer(snapshot)
        self.assertTrue(any(f['status'] == 'layer-link-outlier' for f in topology['findings']))
        link = next(l for l in snapshot['links'] if set(e['node'] for e in (l['a'], l['b'])) == {ids['l0'], ids['l1']})
        link['reciprocal'] = False
        topology = infer(snapshot)
        self.assertEqual(topology['excluded_links'], 1)
        self.assertFalse(any(f['status'] == 'layer-link-outlier' for f in topology['findings']))

    def test_parallel_link_deficit_when_peer_is_still_connected(self):
        extra = [('l%d' % i, 40 + j, 's%d' % j, 40 + i)
                 for i in range(4) for j in range(4) if (i, j) != (0, 0)]
        text, ids = two_tier(extra=extra)
        topology = infer(parse(text))
        deficits = [f for f in topology['findings'] if f['status'] == 'parallel-link-deficit']
        self.assertEqual(len(deficits), 1)
        self.assertEqual(set(deficits[0]['nodes']), {ids['l0'], ids['s0']})
        self.assertEqual(deficits[0]['topology_evidence']['support'][0]['reference'], 2)

    def test_no_host_anchor_keeps_hierarchy_unknown(self):
        text, _ = network({'a': ('Switch', 'SPINE'), 'b': ('Switch', 'LEAF')}, [('a', 1, 'b', 1)])
        snapshot = parse(text); topology = infer(snapshot)
        self.assertEqual(topology['unresolved_switches'], 2)
        self.assertTrue(all(n['layer'] is None for n in topology['switches']))

    def test_manual_roles_win_and_remain_in_the_model(self):
        text, ids = two_tier(); snapshot = parse(text)
        topology = infer(snapshot, {ids['l0']: 'core', ids['s0']: 'leaf'})
        records = {n['node']: n for n in topology['switches']}
        self.assertEqual(records[ids['l0']]['layer'], 2)
        self.assertEqual(records[ids['s0']]['layer'], 0)
        self.assertEqual(records[ids['l0']]['role_source'], 'specified')
        self.assertEqual(infer(snapshot)['switches'], topology['switches'])
        with self.assertRaises(ValueError):
            infer(snapshot, {ids['h0']: 'spine'})
        with self.assertRaises(ValueError):
            infer(snapshot, {ids['l0']: 'router'})

    def test_explicit_roles_override_misleading_chassis_name_hint(self):
        text, ids = network({'a': ('Switch', 'MF0;wrong:model/U1'),
                             'b': ('Switch', 'MF0;wrong:model/U2'),
                             'h': ('CA', 'host HCA-1')}, [('a', 1, 'b', 1), ('a', 2, 'h', 1)])
        topology = infer(parse(text), {ids['a']: 'leaf', ids['b']: 'spine'})
        self.assertEqual(topology['link_counts']['external_switch'], 1)
        self.assertEqual(topology['capacity'][0]['active_uplink_ports'], 1)

    def test_leaf_port_count_ratio_and_zero_uplinks(self):
        names = {'leaf': ('Switch', 'device-a'), 'spine': ('Switch', 'device-b')}
        names.update({'h%d' % i: ('CA', 'h%d HCA-1' % i) for i in range(20)})
        edges = [('leaf', p + 1, 'spine', p + 1) for p in range(16)]
        edges += [('leaf', 40 + p, 'h%d' % p, 1) for p in range(20)]
        text, ids = network(names, edges)
        snapshot = parse(text); topology = infer(snapshot, {ids['leaf']: 'leaf', ids['spine']: 'spine'})
        capacity = topology['capacity'][0]
        self.assertEqual(capacity['active_uplink_ports'], 16)
        self.assertEqual(capacity['active_downlink_ports'], 20)
        self.assertEqual(capacity['active_port_ratio'], 1.25)
        self.assertEqual(capacity['status'], 'potential-oversubscription')
        self.assertEqual(capacity['risk_level'], 'high')
        self.assertEqual(capacity['reported_capacity_ratio'], 1.25)
        self.assertTrue(any(f['status'] == 'potential-oversubscription' and f['severity'] == 'error' for f in topology['findings']))
        for link in snapshot['links']:
            if ids['spine'] in (link['a']['node'], link['b']['node']):
                link['active'] = False
        capacity = infer(snapshot)['capacity'][0]
        self.assertIsNone(capacity['active_port_ratio'])
        self.assertEqual(capacity['status'], 'no-active-uplink')

    def test_capacity_compares_rates_not_just_port_counts(self):
        names = {'leaf': ('Switch', 'leaf'), 'spine': ('Switch', 'spine')}
        names.update({'h%d' % i: ('CA', 'host-%d HCA-1' % i) for i in range(32)})
        edges = [('leaf', p + 1, 'spine', p + 1) for p in range(16)]
        edges += [('leaf', 100 + p, 'h%d' % p, 1) for p in range(32)]
        text, ids = network(names, edges); snapshot = parse(text)
        for link in snapshot['links']:
            if ids['spine'] not in (link['a']['node'], link['b']['node']):
                for record in link['observations']:
                    record['reported_rate_gbps'] = 106.25
        topology = infer(snapshot, {ids['leaf']: 'leaf', ids['spine']: 'spine'})
        c = topology['capacity'][0]
        self.assertEqual(c['active_port_ratio'], 2)
        self.assertEqual(c['reported_capacity_ratio'], 1)
        self.assertEqual(c['risk_level'], 'none')
        self.assertFalse(any(f['status'] in ('potential-oversubscription', 'downlink-port-excess') for f in topology['findings']))
        # Slower uplinks increase risk even without a port-count change.
        for link in snapshot['links']:
            if ids['spine'] in (link['a']['node'], link['b']['node']):
                for record in link['observations']:
                    record['reported_rate_gbps'] = 53.125
        c = infer(snapshot)['capacity'][0]
        self.assertEqual(c['reported_capacity_ratio'], 4)
        self.assertEqual(c['risk_level'], 'high')
        # Twice the lane width offsets twice the number of downlink ports.
        for link in snapshot['links']:
            if ids['spine'] in (link['a']['node'], link['b']['node']):
                for record in link['observations']:
                    record['width'] = 2
                    record['reported_rate_gbps'] = 106.25
        self.assertEqual(infer(snapshot)['capacity'][0]['reported_capacity_ratio'], 1)
        # Missing rates must keep a count-only warning tentative.
        for link in snapshot['links']:
            if ids['spine'] not in (link['a']['node'], link['b']['node']):
                for record in link['observations']:
                    record['reported_rate_gbps'] = None
        topology = infer(snapshot); c = topology['capacity'][0]
        self.assertIsNone(c['reported_capacity_ratio'])
        self.assertEqual(c['risk_level'], 'review')
        self.assertTrue(any(f['status'] == 'downlink-port-excess' and f['severity'] == 'warning' for f in topology['findings']))

    def test_spine_capacity_requires_an_observed_upper_tier(self):
        names = {'spine': ('Switch', 'spine'), 'core': ('Switch', 'core')}
        names.update({'l%d' % i: ('Switch', 'leaf-%d' % i) for i in range(20)})
        edges = [('spine', p + 1, 'core', p + 1) for p in range(16)]
        edges += [('spine', 100 + p, 'l%d' % p, 1) for p in range(20)]
        text, ids = network(names, edges)
        roles = {node: 'core' if name == 'core' else 'spine' if name == 'spine' else 'leaf' for name, node in ids.items()}
        topology = infer(parse(text), roles)
        c = next(c for c in topology['capacity'] if c['node'] == ids['spine'])
        self.assertEqual(c['role'], 'spine'); self.assertEqual(c['reported_capacity_ratio'], 1.25)
        self.assertEqual(c['risk_level'], 'high')
        names.pop('core'); edges = [e for e in edges if e[2] != 'core']
        text, ids = network(names, edges)
        topology = infer(parse(text), {node: 'spine' if name == 'spine' else 'leaf' for name, node in ids.items()})
        self.assertFalse(any(c['node'] == ids['spine'] for c in topology['capacity']))

    def test_repeated_module_links_do_not_collapse_planes_or_hide_port_outlier(self):
        names = {}
        for unit in range(1, 5):
            names['a%d' % unit] = ('Switch', 'MF0;box-a:model/U%d' % unit)
            for peer in ('b', 'c'):
                names[peer + str(unit)] = ('Switch', 'MF0;box-%s:model/U%d' % (peer, unit))
        edges = [('a%d' % u, 1, ('b' if u < 4 else 'c') + str(u), 10) for u in range(1, 5)]
        edges += [('a1', 100, 'a2', 100), ('a2', 101, 'a3', 100), ('a3', 101, 'a4', 100)]
        text, ids = network(names, edges); topology = infer(parse(text))
        self.assertEqual(topology['link_counts']['intra_chassis'], 3)
        self.assertEqual(topology['link_counts']['external_switch'], 4)
        outliers = [f for f in topology['findings'] if f['status'] == 'module-port-pattern-outlier']
        self.assertEqual(len(outliers), 1)
        self.assertIn(ids['a4'], outliers[0]['nodes'])
        self.assertEqual(outliers[0]['topology_evidence']['support'][0]['votes'], 3)

    def test_cli_roles_file(self):
        text, ids = two_tier()
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            root = Path(folder); raw = root / 'scan.txt'; roles = root / 'roles.json'; out = root / 'scan.html'
            raw.write_text(text); roles.write_text(json.dumps({'roles': {ids['s0']: 'core'}}))
            self.assertEqual(main(['--input', str(raw), '--roles', str(roles), '--html', str(out)]), 1)
            snapshot = json.loads(out.read_text().split('<script id="data" type="application/json">')[1].split('</script>')[0])
            self.assertEqual(snapshot['role_overrides'][ids['s0']], 'core')

    def test_host_outlier_can_change_switch_set(self):
        names = {'l%d' % i: ('Switch', 'switch-%d' % i) for i in range(5)}
        edges = []
        for host in range(4):
            for slot in range(4):
                name = 'h%d-%d' % (host, slot)
                names[name] = ('CA', 'host-%d rdma_%d' % (host, slot))
                target = 4 if host == 3 and slot == 3 else slot
                edges.append((name, 1, 'l%d' % target, 100 + host * 4 + slot))
        text, _ = network(names, edges)
        topology = infer(parse(text))
        candidates = [f for f in topology['findings'] if f['status'] == 'host-neighborhood-outlier']
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]['host'], 'host-3')
        self.assertEqual(candidates[0]['votes'], 3)
