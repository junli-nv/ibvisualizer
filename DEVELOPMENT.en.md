# Development rules

[中文](DEVELOPMENT.md) · [Usage](README.en.md) · [Roadmap](PLAN.en.md)

These rules record agreed product behavior. Check UI, CLI/help, examples and both documentation languages when changing related code; newer user requirements take precedence and should update these rules. Focus on **iblinkinfo** parser, hierarchy, wiring, evidence and interaction reliability, keeping the tool lightweight and offline.

## Feature admission

- New functionality must serve a confirmed troubleshooting use case or current problem. Technical feasibility alone does not justify another flag, configuration file, export or comparison workflow.
- Optional features still impose complexity. Passing tests does not establish user value. Fix current workflows before adding only concretely needed extensions.
- Focus on one scan, compressed input, layers, host/switch selection, wiring checks and evidence. Do not guess or merge multi-scan archives. Retain existing manual roles without inventing unconfirmed configuration workflows.

## Interaction and scope

1. Keep one main topology. Per-port issue diagrams supplement evidence, rather than adding a second global graph or redundant up/down sketch.
2. Device groups use one name/GUID/Slurm input, one persistent selection and one clear action. Keep unit Scope separate from device selection. Browse cards and upper/lower connection evidence directly; do not add duplicate focus/detail-type selectors or an advanced-settings panel. Group structured switch units automatically while retaining per-unit evidence.
3. Matching, checking and unchecking immediately update topology, counts and issues. No hidden matched-but-not-applied stage. Failed lists must not silently apply subsets; successful matching shows selected devices with an all-candidate option.
4. Hosts, adapters and switches are selectable. Host-only groups include only their Host–Leaf links, excluding other hosts on the same Leaf.
5. Explicit switch selection includes observed upper, lower, same-layer and unresolved neighbors. Center a single switch, support Core/Spine → Leaf → Host exploration and Back. Mixed selections include explicitly selected switch neighborhoods.
6. Draw actual identified layers as a centered trapezoid, with outer widths increasing from 60% to 100% (80% for a single layer), including focused views, without empty Core placeholders. Device cards wrap and expand to fill the available width of each tier, including the last row and the selected center card. Switch cards show full names and size to their content, wrapping long names only when constrained by the available width. Hosts have no downlink section; unresolved switch roles are not known zero connections.
7. Overview returns within the current Scope/group. Back restores position and display state. Scope changes clear old evidence so stale results cannot overwrite a new selection.

## Identity, counts and assessment

- Preserve GUID/adapter/port identities; names do not determine roles by default. After structural inference, an interactive CLI may offer unambiguous LF/LEAF, SP/SPINE or CORE tokens for unresolved switches only, listing proposals before one default-No confirmation. Never prompt or apply names in non-interactive runs. Accepted name hypotheses stay separate from manual roles and structural evidence; keep original alternatives, mark them visibly as unverified and never replace established layers or explicit roles. Chassis grouping and U components are inferred; explicit roles take precedence.
- Numeric ports and ibdiagnet named labels remain distinct source identities. Repeated named CA labels across distinct U units of one structured switch retain peer-unit record context, never fabricated numeric IDs or physical cable mappings; other conflicts and one-sided evidence stay visible. Preserve header comments/times and distinguish capture start, file creation and import.
- Sparse initial access anchors may use at least two exact switch-neighbor twins, each attached to at least two distinct recognized hosts, when they have at least two switch neighbors and none of those neighbors has ordinary CA attachment. Hostless twins remain ambiguous; generic CA labels, adapter multiplicity and management/internal links do not establish this fallback. Explicit roles take precedence.
- A hostless two-hop switch must not be labeled Core when access-neighbor evidence is equally plausible. Partial Leaf inference requires at least three switch neighbors, strict neighborhood containment, at least two host-facing references and a strict comparable-peer majority; retain alternatives and explicit-role precedence. Equal/insufficient Leaf/Core evidence stays unresolved and cannot create top-Spine capacity risks. Unaccepted name hints stay separate weak review clues, with visible disagreements and role evidence on cards.
- Source switch model tokens are distinct from inferred roles. Cards show both; the report-wide model guide keeps unknown specifications and IB identifiers intact. Verified hardware references are explanatory only: no inferred panel mapping, port clipping, cable-count conversion or changes to topology/capacity checks.
- Sparse far-side access inference requires a distant cohort of at least three exact switch-neighbor twins, ordinary CA evidence and strictly broader switch neighborhoods upstream. Keep original distance alternatives and manual-role precedence; generic CX7 descriptions do not establish host identity. Hostless or unreliable-CA evidence alone must not fold higher tiers.
- Adapter counts are dynamic, never fixed at eight or four. Distinguish adapters, physical IB ports, cables and per-unit port records. Keep missing mappings unknown instead of labeling record totals as physical uplinks.
- Dedicated FNM management links stay out of data-layer inference, host patterns and data capacity; preserve them with separate counts/source evidence and Other / management browsing. Use reported FNM labels or the verified exact Q3400_RA port-145 reference, retaining per-link observed/model-reference provenance. Never classify management by a UFM hostname or a generic port-number range, and never relax capacity thresholds to mask misclassification.
- Diagram port counts describe displayed scope, not the entire switch. Shared-switch capacity uses complete port evidence for the selected units, not just selected-host demand.
- Scope components/units are not verified fabric/rail identities. Never merge independent scans automatically. The same hosts can appear in multiple units with different record counts.
- Overview/center colors assess devices; neighbor colors assess connections to the center. Unrelated whole-device capacity or other-link problems must not color healthy current connections red; retain separate device notes.
- Potential issues groups switch-to-switch state, peer-gap, parallel-link and layer-link findings by both endpoint devices, including in focused views. Keep each finding once, retain unit evidence, and keep whole-device risks separate. Connection entries allow exploring either endpoint.
- Peer-pattern gaps and parallel-link deficits share one Connection evidence diagram with observed links: solid for observations, dashed amber for device-pair candidates, with unknown candidate ports and explicit count comparisons. Candidate-only cases have no extra empty observed panel. Candidates stay outside observed-port models, pagination and cable counts and cannot open invented records. Draw each observed cable with its actual local and remote ports; counts of findings are not counts of missing cables.
- Within a connection entry, combine observed link-state and peer-count findings for the same unit into one diagram/selector option. Keep state descriptions and inferred comparisons distinct inside it; deduplicate observed links by identity, retaining their source records. Mapping-reference diagrams remain separate.
- Preserve logical and physical state fields separately, including multiword names, NoChange and unknown `?(n)` values; never whitelist away unfamiliar evidence. Logical Active is not a physical-health diagnosis. Repeated local physical-state conflicts must remain visible.
- All observed connections remain drawn, including healthy parallel links beside a state warning. Only reciprocal, conflict-free logical Active / physical LinkUp observations count as ready; every other connected state is marked for review. Keep observed, ready and inferred-missing counts separate. Explain each known logical/physical state, NoChange, unknown values and endpoint/repeated-record differences with cautious next checks. Retain superseded unconnected records too. Idle unconnected Down / Polling, Sleep or disabled ports alone are not faults.
- Active and reciprocal observations do not establish end-to-end reachability, traffic paths, correct intent or performance. Missing-peer references and peer/module patterns remain review clues.
- Distinguish known roles, inference and state observations, without presenting observations as confirmed design. Down is not a fault by itself, unobserved is not absent, missing ports are not invented, and count/reported-capacity ratios are not measured throughput or congestion.

## Evidence, code and documentation

- Runtime uses Python 3.9+ standard library and bundled assets. Reuse existing selection, neighbor, risk and evidence paths; remove obsolete DOM references, styles and unreachable branches.
- Cache only within the current draw context; invalidate on selection, Scope and grouping changes. Render source records on demand rather than repeatedly building hidden tables.
- Do not discard data when simplifying the UI. HTML observation indices must reconstruct every record; embedded report data retains evidence and provenance without adding a user export workflow. Import time never replaces unknown capture time.
- Source evidence is limited to the current device set and unit. Source records can include other raw ports of shared switches; do not describe those as selected hosts' dedicated diagram links.
- Existing HTML reports are replaced by default after analysis; protect input and role files, including aliases, and preserve an existing report when analysis fails. CLI/help and UI remain English; README, PLAN and DEVELOPMENT stay synchronized in Chinese/English. Lead with offline use and provide a runnable example for manual roles. Do not add live collection, internal-data export options or workflows lacking an actual need.
- Reports embed static code/data; upgrading code does not update old HTML. Regenerate reports and synthetic examples after UI changes and document that requirement.
- Do not commit field reports, credentials, environments or browser binaries. Use ignored `reports/` for field acceptance and synthetic data only under `examples/`.

## Validation and support claims

```bash
python3 -m unittest discover -s tests -v
```

Regressions should cover changed behavior rather than mirror implementation:

- Host groups, Slurm expansion, failed-list preservation and immediate count updates.
- Switch directions, Core → Spine → Leaf → Host exploration/Back, and no leaked branches after returning to host-only groups.
- Dynamic adapter/per-unit records and unit-scoped source/capacity details.
- Healthy pairs without inherited device severity, while real non-Active links, gaps, conflicts and inferred mapping differences remain visible.
- Port pagination, raw lines, unknowns, contradictory observations, archive provenance and offline behavior.

Offline input, runnable role files and connection checks use synthetic fixtures. CLI input and HTML output are required: missing options never trigger collection. There are no local-analysis timeouts, live-collection or JSON-export options.

With Node installed, `tests/report_harness.js` checks generated interactions and DOM references. Its `field` mode has assertions tied to one local sample, rather than being generic acceptance for arbitrary HTML.
Real-browser dependencies are optional and not run by default; claim browser acceptance only after an actual permitted run in a prepared isolated environment. Node logic checks do not validate layout.
Field-sample checks do not approve a design. Distinguish implementation tests, fixed-sample acceptance and actual collection validation rather than claiming everything is verified.
