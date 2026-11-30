from pathlib import Path
from contextlib import redirect_stderr, redirect_stdout
from collections import Counter
import io
import json
import shlex
import tempfile
import unittest
from fixture import fabric
from ibvisualizer.parser import parse
from ibvisualizer.render import render
from ibvisualizer.cli import main, parser

class ReportTests(unittest.TestCase):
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

    def test_cli_offline_export_and_refuse_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);raw=root/"input.txt";out=root/"report.html"
            raw.write_text(fabric())
            self.assertEqual(main(["--input",str(raw),"--html",str(out)]),0)
            self.assertIn("IBVisualizer",out.read_text())
            self.assertEqual(main(["--input",str(raw),"--html",str(raw)]),2)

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
