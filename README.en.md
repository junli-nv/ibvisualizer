# IBVisualizer

[中文](README.md) · [Roadmap](PLAN.en.md)

Interactive IB connectivity and wiring reports from iblinkinfo.
The longer-term goal is ibdiagnet output visualization; the current importer is iblinkinfo.
Python 3.9+ standard library only at runtime. CLI and web UI are English.
HTML is a self-contained offline file with no external assets or server.

## Inspect connectivity

Import saved node-by-node output without accessing the fabric:

```bash
./ibvisualizer-cli --input links.txt --html topology.html --json snapshot.json
```

Open topology.html in a browser. Click hosts for all HCA connections, switches for all reported
ports including Down, or bundles for exact parallel links. Search names, GUIDs and port records.
Internal aggregation nodes can be shown separately. Host grouping recognizes explicit
`host HCA-N` and `host mlxN_N` descriptions; GUIDs and original descriptions remain visible.
Layout follows switch adjacency, not name-based roles or forwarding routes.

Collect once on a fabric-connected host with iblinkinfo already available:

```bash
./ibvisualizer-cli --html topology.html --json snapshot.json
```

Use --ca mlx5_0 --port 1 to select the entry point. Default timeout: 30 seconds.
No installation, service restart or device configuration is performed by the collector.

## Check wiring

An explicit plan lists GUID/port endpoint pairs:

```json
{"links":[{"a":{"node":"0x0000000000000001","port":1},
           "b":{"node":"0x0000000000000011","port":1}}]}
```

```bash
./ibvisualizer-cli --input today.txt --expected wiring.json --baseline yesterday.json --html checked.html
```

Findings have separate evidence categories:
- expected: deviation from explicit intent, inactive link, or unobserved endpoint.
- baseline: change since an earlier snapshot; not necessarily incorrect wiring.
- inferred: adapter-to-switch mapping differs from a peer majority; suspected only.

Voting compares identical adapter/port and observed switch sets using reciprocal Active links.
A reference requires at least two votes and a strict majority. HCA and mlx naming are not
matched by numeric position. Cross-group miswiring, missing adapters and ties may evade inference.
Only declared plan links are checked; undeclared connections are not automatically violations.

Export a draft with --write-expected draft.json. Review against design, then set status to
approved before using --expected. Observed wiring is never automatically approved intent.

## Limits and provenance

Down is not proof of a fault. Unobserved does not mean absent. One-sided evidence is not reciprocal.
Rates preserve tool-reported lane values and width; their product is not asserted as useful throughput.
GUIDs are the identities printed by the tool; LIDs only resolve peers within one scan.
Independent fabrics/scans are not merged. Only default node-by-node output is supported, not -l.
Unknown lines, ambiguous LIDs, conflicts and one-sided links are reported with source lines.

Existing output files are never overwritten. Field reports belong in ignored reports/.
examples/demo.html is synthetic and includes swapped adapters.
Exit codes: 0 no findings; 1 collection issues or check findings; 2 invalid input/execution failure.
Exit 0 does not certify design compliance.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Optional browser acceptance uses an isolated test environment with Playwright and Chromium:

```bash
IBVIS_BROWSER_TEST=1 PLAYWRIGHT_BROWSERS_PATH=.venv/browsers .venv/bin/python -m unittest discover -s tests -v
```

Browser tests verify clicks, search, exact ports, offline behavior and JavaScript errors.
