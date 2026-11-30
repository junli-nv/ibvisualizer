"""Optional real Chromium acceptance, no runtime browser dependency."""
import os
from pathlib import Path
import tempfile
import unittest
from fixture import fabric
from ibvisualizer.parser import parse
from ibvisualizer.render import render
from ibvisualizer.checks import consistency, compare, intent

@unittest.skipUnless(os.getenv("IBVIS_BROWSER_TEST")=="1","opt-in browser acceptance")
class BrowserTests(unittest.TestCase):
    def test_report_interactions_and_offline_safety(self):
        from playwright.sync_api import sync_playwright
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
            path=Path(folder)/"report.html"
            d=parse(fabric(swapped=True));d["checks"]=consistency(d)+compare(d,intent(parse(fabric())));d["collected_at"]="synthetic"
            path.write_text(render(d))
            browser=pw.chromium.launch(args=["--no-sandbox"])
            page=browser.new_page(viewport={"width":1440,"height":1000})
            page.set_default_timeout(5000)
            errors,network=[],[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.on("request",lambda r:network.append(r.url) if r.url.startswith(("http:","https:")) else None)
            page.goto(path.as_uri())
            self.assertEqual(page.locator(".device").count(),5)
            self.assertIn("majority 2/3",page.locator("#findings").inner_text())
            self.assertIn("Observed endpoint",page.locator("#findings").inner_text())
            page.locator(".device").filter(has_text="demo-03").click()
            self.assertEqual(page.locator("#detail tbody tr").count(),2)
            self.assertIn("Both ends observed",page.locator("#detail").inner_text())
            page.locator("#search").fill("HCA-1")
            self.assertEqual(page.locator("#detail tbody tr").count(),1)
            page.locator("#reset").click()
            page.locator(".edge").first.click(force=True)
            self.assertGreater(page.locator("#detail tbody tr").count(),0)
            page.locator("#reset").click()
            page.locator("#internal").check()
            self.assertFalse(errors,errors)
            self.assertFalse(network,network)
            browser.close()

    def test_real_report_and_server_ports(self):
        report=Path(__file__).resolve().parents[1]/"reports/l20-topology.html"
        if not report.exists():
            self.skipTest("local field report absent")
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(args=["--no-sandbox"])
            page=browser.new_page(viewport={"width":1440,"height":1000})
            page.set_default_timeout(5000)
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto(report.as_uri())
            page.locator(".device").filter(has_text="L20-GPU-09").click()
            self.assertEqual(page.locator("#detail tbody tr").count(),4)
            self.assertIn("CL-04",page.locator("#detail").inner_text())
            page.screenshot(path=str(report.with_suffix(".png")),full_page=True)
            self.assertFalse(errors,errors)
            browser.close()
