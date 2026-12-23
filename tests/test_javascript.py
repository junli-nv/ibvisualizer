"""Exercise generated report interactions without launching a browser."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from fixture import fabric, ibdiagnet, ibdiagnet_management
from ibvisualizer.checks import consistency, operational
from ibvisualizer.parser import parse
from ibvisualizer.render import render
from ibvisualizer.topology import infer, name_role_candidates
from test_topology import network, two_tier


@unittest.skipUnless(shutil.which('node'), 'optional Node DOM harness')
class JavascriptTests(unittest.TestCase):
    def test_accepted_name_roles_remain_visible_as_unverified_hypotheses(self):
        text, _ = two_tier(removed=[('l0', 20, 'h0', 1)])
        text = text.replace('wrong-SPINE-0', 'MF0;box-LF-00:model/U1')
        snapshot = parse(text)
        snapshot['checks'] = consistency(snapshot) + operational(snapshot)
        infer(snapshot)
        snapshot['checks'] += infer(snapshot, name_roles=name_role_candidates(snapshot))['findings']
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'name-roles.html'; path.write_text(render(snapshot))
            result = subprocess.run(['node', str(Path(__file__).with_name('report_harness.js')),
                                     str(path), 'name-inferred'], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_state_problem_draws_healthy_parallel_link_and_separate_ready_count(self):
        for logical, physical in (('Initialize', 'LinkUp'), ('Armed', 'LinkUp'),
                                  ('Active', 'LinkErrorRecovery'), ('Active', 'Phy Test'),
                                  ('Active', '?(8)'), ('NoChange', 'LinkUp')):
            with self.subTest(logical=logical, physical=physical):
                raw = ibdiagnet()
                local = next(r for r in raw.splitlines() if r.startswith(' 1 sw37p1'))
                remote = next(r for r in raw.splitlines() if r.startswith(' 3 sw1p1'))
                second_local = local.replace('sw37p1', 'sw38p1').replace('sw1p1', 'sw2p1')
                second_remote = remote.replace('sw37p1', 'sw38p1').replace('sw1p1', 'sw2p1')
                raw = raw.replace(local, local.replace('Active/', logical+'/').replace('LinkUp', physical)+'\n'+second_local)
                raw = raw.replace(remote, remote+'\n'+second_remote)
                snapshot = parse(raw)
                snapshot['checks'] = consistency(snapshot) + operational(snapshot) + infer(snapshot)['findings']
                with tempfile.TemporaryDirectory() as folder:
                    path = Path(folder)/'states.html'; path.write_text(render(snapshot))
                    result = subprocess.run(['node', str(Path(__file__).with_name('report_harness.js')),
                                             str(path), 'state-review'], capture_output=True, text=True, timeout=30)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_fnm_management_has_separate_counts_and_keeps_source_evidence(self):
        snapshot = parse(ibdiagnet_management())
        snapshot['checks'] = consistency(snapshot) + operational(snapshot) + infer(snapshot)['findings']
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'fnm.html'; path.write_text(render(snapshot))
            result = subprocess.run(['node', str(Path(__file__).with_name('report_harness.js')),
                                     str(path), 'fnm-management'], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_partial_access_and_ambiguous_roles_do_not_create_core_rows(self):
        for mode, removed in (
                ('partial-access', [('l0', 20, 'h0', 1), ('l0', 1, 's0', 1)]),
                ('ambiguous-access', [('l0', 20, 'h0', 1)])):
            text, ids = two_tier(removed=removed)
            snapshot = parse(text)
            snapshot['checks'] = consistency(snapshot) + operational(snapshot) + infer(snapshot)['findings']
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / 'roles.html'; path.write_text(render(snapshot))
                result = subprocess.run(['node', str(Path(__file__).with_name('report_harness.js')),
                                         str(path), mode], capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_ibdiagnet_labels_and_repeated_ca_records_remain_unit_scoped(self):
        snapshot = parse(ibdiagnet())
        snapshot['checks'] = consistency(snapshot) + operational(snapshot) + infer(snapshot)['findings']
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'labels.html'; path.write_text(render(snapshot))
            result = subprocess.run(['node', str(Path(__file__).with_name('report_harness.js')),
                                     str(path), 'ibdiagnet'], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_switch_model_labels_and_guide_preserve_unknowns_and_ib_ids(self):
        text, ids = two_tier()
        descriptions = {
            'wrong-SPINE-0': 'MF0;guide-leaf-0:Q3400_RA/U4',
            'wrong-SPINE-1': 'MF0;guide-leaf-1:MQM9700/U1',
            'wrong-SPINE-2': 'MF0;guide-leaf-2:Q9999/U1',
            'wrong-LEAF-0': 'MF0;guide-spine-0:Q3400-RA/U1',
            'wrong-LEAF-1': 'MF0;guide-spine-1:QM9700/U1',
            'wrong-LEAF-2': 'MF0;guide-spine-2:constructor/U1',
            'wrong-LEAF-3': 'MF0;guide-spine-3:Q3400_RA_FAKE/U1',
        }
        for old, new in descriptions.items():
            text = text.replace(old, new)
        # A high source ID remains an IB ID, without converting it to a cage number.
        text = text.replace('1 20[ ]', '1 108[ ]')
        snapshot = parse(text)
        snapshot['checks'] = consistency(snapshot) + operational(snapshot) + infer(snapshot)['findings']
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'models.html'; path.write_text(render(snapshot))
            result = subprocess.run(['node', str(Path(__file__).with_name('report_harness.js')),
                                     str(path), 'models'], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_peer_count_differences_do_not_draw_invented_cables(self):
        extra = [('l%d' % i, 100 + p * 4 + j, 's%d' % j, 100 + p * 4 + i)
                 for i in range(4) for j in range(4) for p in range(15)
                 if (i, j, p) != (0, 0, 0)]
        text, ids = two_tier(extra=extra)
        for mode in ('parallel', 'peer-gap'):
            snapshot = parse(text)
            if mode == 'peer-gap':
                snapshot['links'] = [l for l in snapshot['links']
                                     if {l['a']['node'], l['b']['node']} != {ids['l0'], ids['s0']}]
            snapshot['checks'] = consistency(snapshot) + operational(snapshot) + infer(snapshot)['findings']
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / 'parallel.html'; path.write_text(render(snapshot))
                result = subprocess.run(['node', str(Path(__file__).with_name('report_harness.js')),
                                         str(path), mode], capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_multiunit_connection_issues_show_both_switches_once(self):
        names, edges = {}, []
        for host in range(4):
            names['h%d' % host] = ('CA', 'host-%d rdma_0' % host)
        for unit in range(1, 5):
            for tier in ('leaf', 'spine'):
                for i in range(4):
                    names['%s%d-u%d' % (tier, i, unit)] = ('Switch', 'MF0;%s-%d:model/U%d' % (tier, i, unit))
            for leaf in range(4):
                edges.append(('leaf%d-u%d' % (leaf, unit), 20, 'h%d' % leaf, unit))
                for spine in range(4):
                    if leaf == spine == 0 and unit != 3:
                        continue
                    edges.append(('leaf%d-u%d' % (leaf, unit), spine + 1, 'spine%d-u%d' % (spine, unit), leaf + 1))
        text, ids = network(names, edges)
        snapshot = parse(text)
        for link in snapshot['links']:
            if {link['a']['node'], link['b']['node']} == {ids['leaf0-u3'], ids['spine0-u3']}:
                link['active'] = False
                for record in link['observations']:
                    record['state'] = 'Initialize'
        snapshot['checks'] = consistency(snapshot) + operational(snapshot) + infer(snapshot)['findings']
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'connections.html'; path.write_text(render(snapshot))
            result = subprocess.run(['node', str(Path(__file__).with_name('report_harness.js')), str(path), 'pair-issues'],
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_host_adapter_counts_do_not_sum_unit_port_records(self):
        names = {'h%d' % i: ('CA', 'HGX082 rdma_%d' % i) for i in range(8)}
        edges = []
        for unit in range(1, 5):
            spine = 's%d' % unit
            names[spine] = ('Switch', 'MF0;spine:model/U%d' % unit)
            for adapter in range(8):
                leaf = 'l%d-%d' % (adapter, unit)
                names[leaf] = ('Switch', 'MF0;leaf-%d:model/U%d' % (adapter, unit))
                edges.append((leaf, 1, spine, adapter + 1))
                if adapter != 7 or unit == 1:
                    edges.append(('h%d' % adapter, unit, leaf, 10))
        text, ids = network(names, edges)
        snapshot = parse(text)
        for link in snapshot['links']:
            if ids['h7'] in (link['a']['node'], link['b']['node']):
                link['active'] = False
                for record in link['observations']:
                    record['state'] = 'Initialize'
        roles = {ids[name]: 'spine' if name.startswith('s') else 'leaf' for name, (kind, _) in names.items() if kind == 'Switch'}
        snapshot['checks'] = consistency(snapshot) + operational(snapshot) + infer(snapshot, roles)['findings']
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'host.html'; path.write_text(render(snapshot))
            result = subprocess.run(['node', str(Path(__file__).with_name('report_harness.js')), str(path), 'host-count'], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_capacity_badges_distinguish_high_risk_balanced_and_unknown_rates(self):
        names = {'leaf': ('Switch', 'capacity-leaf'), 'spine': ('Switch', 'capacity-spine')}
        names.update({'h%d' % i: ('CA', 'host-%d HCA-1' % i) for i in range(32)})
        edges = [('leaf', p + 1, 'spine', p + 1) for p in range(16)]
        edges += [('leaf', 100 + p, 'h%d' % p, 1) for p in range(32)]
        text, ids = network(names, edges)
        for mode in ('capacity-high', 'capacity-balanced', 'capacity-unknown'):
            snapshot = parse(text)
            if mode != 'capacity-high':
                for link in snapshot['links']:
                    if ids['spine'] not in (link['a']['node'], link['b']['node']):
                        for record in link['observations']:
                            record['reported_rate_gbps'] = 106.25 if mode == 'capacity-balanced' else None
            snapshot['checks'] = consistency(snapshot) + operational(snapshot)
            snapshot['checks'] += infer(snapshot)['findings']
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / 'capacity.html'; path.write_text(render(snapshot))
                result = subprocess.run(['node', str(Path(__file__).with_name('report_harness.js')), str(path), mode],
                                        capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_connection_coloring_still_flags_conflicting_peers(self):
        snapshot = parse(fabric() + fabric(swapped=True))
        snapshot['checks'] = consistency(snapshot) + operational(snapshot)
        snapshot['checks'] += infer(snapshot)['findings']
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'plan.html'; path.write_text(render(snapshot))
            result = subprocess.run(['node', str(Path(__file__).with_name('report_harness.js')), str(path), 'connection-conflict'], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_same_layer_connection_is_not_hidden_by_focused_hierarchy(self):
        text, _ = two_tier(extra=[('l0', 31, 'l1', 31)])
        snapshot = parse(text); snapshot['checks'] = consistency(snapshot) + operational(snapshot)
        snapshot['checks'] += infer(snapshot)['findings']
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'lateral.html'; path.write_text(render(snapshot))
            result = subprocess.run(['node', str(Path(__file__).with_name('report_harness.js')), str(path), 'lateral'],
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_simple_diagram_hides_details_and_opens_only_problem_connections(self):
        text, ids = two_tier(removed=[('l0', 1, 's0', 1)])
        snapshot = parse(text)
        for link in snapshot['links']:
            if {link['a']['node'], link['b']['node']} == {ids['l0'], ids['s1']}:
                link['active'] = False
                for record in link['observations']:
                    record['state'] = 'Initialize'
        snapshot['checks'] = consistency(snapshot) + operational(snapshot)
        snapshot['checks'] += infer(snapshot)['findings']
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'simple.html'; path.write_text(render(snapshot))
            result = subprocess.run(['node', str(Path(__file__).with_name('report_harness.js')), str(path), 'simple'],
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_three_layer_connection_views_and_leaf_counts(self):
        names = {**{'l%d' % i: ('Switch', 'box-a-%d' % i) for i in range(4)},
                 **{'s%d' % i: ('Switch', 'box-b-%d' % i) for i in range(4)},
                 **{'c%d' % i: ('Switch', 'box-c-%d' % i) for i in range(2)},
                 **{'h%d' % i: ('CA', 'host-%d HCA-1' % i) for i in range(8)}}
        edges = [('l%d' % i, j + 1, 's%d' % j, i + 1) for i in range(4) for j in range(4)]
        edges += [('s%d' % i, j + 20, 'c%d' % j, i + 1) for i in range(4) for j in range(2)]
        edges += [('l%d' % (i // 2), 30 + i % 2, 'h%d' % i, 1) for i in range(8)]
        text, _ = network(names, edges)
        snapshot = parse(text)
        ids = {n['description']: n['id'] for n in snapshot['nodes']}
        for link in snapshot['links']:
            if {link['a']['node'], link['b']['node']} in ({ids['box-b-0'], ids['box-c-0']}, {ids['box-b-1'], ids['box-c-1']}):
                link['active'] = False
                for record in link['observations']:
                    record['state'] = 'Initialize'
        snapshot['checks'] = consistency(snapshot) + operational(snapshot)
        # These upper nodes are structurally indistinguishable from hostless
        # Leaves in this symmetric fixture; use explicit design roles.
        snapshot['checks'] += infer(snapshot, {ids['box-c-0']: 'core', ids['box-c-1']: 'core'})['findings']
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'layers.html'; path.write_text(render(snapshot))
            for mode in ('layers', 'navigation', 'group', 'switch-group'):
                if mode == 'group':
                    for link in snapshot['links']:
                        if any(endpoint['node'] in (ids['host-0 HCA-1'], ids['host-7 HCA-1']) for endpoint in (link['a'], link['b'])):
                            link['active'] = False
                            for record in link['observations']:
                                record['state'] = 'Initialize'
                    snapshot['checks'] = consistency(snapshot) + operational(snapshot) + infer(snapshot)['findings']
                    path.write_text(render(snapshot))
                with self.subTest(mode=mode):
                    result = subprocess.run(['node', str(Path(__file__).with_name('report_harness.js')), str(path), mode],
                                            capture_output=True, text=True, timeout=30)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_small_and_large_report_navigation(self):
        for mode in ('small', 'large'):
            text = fabric(count=240 if mode == 'large' else 3)
            if mode == 'large':
                text = text.replace('HCA-1', 'rdma_0').replace('HCA-2', 'rdma_1')
                text = text.replace('64[ ] ==( Down/', '999[ ] ==( Down/')
            snapshot = parse(text)
            snapshot['checks'] = consistency(snapshot) + operational(snapshot)
            snapshot['checks'] += infer(snapshot)['findings']
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / 'report.html'
                path.write_text(render(snapshot))
                result = subprocess.run(['node', str(Path(__file__).with_name('report_harness.js')), str(path), mode],
                                        capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
