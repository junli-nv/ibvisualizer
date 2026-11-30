from pathlib import Path
from contextlib import redirect_stdout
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
            self.assertEqual(main(['--input', str(path)]), 1)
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
            draft=root/"draft.json"
            self.assertEqual(main(["--input",str(raw),"--write-expected",str(draft)]),0)
            self.assertEqual(main(["--input",str(raw),"--expected",str(draft)]),2)

    def test_help_examples_parse(self):
        p=parser()
        for line in p.epilog.splitlines()[1:]:
            args=shlex.split(line,comments=True)
            if args:
                p.parse_args(args[1:])
