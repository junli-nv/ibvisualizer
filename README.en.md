# IBVisualizer

[中文](README.md) · [Roadmap](PLAN.en.md) · [Development rules](DEVELOPMENT.en.md)

Lightweight offline topology and wiring reports from **node-by-node iblinkinfo output**.
For build-stage troubleshooting: organize switch layers and Spine–Leaf connections first, then inspect host attachments, possible gaps and capacity risks.
Runtime requires Python 3.9+ standard library only; browser assets are embedded. CLI/help and UI are English.

## Daily use: import a scan and view the report

Usually this is all you need:

```bash
./ibvisualizer-cli --input iblinkinfo.txt.gz --html topology.html
```

Open `topology.html` manually in a browser. No server, network connection or fabric access is needed. The program reads saved files only; it does not run iblinkinfo or launch a browser.

**Each HTML embeds the code and data at generation time. Updating the repository does not update existing reports: regenerate the report at the same output path or a new one.**
Existing `--html` output is replaced by default after successful analysis. The output cannot be the input or role file, including file aliases. Exit `0` means no check findings; `1` means collection issues or review items; `2` means invalid arguments/input or execution failure.
A report can be generated successfully with exit `1`; exit `0` is not design acceptance.

### ibdiagnet label-port output

Saved `ibdiagnet2.iblinkinfo` files use the same offline command:

```bash
./ibvisualizer-cli --input ibdiagnet2.iblinkinfo --html ibdiagnet-report.html
```

Numeric IB IDs and named labels such as `sw54p2`, `FNM1`, `FNMA1P146` and `ibB3D0F0HCA0p1s3` are preserved together. Named labels are not converted into invented numeric IDs. Header comments, version/command and scan timestamps are retained; an unambiguous UTC running timestamp supplies the capture start, separately from import and file-creation times. It is not a per-port observation time.

A named CA label repeated across distinct U-unit GUIDs of one structured switch retains separate peer-unit record contexts. This prevents overwriting unit evidence, without asserting physical ports or cables. Other multiple-peer evidence still conflicts; missing reverse records remain unverified. Host slot-pattern checks require one identifiable peer per adapter/port label, so repeated labels can reduce their coverage.

### Compressed input and archives

`--input` accepts saved node-by-node iblinkinfo text only, including gzip, bzip2, xz,
ZIP, tar, tar.gz/tgz, tar.bz2/tbz2 and tar.xz/txz. No manual extraction is needed.
ZIP/tar archives must contain one candidate scan file:

```bash
./ibvisualizer-cli --input scan.zip --html archive-report.html
```

Automatic selection prefers a unique regular `.txt`, `.log`, `.iblinkinfo` file or file named `iblinkinfo`; a sole regular file is accepted if none qualify.
Multiple candidates are rejected: provide a single-scan archive. Files are never guessed or merged. Automatic selection skips hidden files and `__MACOSX`.
Tar links and ZIP symbolic links are excluded; members are read in memory without extraction.
Text uses UTF-8 with optional BOM. Encrypted archives and recursive nested compression are unsupported.
Role files are uncompressed JSON supplied only to `--roles`, not scan input. `--input` does not read JSON snapshots.

## Investigate in the page

### Scope, selection and browsing

- **Scope** selects an inferred U unit/external component or all units; it is not a design-verified rail or fabric identity.
- **Find or select devices** is the unified host, adapter and switch selector. Name fragments filter candidates as you type; **Select matches** selects all matching results.
  Multiple names, GUIDs or Slurm hostlists require exact matches, for example `HGX[082,138,390-443]`.
  Leading zeros and multiple bracket groups are supported, up to 10,000 expanded names. Invalid, unknown or ambiguous input does not silently apply a partial list.
- Matching and checkbox changes immediately update the overview and issues. Matching shows selected devices only.
  **List view → All devices** adds candidates; **Clear group filter** removes the group while retaining Scope.
- Click cards to explore devices; use Back or the overview button to return. Layers form a centered trapezoid with wider Spine and Leaf frames; device cards wrap within each tier. Switch cards fit their full names and wrap text on narrow screens.
  **Back** and breadcrumbs restore earlier positions. **Full overview / Group overview** returns to the overview of the current Scope/group.
  Clear the group and select all units in Scope to see the whole fabric.

The centered diagram contains identified layers, without placeholder Core rows.
Host-only groups retain the selected hosts' Leaf connections and relevant shared uplinks, excluding other hosts on the same Leaf.
Explicit switch selection includes upper and lower neighbors; a single switch is centered automatically, and neighbors support continued exploration.
Mixed host/switch selections also include the explicitly selected switches' neighbors.
Shared uplinks and browsing history do not describe a host's actual traffic forwarding path.

### What the counts mean

Switch `↑ / ↓` values are **observed ports on connections shown within the current Scope and group**, including non-Active connections; unknown direction is not reported as zero.
A Leaf showing `4 up / 0 down` in a group does not mean the whole Leaf has only four ports or no hosts.
Capacity assessments retain full switch-port evidence for the selected units rather than counting only selected hosts.

Host cards count observed adapter identities dynamically, with no fixed count of eight or four.
Adapter counts, physical IB ports/cables and per-unit `(GUID, port)` connection records are different measures.
Physical cable counts are not guessed from incomplete mappings. Hosts can appear in several units: changing units may preserve host counts while changing record counts.
Host details retain recognized adapters and show connections/unit states in scope, without a downlink section.
**Not observed** does not establish a missing cable.

**Expand hosts** pages cards in the current scope, up to 48 per page, with navigation restoration and no second local search.
Grouping recognizes `host HCA-N`, `host mlxN_N` and `host rdma_N` descriptions.
Generic names or repeated adapter names within a host produce identity warnings; those adapters stay separate by GUID, retain descriptions and do not vote in host patterns.
Structured chassis prefixes and U-unit suffixes suggest grouping, not a verified physical inventory.
Selection targets currently grouped devices; disable **Group switch units into physical switches** for individual module GUID views.

### Issue colors and source evidence

- Overview and center colors describe device-wide findings; neighbor colors describe their connections to the center.
- Red means high-priority review, such as device capacity risk or a connection conflict; it does not mean measured congestion.
  Yellow marks other review items, including non-Active/unverified links, possible gaps or inferred mapping differences.
- Other device-wide risks on a neighbor remain neutral notes, without coloring healthy connections red. Open the neighbor to inspect its device-wide issues.
- Switch cards label the reported **Model** separately from inferred Leaf/Spine/Core roles. **Switch models and port numbering** lists only source models in this report, observed IB port-ID ranges and a connector schematic for the verified Q3400-RA and QM9700/MQM9700 references. Other specifications remain unknown. Native hardware port counts are not discovered physical cable counts; numeric IB IDs and U records are not OSFP cage numbers or a verified panel map.
- **Potential issues** groups switch-to-switch connection findings by both endpoint names (Leaf ↔ Spine, for example), combining observed state warnings and pattern-based gaps for the same pair. Device-wide risks remain grouped by device. Exploring a device limits the list to its related items; either endpoint can be explored from a connection entry.
  **Why this needs review** lazily draws wiring or capacity diagrams. **Connection evidence** combines solid observed wires and dashed amber device-pair candidates in one diagram, including candidate-only cases without an empty observed panel. Candidate ports remain unknown, count comparisons remain explicit, and candidates never enter observed cable counts. Mapping references remain separate comparison panels. Logical and physical state names, including multiword and unknown values, are retained separately; Active describes the logical state rather than a physical-health diagnosis. Link-state and peer-count issues for the same connection/unit share one selector option and deduplicated observed wires; state evidence remains visible.

  **Port states and interpretation** explains logical and physical states separately, including NoChange and unknown encodings, with verification suggestions rather than a claimed root cause. Known names follow [rdma-core](https://github.com/linux-rdma/rdma-core/blob/master/libibmad/dump.c) and [NVIDIA NVOS](https://networking-docs.nvidia.com/nvosinfinibandum/25.03.2006/open-telemetry). Only reciprocal, conflict-free Active / LinkUp connections count as ready in colors and capacity checks. Other observed combinations remain solid wires with review markers and exact state labels. A state-review diagram includes the healthy parallel connections too, with separate observed/ready totals. Idle unconnected Down ports are not automatically faults; source records preserve older conflicting observations and do not establish a timeline.
  **Raw evidence** retains finding fields; click observed wires for source records.

The neighbor list provides per-peer records and directional review actions. **View source port records** opens original port lines on demand.
Source records contain up to 100 rows per page, including unresolved connections and unassigned Down ports. Source evidence and capacity details are limited to the current device set and unit. Shared-switch source records can include other ports on that switch; these are not selected hosts' dedicated diagram links. Host records without a known unit are available only in the all-unit scope.

The page keeps one device-group selector and unit Scope. Open a neighbor's records or the upper/lower review actions for connection details. Switch units are grouped automatically from structured names; grouping remains inferred, and the original per-unit GUIDs and records remain available in source evidence. Import metadata and check coverage remain embedded in the report data and summarized by the CLI.

## Review unresolved roles using names

Run the usual command in an interactive terminal. If structural inference leaves switches unresolved and their names contain unambiguous `LF`/`LEAF`, `SP`/`SPINE` or `CORE` tokens, the CLI lists proposed roles and GUIDs, then asks once:

```text
Accept these name-based role hypotheses? [y/N]:
```

Enter `y` or `yes` to accept; Enter, `n`, other answers or end-of-input keep the roles unresolved and still generate the report. No extra parameter or role file is needed. Only separated name tokens (optionally followed by digits, case-insensitive) qualify; model suffixes and names containing conflicting role tokens do not supply a candidate. This fills unresolved roles only, preserving existing structural layers and explicit `--roles` assignments. Layer-dependent checks then use the accepted hypotheses.

Accepted cards show **Role inferred from name · user accepted · unverified**. The report retains the original structural basis and alternatives, separately from manual roles. The choice applies to this report; regenerating from the scan asks again. Redirected/non-interactive runs never wait for input or apply name hypotheses; they retain unknown roles and explain that interactive review is available. Unrecognized names remain unresolved.

## Specify known switch roles when necessary

Use `--roles switch-roles.json` to identify known Core, Spine and Leaf switch GUIDs when naming or inference is unreliable. Switches omitted from the file continue to use automatic inference.

Steps:

1. Generate and open a normal report, then select the switch to correct.
2. Open **View source port records** and copy its GUID from **Device / GUID**, rather than copying the remote peer GUID.
3. Create `switch-roles.json` with GUID keys and `core`, `spine` or `leaf` values. GUIDs below are placeholders: replace them with actual observed values.
   For chassis units U1–U4, specify each module GUID, normally using the same role for each unit in that chassis.

For example, 2 Core, 3 Spine and 5 Leaf switches (JSON only; INI is not supported):

```json
{
  "roles": {
    "0x0000000000000101": "core",
    "0x0000000000000102": "core",
    "0x0000000000000201": "spine",
    "0x0000000000000202": "spine",
    "0x0000000000000203": "spine",
    "0x0000000000000301": "leaf",
    "0x0000000000000302": "leaf",
    "0x0000000000000303": "leaf",
    "0x0000000000000304": "leaf",
    "0x0000000000000305": "leaf"
  }
}
```

```bash
./ibvisualizer-cli --input links.txt.gz --roles switch-roles.json --html roles-report.html
```

Only `core`, `spine` and `leaf` are accepted, overriding inference. Unknown GUIDs, non-switches and conflicting assignments to normalized GUIDs are rejected.
Assignments apply to the generated report; supply `--roles` again when analyzing the original file next time. Setting a role does not approve every connection.

A matching synthetic scan has 2 Core, 3 Spine, 5 Leaf switches and 10 hosts. Run it directly:

```bash
./ibvisualizer-cli --input examples/layered-demo.txt --html layered-with-roles.html --roles examples/switch-roles.json
```

See [the role example](examples/switch-roles.json) and [matching scan](examples/layered-demo.txt). This is not a recommended network design. The original two-Leaf example uses `examples/demo.txt` with `examples/demo-roles.json`. Use your actual design for your cluster; no Core assignment is needed when there is no Core.

Checks cover layers, connection states, peer patterns and capacity clues within the current scan.
Categories are `inferred` (layers/patterns/capacity), `observation` (non-Active states),
`identity` (grouping ambiguity) and `integrity` (collection-record issues).
Use issue filters and neighbor review actions for non-Active connections; idle, disconnected Down ports do not automatically indicate faults.

## Inference and capacity limits

Layers use external adjacency, shared neighbors and host attachments. Sparse initial scans can establish access anchors from at least two exact switch-neighbor twins, each connected to at least two distinct recognized hosts, with at least two switch neighbors and no ordinary CA attachment on those neighbors. This does not require a host-facing majority among empty twins; hostless twins retain their role ambiguity. Unless explicitly accepted for an unresolved role at the interactive prompt, LEAF/SPINE/CORE name tokens are retained as weak review clues: cards flag name/role disagreement without overriding structural evidence or manual roles. A hostless two-hop switch is not automatically a Core: strict neighbor subsets supported by a host-facing access majority can infer a partial Leaf while retaining alternatives. Indistinguishable Leaf/Core cases stay unresolved, with no upper-tier capacity assumption; role evidence and support are available on cards.
Intra-chassis structure is separate from external wiring. Reciprocal, conflict-free external connections establish structure, including non-Active states such as Initialize.
Unknowns and alternatives remain without reliable anchors; hostless Leaves are not asserted to be Core.
External components suggest possible planes, not independent fabrics.
A distant boundary cohort of at least three switches with identical switch neighbors may be inferred as another access side when it has ordinary CA attachment and every neighbor has more switch neighbors. Original distance layers remain alternatives. Generic ConnectX-7 CA descriptions count as adapter evidence, without inventing host names or adapter counts; this rule does not fold arbitrary higher tiers.

Possible gaps, parallel-link deficits, same/nonadjacent layers and repeated-module port differences are review clues, without invented missing ports.
Comparable reciprocal Active adapter mappings require at least two votes and a strict majority.
Small switch-set deviations additionally require identical slots, at least 75% agreement and a strict local majority.
Single hosts, missing records, ties and different naming can evade inference; HCA/mlx/rdma numbering is not forcibly equated.

Leaves, and Spines with a higher tier in the same external component, are assessed per module.
Dedicated FNM management links are excluded from data hierarchy, host-pattern checks and up/down capacity, with separate management counts and retained source records. Classification uses explicit FNM switch labels or the verified Q3400_RA numeric port-145 reference; per-link evidence distinguishes source labels from model references. This reference was checked against ibdiagnet PortLabels and active IsFNMPort evidence. Other models/unknown ports are not guessed, and an ordinary data port connected to a host named UFM remains a data port. Management links are browsable under Other / management connections.
Capacity uses Active, reciprocal, conflict-free ports and sums reported width × rate; it is not useful throughput or measured congestion.
Known upper tiers without verified Active uplinks, or complete consistent rate evidence showing more downlink than uplink capacity, trigger high-priority review.
Equal-width/equal-rate 16-up/20-down is 1.25:1; faster/wider uplinks may offset port-count differences.
Excess down-port counts with missing/inconsistent rates remain count-review items.
A top Spine without Core is not assumed to lack uplinks; internal connections are excluded and unknown directions remain unknown.
Design intent and traffic evidence are still needed to assess intended oversubscription and business impact.

Only default node-by-node iblinkinfo output is supported, not `-l` or other formats.
Unavailable BER, optical-power or cable-serial diagnostics are not invented.
Raw lines, line numbers, missing values, conflicts and one-sided evidence remain available. LIDs resolve peers only within one scan; independent scans are not merged.
Source evidence retains the input path, archive member and original line numbers. Import time is not substituted for unknown capture time.

## Examples, validation and development

All files under `examples/` are synthetic, not field reports. `demo.txt` / `demo.html` demonstrate swapped adapters; `layered-demo.txt` and `switch-roles.json` demonstrate three-tier role assignments.
Keep field files in ignored `reports/`; do not commit credentials, environments or browser binaries.

```bash
python3 -m unittest discover -s tests -v
```

Python tests cover required options, single-scan compression, multi-scan rejection, runnable role files, connection checks and evidence. Node, when installed, adds generated-report interaction tests.
Synthetic tests validate implementation workflows, not actual devices or approved designs.
Real-browser tests are skipped by default; explicitly enable them only after preparing isolated Playwright/Chromium test dependencies:

```bash
IBVIS_BROWSER_TEST=1 PLAYWRIGHT_BROWSERS_PATH=.venv/browsers .venv/bin/python -m unittest discover -s tests -v
```

Node logic checks do not replace browser layout acceptance. See [DEVELOPMENT.en.md](DEVELOPMENT.en.md) for maintenance and regression rules.

View references: [UFM](https://networking-docs.nvidia.com/ufmenterpriseum/6242/network-map),
[CVT](https://networking-docs.nvidia.com/cablevalidationtool/2.1.1/circuits-view),
[etherlink](https://github.com/junli-nv/etherlink). The project remains a lightweight iblinkinfo visualizer.
