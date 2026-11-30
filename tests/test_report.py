from pathlib import Path
import shlex
import tempfile
import unittest
from fixture import fabric
from ibvisualizer.parser import parse
from ibvisualizer.render import render
from ibvisualizer.cli import main, parser

class ReportTests(unittest.TestCase):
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
