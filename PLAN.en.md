# IBVisualizer roadmap

[中文](PLAN.md) · [Usage](README.en.md) · [Development rules](DEVELOPMENT.en.md)

Focus on reliable **iblinkinfo** parsing, hierarchy, wiring review, raw evidence and interaction.
Handle incomplete build-stage scans while remaining lightweight and offline, rather than a fabric management platform.
New features require a confirmed use case; passing tests does not establish that a feature is needed.

## Implemented

- HTML output replaces an existing report by default while protecting source/role files; failed analysis preserves the previous report.
- Saved node-by-node iblinkinfo text; compressed streams and single-scan ZIP/tar with provenance; multiple candidates are rejected, never guessed or merged.
- ibdiagnet `.iblinkinfo` named ports and mixed numeric internal ports, repeated CA labels scoped as peer-unit records, and retained header provenance/capture start.
- GUID/port identities, raw lines and unknowns; separate reciprocal, one-sided, duplicate, conflicting and non-Active evidence.
- Interactive unresolved-role review lists unambiguous LF/LEAF, SP/SPINE and CORE name hypotheses before one default-No confirmation. Accepted names fill unknown roles only, retain original structural evidence and have distinct unverified report labels; non-interactive runs retain unknowns without prompting.
- Host grouping/ambiguity isolation, inferred chassis/U units and adjacency/shared-neighbor layers, plus explicit role overrides.
- Sparse initial access anchors use replicated multi-host attachments on exact switch-neighbor twins even without an access majority; hostless role alternatives and explicit-role precedence remain intact.
- Sparse far-side access cohorts use exact neighbor structure and ordinary CA evidence, including generic CX7 descriptions; retain distance alternatives and independent adapter identities.
- Partial hostless Leaf inference retains access/upper alternatives; ambiguous Leaf/Core roles stay unresolved. Cards expose role evidence, support and separate source-name clues rather than silently promoting hop distance to Core.
- Possible gaps, parallel deficits, layer outliers, module ports and host mapping checks without treating inference as design.
- Dedicated FNM management ports have separate counts and browsable evidence; reported labels and the verified Q3400_RA port-145 reference are distinct from data-capacity demand.
- Leaf and higher-tier-backed Spine capacity assessment, distinguishing port counts, reported capacity and measured congestion.
- Reported switch models appear on overview/focused cards and in a report-specific port-numbering guide; two verified connector references remain separate from observed IB IDs and unknown models.
- One adaptive diagram with host/switch selection, drill-down, Back, breadcrumbs, unit Scope and device groups.
- Unified name/GUID/Slurm selection, immediate updates, selected-device lists, one clear action, dynamic adapter counts and paging.
- State interpretation covers every known logical/physical name plus unknown/sentinel values and contradictory readings. Only reciprocal, conflict-free Active / LinkUp links are ready; keep all observed links visible, with separate observed/ready counts and state-specific next checks. Idle unconnected ports remain neutral.
- One Connection evidence diagram combines observed wires and distinct dashed device-pair candidates, including candidate-only cases; retain unknown candidate ports and separate observed/reference counts. Combine same-unit state/count findings without duplicate observed wires or unit options.
- Connection-level neighbor coloring with separate device risks; lazy wiring/capacity diagrams and source records.
- unittest, Node interaction checks and fixed local-sample acceptance; no live collection entry point.
- Pair-based switch connection issues name both endpoints and combine unit evidence; direct card navigation and upper/lower evidence replace duplicate detail selectors and the advanced-settings panel.
- Centered trapezoid layers use wider switch frames, including focused views; device cards wrap within each tier, with switch cards sized for full names and narrow-screen text wrapping.

## Next: reliability within the current scope

- Add sanitized node-by-node format/version boundary samples and clearly define supported and rejected formats.
- Expand regressions for partial scans, unknown roles, identity changes, conflicts, multiple units and large partial topologies.
- Keep auditing group, pair and whole-switch capacity boundaries to prevent unrelated risks appearing on a current connection.
- Improve paging, labels and lazy rendering while preserving one main topology and one device selector.
- Refine comparable host/module patterns using real design evidence, without deriving physical cable counts from names or fixed adapter counts.

## Validation claims

- Daily use is `--input … --html …`. Retain the existing manual-role requirement without expanding parameters or configuration workflows lacking an actual use case.
- Synthetic tests validate implementation paths; fixed-sample checks validate those assertions. Neither approves a design.
- Local analysis has no collection entry or collection timeout. Real-browser testing is optional and cannot be claimed unless executed.
- Keep field reports in ignored `reports/`; repository examples are synthetic only.
- Preserve scope, count, color and evidence rules in [Development rules](DEVELOPMENT.en.md), with both languages synchronized to current code.

- Role examples include JSON for 2 Core, 3 Spine and 5 Leaf switches with a matching synthetic node-by-node scan; retain one JSON format without an INI branch.
