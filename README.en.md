# IBVisualizer

[中文](README.md) · [Roadmap](PLAN.en.md)

Interactive IB connectivity and wiring reports from iblinkinfo.
For build-stage troubleshooting: organize Spine–Leaf layers and switch-to-switch
wiring candidates first, then inspect Leaf-to-host wiring and uplink/downlink port counts.
The longer-term goal is ibdiagnet output visualization; the current importer is iblinkinfo.
Python 3.9+ standard library only at runtime. CLI and web UI are English.
HTML is a self-contained offline file with no external assets or server.

## Inspect connectivity

Import saved node-by-node output without accessing the fabric:

```bash
./ibvisualizer-cli --input links.txt --html topology.html --json snapshot.json
```

`--input` also accepts gzip, bzip2 and xz compressed text or JSON, plus ZIP, tar,
tar.gz/tgz, tar.bz2/tbz2 and tar.xz/txz archives:

```bash
./ibvisualizer-cli --input iblinkinfo.txt.gz --html topology.html
./ibvisualizer-cli --input scans.zip --input-member day1/iblinkinfo.txt --html topology.html
```

An archive automatically selects a unique regular `.txt`, `.log`, `.json` file or a file
named `iblinkinfo`. If none match, a sole regular file is also accepted. Multiple candidates
require `--input-member` with the exact member name; scans are never merged automatically.
Automatic selection skips hidden files and `__MACOSX` metadata; tar/ZIP links are excluded.
Members are read in memory without filesystem extraction. Text uses UTF-8 with optional BOM.
Encrypted archives and recursive nested compression are unsupported. Reports retain the
archive path, member name and member-relative source lines. Imported JSON keeps its original
`source`; the current input location is recorded as `import_source`.

Open topology.html in a browser without a server or network connection.
The homepage draws only the identified layers in a centered trapezoid, with no initial device
selection and all units in scope. Without Core switches it shows Spine → Leaf → Hosts directly;
unobserved layers do not occupy placeholder rows. Tiers show device counts and port totals.
Switch cards show ↑ up / ↓ down observed ports, including connections that are not Active.
Unknown direction stays unknown; all-unit counts sum across units. Long tiers scroll internally.

Selecting a switch redraws the main topology around it: directly connected upper neighbors,
the selected device, and directly connected lower neighbors. Continue through Leaves, hosts
or other neighbors one device at a time. Each neighbor shows its own up/down totals and
ports to selected. Back restores the preceding device and display scope; breadcrumb buttons
jump to ancestors; Full overview returns to the whole fabric. Empty neighbor tiers are omitted.
Same-layer or unclassified observed connections appear separately. Dashed cards are suggested
peers from repeated wiring patterns, not observed connections.

One Potential issues area summarizes review items by device globally when nothing is selected,
and only issues associated with the selected device during exploration. Yellow denotes ordinary
review items: non-Active connections, possible gaps, unusual mappings or count imbalances with
incomplete rate evidence. Red marks high-priority potential capacity bottlenecks or missing
Active uplinks to a known higher tier; it does not assert measured congestion. Cards explain why.
Why this needs review expands the rationale;
Raw evidence expands original records. Connection records appear only after opening a connection.
**Collection info and advanced settings** contains provenance, whole-snapshot statistics, check coverage and necessary settings. The duplicate detailed topology and its zoom/expansion controls have been removed.

The neighbor list below the graph shows full device names and port counts; selecting a connection
opens the A/B endpoints and original source lines. Port records and provenance remain available on demand. Host ↔ Leaf, Leaf ↔ Spine and Spine ↔ Core filter details.
Search covers the detail view; all layers includes unresolved devices and unassigned Down ports.
Port pages contain 100 records; issue summaries page device groups without discarding evidence.

Host grouping recognizes explicit `host HCA-N`, `host mlxN_N` and `host rdma_N` descriptions,
preserving GUIDs and original descriptions. Generic names such as `localhost` or duplicate
adapter names under one host generate an identity warning. Affected adapters remain separate
by GUID and are excluded from host voting. Structured chassis prefixes and U-unit suffixes
suggest switch grouping; module identities and ports remain available. Layers and browsing
history describe adjacency and exploration, not fabric forwarding routes.

Collect once on a fabric-connected host with iblinkinfo already available:

```bash
./ibvisualizer-cli --html topology.html --json snapshot.json
```

Use --ca mlx5_0 --port 1 to select the entry point. Default timeout: 30 seconds.
No installation, service restart or device configuration is performed by the collector.

## Check wiring

### Infer hierarchy and wiring patterns

Inference compares external switch adjacency and shared neighbors, using host attachments to
orient the layers. LEAF/SPINE name tokens do not decide roles. Candidate intra-chassis U-unit
links are counted separately from external wiring. Only reciprocal, conflict-free links
establish hierarchy; non-Active reciprocal links remain structural evidence. Without reliable
anchors roles remain unknown. An upper-tier distance that also fits a hostless Leaf retains
alternative layers; it is not a confirmed Core. External components suggest possible planes,
not independent fabrics.

Additional inferred findings cover same/nonadjacent layers, inconsistent ports across repeated
modules, unobserved peer-majority connections and parallel-link deficits to an existing peer.
These are hypotheses, not confirmed miswires or missing cables; absent port numbers are never
invented. Host comparisons can also flag small changes to the switch set, requiring identical
observed slots, at least 75% slot agreement and a strict local majority.

### Specify Core / Spine / Leaf roles

GUID-based roles override inference, regardless of device names:

```json
{"roles":{"0x0000000000000001":"core","0x0000000000000002":"spine","0x0000000000000003":"leaf"}}
```

```bash
./ibvisualizer-cli --input links.txt.gz --roles switch-roles.json --html topology.html
```

Replace the example GUIDs with observed switches; specify each module GUID for a chassis.
Only `core`, `spine` and `leaf` are accepted. Unknown GUIDs, non-switches and conflicting roles
are rejected. Snapshots retain `role_overrides` on reimport; an explicit new role file replaces
those overrides. Roles constrain hierarchy; they are separate from port-level wiring intent.

### Leaf / Spine uplink/downlink capacity

Leaves, and Spines with a higher tier in the same external component, are assessed per module.
Details show observed/Active port counts, a port-count ratio and a relative capacity ratio using
sums of Active link width × reported rate. Complete, consistent rate evidence with more reported
downlink capacity than uplink capacity yields a red high-priority potential bottleneck.
Equal-rate 16-up/20-down is 1.25:1. Fewer but faster/wider uplinks can offset port-count differences;
counts alone do not trigger red. Excess counts with missing or inconsistent rate evidence stay yellow.
Active downlinks with no verified Active uplink to a known higher tier trigger a high-priority
potential isolation/capacity-loss finding, never infinity. A top-tier Spine without Core is not
assessed as missing uplinks. Without higher-tier evidence, a single-tier switch is not assumed faulty.
Internal links are excluded and unclassified peers remain separate. Relative capacity is not
measured useful throughput or congestion; intended oversubscription and actual traffic need review.

### Explicit wiring plan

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

The separate observation category reports connections with a reported peer that are not Active;
it does not assert miswiring. The page shows port-state counts and a non-Active connection view.
Unconnected Down ports remain in counts and details without automatic fault findings.
CLI and page show checked versus recognized hosts, ungrouped adapters and ambiguous adapters
to make the limits of majority-vote coverage visible.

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
When Node is installed, unittest discovery also runs a browser-free DOM harness against
generated small and large reports to check navigation, port search and pagination.

Design references: [UFM hierarchical topology](https://networking-docs.nvidia.com/ufmenterpriseum/6242/network-map)
and [CVT correlated endpoint views](https://networking-docs.nvidia.com/cablevalidationtool/2.1.1/circuits-view).
This project analyzes offline iblinkinfo snapshots; it does not collect or invent unavailable
BER, optical power, cable serial numbers or other diagnostic fields.

**Expand hosts** in the overview shows named host cards with adapter and connected-switch counts, search and pagination. Click a host to explore its upstream topology; Back restores the expansion, search and page.

**Why this needs review** draws per-unit wiring or up/down capacity diagrams. Solid lines are observed; dashed lines are reference or suggested connections. Peer-majority inference, declared plans and historical snapshots remain distinct; unknown ports stay unknown. Click observed lines for endpoint records. Port ordering is inspired by [etherlink](https://github.com/junli-nv/etherlink).

When a unit is selected, Hosts shows connected adapters and compares scoped and overall connection-record counts and explains that the same host can connect to multiple units; cards label the selected unit.

### Review a device group

Open **Choose a device group to review** and use **Find or select devices** for both searching and entering multiple names, GUIDs or Slurm hostlists. Name fragments filter candidates as you type. **Select matches** immediately reviews the matching devices and updates the overview and issues. Checking or unchecking a device also takes effect immediately. Multiple names and hostlists require exact matches; unmatched or ambiguous names leave the existing selection intact and display a message.

For host-only selection, the diagram and issues cover selected hosts and their upstream switches, excluding other host branches. Explicit switch selection shows both upper and lower neighbors. Findings distinguish direct issues from shared upstream risks; shared risks do not establish faults on selected hosts. Diagram port counts cover group connections, while capacity assessments retain whole-switch evidence. Unit scope still applies; unknown roles may limit upstream tracing. This checks snapshot wiring, not live traffic or reachability. **Clear group filter** restores the all-device view.

### Host adapters and unit records

Host cards count adapters rather than summing `(GUID, port)` records across units as physical uplinks. Selecting a host shows per-adapter unit states without a downlink area; unobserved records remain unknown. HGX082, for example, has 8 adapters and 29 reported connection records; the latter is not 29 cards or a physical cable count.

Device-group input accepts Slurm-style numeric lists, ranges and leading zeros: `HGX[082,138,609,619,654],HGX[390-443]`, `HGX[008-010]`, and multiple bracket groups such as `rack[1-2]node[01-02]`. Expansion precedes exact matching; unmatched or ambiguous names are reported. Malformed brackets, descending ranges and expansions exceeding 10,000 names are rejected.

After a device list matches, the picker clears the previous search and shows selected devices only for review, removal and pagination. Switch **List view → All devices** to add candidates. There is no second apply step: matching and checkbox changes immediately update the diagram and issues.

In a group view, **Selected-host connections** include only links from selected hosts to their Leaves, excluding other hosts on the same Leaf. **Shared upstream links** identify relevant Leaf–Spine and Spine–Core connections. These are not per-host traffic paths. Diagram port counts cover the group; capacity risks retain whole-switch evidence.

Explicit switch selection includes both upper and lower neighbors and centers a single selected switch. Continue from Core/Spine through Leaves to hosts and return with Back. Host-only selections remain limited to the selected hosts and their upstream network, excluding other hosts on the same Leaf.

Focused neighbor cards are colored by their connections to the center, rather than by unrelated whole-device capacity or wiring issues. If those connections have no review item, separate neutral notes retain other device-wide risks. Opening the neighbor shows its device-wide severity on the center card; the overview also retains device-wide coloring. Non-Active or unverified links, conflicts, possible gaps and wiring-plan differences still flag the relevant pair.
