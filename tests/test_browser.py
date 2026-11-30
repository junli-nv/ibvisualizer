"""Optional real Chromium acceptance, no runtime browser dependency."""
import os
import json
from pathlib import Path
import tempfile
import unittest
from fixture import fabric
from ibvisualizer.parser import parse, normalize_hosts
from ibvisualizer.render import render
from ibvisualizer.checks import consistency, operational
from ibvisualizer.topology import infer

@unittest.skipUnless(os.getenv("IBVIS_BROWSER_TEST")=="1","opt-in browser acceptance")
class BrowserTests(unittest.TestCase):
    def test_report_interactions_and_offline_safety(self):
        from playwright.sync_api import sync_playwright
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
            path=Path(folder)/"report.html"
            d=parse(fabric(swapped=True));d["checks"]=consistency(d)+operational(d);d["collected_at"]="synthetic"
            path.write_text(render(d))
            browser=pw.chromium.launch(args=["--no-sandbox"])
            page=browser.new_page(viewport={"width":1440,"height":1000})
            page.set_default_timeout(5000)
            errors,network=[],[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.on("request",lambda r:network.append(r.url) if r.url.startswith(("http:","https:")) else None)
            page.goto(path.as_uri())
            self.assertEqual(page.locator(".architecture-device").count(), 2)
            self.assertEqual(page.locator('#graph').count(), 0)
            self.assertIn("host mappings to review",page.locator("#issues-summary").inner_text())
            page.locator('.architecture-host-toggle').click()
            page.locator('.architecture-host-device').filter(has_text='demo-03').click()
            page.locator("#advanced-view > summary").click()
            self.assertIn('Collection info and advanced settings', page.locator('#advanced-view > summary').inner_text())
            page.locator("#search").fill("HCA-1")
            page.wait_for_function("document.querySelectorAll('#detail tbody tr').length === 1")
            self.assertTrue(page.locator('#evidence-panel').is_visible())
            self.assertIn('Both ends observed', page.locator('#detail').inner_text())
            page.locator('#architecture-overview').click()
            page.locator('#group-review > summary').click()
            page.locator('#group-device-input').fill('demo-01\ndemo-03')
            page.locator('#group-select-names').click()
            self.assertEqual(page.locator('#group-list-view').input_value(), 'selected')
            self.assertEqual(page.locator('#group-device-list input').count(), 2)
            self.assertEqual(page.locator('#group-device-list input:checked').count(), 2)
            self.assertIn('2 selected devices', page.locator('#group-review-status').inner_text())
            page.locator('#clear-group-review').click()
            self.assertFalse(errors,errors)
            self.assertFalse(network,network)
            browser.close()

    def test_field_snapshot_with_current_report_assets(self):
        report = Path(__file__).resolve().parents[1] / "reports/l20-topology.html"
        if not report.exists():
            self.skipTest("local field report absent")
        # Old report HTML embeds old code: reuse its data, never test obsolete selectors.
        payload = report.read_text().split('<script id="data" type="application/json">')[1].split('</script>')[0]
        snapshot = json.loads(payload)
        records = snapshot['ports'] + snapshot.get('extra_observations', [])
        for link in snapshot['links']:
            link['observations'] = [records[r] if isinstance(r, int) else r for r in link['observations']]
        normalize_hosts(snapshot)
        snapshot['checks'] = consistency(snapshot) + operational(snapshot)
        snapshot['checks'] += infer(snapshot)['findings']
        host = next((n for n in snapshot['nodes'] if n.get('host')), None)
        if not host:
            self.skipTest("field snapshot has no recognized host")
        host_ids = {n['id'] for n in snapshot['nodes'] if n.get('host') == host['host']}
        layers = {n['node']: n['layer'] for n in snapshot['topology']['switches']}
        endpoints = {(a['node'], a['port']) for link in snapshot['links']
                     for a, b in [(link['a'], link['b']), (link['b'], link['a'])]
                     if a['node'] in host_ids and layers.get(b['node']) == 0}
        expected = min(100, sum((p['node'], p['port']) in endpoints for p in snapshot['ports']))
        if not expected:
            self.skipTest("selected field host has no observed Leaf connection")
        from playwright.sync_api import sync_playwright
        with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
            current = Path(folder) / 'current-field.html'
            current.write_text(render(snapshot))
            browser = pw.chromium.launch(args=["--no-sandbox"])
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            page.set_default_timeout(5000)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(current.as_uri())
            page.locator('#group-review > summary').click()
            page.locator('#group-device-input').fill(host['id'])
            page.locator('#group-select-names').click()
            page.locator('.architecture-host-toggle').click()
            page.locator('.architecture-host-device').click()
            page.locator('#show-selected-ports').click()
            self.assertEqual(page.locator('#detail tbody tr').count(), expected)
            self.assertIn(host['id'], page.locator('#detail').inner_text())
            self.assertFalse(errors, errors)
            browser.close()
