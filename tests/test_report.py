from pathlib import Path
from contextlib import redirect_stderr, redirect_stdout
from collections import Counter
import io
import json
import os
import shlex
import tempfile
import unittest
from unittest.mock import patch
from fixture import fabric, ibdiagnet
from ibvisualizer.parser import parse
from ibvisualizer.render import render
from ibvisualizer.cli import main, parser

class ReportTests(unittest.TestCase):
    def test_unresolved_name_prompt_accept_decline_eof_and_noninteractive(self):
        from test_topology import two_tier
        text, ids = two_tier(removed=[('l0', 20, 'h0', 1)])
        text = text.replace('wrong-SPINE-0', 'MF0;box-LF-00:model/U1')
        for answer in ('y', 'YES', 'n', '', 'unexpected', EOFError, 'noninteractive'):
            with self.subTest(answer=answer), tempfile.TemporaryDirectory() as folder:
                raw, out = Path(folder) / 'scan.txt', Path(folder) / 'report.html'
                raw.write_text(text)
                stdin, stdout = io.StringIO(), io.StringIO()
                stdin.isatty = lambda: answer != 'noninteractive'
                stdout.isatty = lambda: True
                kwargs = {'side_effect': EOFError} if answer is EOFError else {'return_value': answer}
                with patch('sys.stdin', stdin), patch('sys.stdout', stdout), patch('builtins.input', **kwargs) as prompt:
                    self.assertIn(main(['--input', str(raw), '--html', str(out)]), (0, 1))
                payload = json.loads(out.read_text().split('<script id="data" type="application/json">')[1].split('</script>')[0])
                record = next(n for n in payload['topology']['switches'] if n['node'] == ids['l0'])
                if answer in ('y', 'YES'):
                    self.assertEqual(record['layer'], 0)
                    self.assertEqual(record['role_source'], 'name-inferred')
                    self.assertEqual(payload['role_overrides'], {})
                    self.assertIn('unverified name inference', stdout.getvalue())
                else:
                    self.assertIsNone(record['layer'])
                    self.assertNotIn('name_role_assumptions', payload)
                if answer == 'noninteractive':
                    prompt.assert_not_called()
                else:
                    prompt.assert_called_once()
                    self.assertIn('box-LF-00', stdout.getvalue())
                    self.assertIn('[y/N]', prompt.call_args.args[0])

    def test_no_name_prompt_when_roles_are_resolved_or_names_are_ambiguous(self):
        from test_topology import two_tier
        for hostless, name in ((False, 'box-LF-00'), (True, 'box-LF-SP-00'), (True, 'box')):
            text, _ = two_tier(removed=[('l0', 20, 'h0', 1)] if hostless else [])
            text = text.replace('wrong-SPINE-0', name)
            with tempfile.TemporaryDirectory() as folder:
                raw, out = Path(folder) / 'scan.txt', Path(folder) / 'report.html'
                raw.write_text(text)
                stdin, stdout = io.StringIO(), io.StringIO()
                stdin.isatty = stdout.isatty = lambda: True
                with patch('sys.stdin', stdin), patch('sys.stdout', stdout), patch('builtins.input') as prompt:
                    self.assertIn(main(['--input', str(raw), '--html', str(out)]), (0, 1))
                prompt.assert_not_called()

    def test_ibdiagnet_cli_preserves_header_time_and_named_observations(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            raw, out = Path(folder) / 'scan.iblinkinfo', Path(folder) / 'scan.html'
            raw.write_text(ibdiagnet())
            self.assertEqual(main(['--input', str(raw), '--html', str(out)]), 0)
            d = json.loads(out.read_text().split('<script id="data" type="application/json">')[1].split('</script>')[0])
            self.assertEqual(d['collected_at'], '2026-12-01T07:41:12+00:00')
            self.assertNotEqual(d['collected_at'], d['imported_at'])
            self.assertEqual(len(d['ports']), 16)
            self.assertTrue(d['source_comments'])
            records = d['ports'] + d['extra_observations']
            for link in d['links']:
                observed = [records[index] for index in link['observations']]
                self.assertEqual(len(observed), 2)
                self.assertEqual({(p['node'], p['port'], p.get('port_context')) for p in observed},
                                 {(p['node'], p['port'], p.get('port_context')) for p in (link['a'], link['b'])})

    def test_compact_html_preserves_all_observation_evidence(self):
        # A changed duplicate port must retain its earlier observation too.
        snapshot = parse(fabric() + fabric().replace('106.25', '53.125'))
        original = json.dumps(snapshot, sort_keys=True)
        html = render(snapshot)
        payload = json.loads(html.split('<script id="data" type="application/json">')[1].split('</script>')[0])
        records = payload['ports'] + payload['extra_observations']
        for expected, encoded in zip(snapshot['links'], payload['links']):
            self.assertEqual(expected['observations'], [records[i] for i in encoded['observations']])
        self.assertEqual(json.dumps(snapshot, sort_keys=True), original)

    def test_non_active_links_have_nonzero_cli_status(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()) as output:
            path = Path(folder) / 'scan.txt'
            path.write_text(fabric().replace('Active/', 'Initialize/'))
            self.assertEqual(main(['--input', str(path), '--html', str(Path(folder) / 'report.html')]), 1)
            self.assertIn('Initialize=12', output.getvalue())
            self.assertIn('[observation / warning]', output.getvalue())

    def test_untrusted_html_is_data_not_markup(self):
        snapshot=parse(fabric())
        payload='</script><img src=x onerror=alert(1)>'
        snapshot["nodes"][0]["description"]=payload
        html=render(snapshot)
        self.assertNotIn(payload,html)
        self.assertIn("\\u003c/script",html)
        self.assertNotIn("/*SCRIPT*/",html)

    def test_cli_offline_export_replaces_existing_report(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            root=Path(folder);raw=root/"input.txt";out=root/"report.html"
            raw.write_text(fabric())
            out.write_text('old report')
            self.assertEqual(main(["--input",str(raw),"--html",str(out)]),0)
            self.assertIn("IBVisualizer",out.read_text())
            previous = out.read_text()
            raw.write_text(fabric(swapped=True))
            self.assertEqual(main(["--input",str(raw),"--html",str(out)]),1)
            self.assertNotEqual(out.read_text(), previous)
            data = json.loads(out.read_text().split('<script id="data" type="application/json">')[1].split('</script>')[0])
            self.assertTrue(any(f['status'] == 'suspected' for f in data['checks']))

    def test_cli_does_not_overwrite_inputs_roles_or_their_aliases(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            root = Path(folder); raw = root / 'input.txt'; roles = root / 'roles.json'
            raw.write_text(fabric()); roles.write_text('{"roles":{}}')
            for source in (raw, roles):
                aliases = [source, root / (source.name + '.symlink'), root / (source.name + '.hardlink')]
                aliases[1].symlink_to(source); os.link(source, aliases[2])
                original = source.read_bytes()
                for output in aliases:
                    with self.subTest(source=source.name, output=output.name):
                        self.assertEqual(main(['--input', str(raw), '--roles', str(roles), '--html', str(output)]), 2)
                        self.assertEqual(source.read_bytes(), original)

    def test_invalid_scan_preserves_existing_report(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            raw, out = Path(folder) / 'bad.txt', Path(folder) / 'report.html'
            raw.write_text('not an iblinkinfo scan'); out.write_text('keep existing report')
            self.assertEqual(main(['--input', str(raw), '--html', str(out)]), 2)
            self.assertEqual(out.read_text(), 'keep existing report')

    def test_help_examples_parse(self):
        p=parser()
        for line in p.epilog.splitlines()[1:]:
            if line.strip().startswith('ibvisualizer-cli '):
                p.parse_args(shlex.split(line, comments=True)[1:])

    def test_removed_advanced_options_are_not_accepted(self):
        for flag in ('--expected', '--baseline', '--write-expected', '--input-member', '--ca', '--port', '--timeout', '--json', '--debug'):
            with self.subTest(flag=flag), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                parser().parse_args(['--input', 'scan.txt', '--html', 'report.html', flag, 'unused'])
            self.assertEqual(error.exception.code, 2)

    def test_input_and_report_are_required_without_any_collection_fallback(self):
        for args in ([], ['--html', 'report.html'], ['--input', 'scan.txt']):
            with self.subTest(args=args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                parser().parse_args(args)
            self.assertEqual(error.exception.code, 2)

    def test_shipped_role_examples_run_with_their_matching_scans(self):
        root = Path(__file__).resolve().parents[1]
        examples = [('demo.txt', 'demo-roles.json', 1, {'leaf': 2}),
                    ('layered-demo.txt', 'switch-roles.json', 0, {'core': 2, 'spine': 3, 'leaf': 5})]
        for scan, roles, status, counts in examples:
            with self.subTest(scan=scan), tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
                out = Path(folder) / 'with-roles.html'
                self.assertEqual(main(['--input', str(root / 'examples' / scan), '--html', str(out),
                                       '--roles', str(root / 'examples' / roles)]), status)
                payload = json.loads(out.read_text().split('<script id="data" type="application/json">')[1].split('</script>')[0])
                expected = json.loads((root / 'examples' / roles).read_text())['roles']
                self.assertEqual(payload['role_overrides'], expected)
                switches = payload['topology']['switches']
                self.assertEqual(len(switches), len(expected))
                self.assertTrue(all(n['role_source'] == 'specified' for n in switches))
                self.assertEqual(Counter(expected.values()), counts)
                role_by_layer = {0: 'leaf', 1: 'spine', 2: 'core'}
                self.assertEqual(Counter(role_by_layer[n['layer']] for n in switches), counts)
