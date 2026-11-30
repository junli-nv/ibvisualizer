# IBVisualizer roadmap

Long-term goal: visualize ibdiagnet output with connectivity and diagnostic evidence.
Start with iblinkinfo. Do not run ibdiagnet in this phase.
The core workflow organizes incomplete build-stage evidence into layers, inspects Spine–Leaf
wiring first, then Leaf–host wiring and uplink/downlink counts. Keep it an offline visualizer,
not a fabric management platform.

1. Current: node-by-node import, snapshots, read-only collection, interactive topology,
   exact port evidence, explicit intent, historical changes and cautious peer voting.
   Import compressed text/snapshots and ZIP/tar members with container/member provenance;
   never merge scans automatically. Group HCA/mlx/rdma names with ambiguity isolation
   and explicit inference coverage. Report connected non-Active states separately from wiring
   faults. Use a large-fabric switch overview, on-demand neighborhoods, paged ports/findings
   and port-to-link indices. Reuse observations in HTML while preserving raw evidence and JSON.
   Infer hierarchy from external adjacency and shared neighbors, separate intra-chassis units
   and retain ambiguity. Provide Host–Leaf, Leaf–Spine and Spine–Core views in vertical layers.
   Put an adaptive centered trapezoid first, omitting unidentified tiers with no initial selection.
   Device selection recenters the main graph on direct upper/lower neighbors with device and
   connection port counts; support drill-down, Back and breadcrumb jumps with restored scope.
   Unify potential issues: group globally by device, scope to the selected device while exploring,
   explain yellow review markers and expand evidence on demand.
   Flag layer outliers, module-port deviations, peer gaps and parallel-link deficits as hypotheses.
   Accept GUID-based Core/Spine/Leaf overrides. Compare counts and reported relative capacity
   per Leaf and per Spine with an observed upper tier; mark potential bottlenecks high priority,
   keep unknown-rate count warnings tentative, and distinguish oversubscription from congestion.
   Validate synthetic miswires and the L20 fabric; keep field data ignored.
2. Next: explicit multi-fabric identity, multiple entry points, additional output versions,
   host aliases, HCA mappings, adaptive large layouts and reviewed wiring-plan editing.
3. Later: obtain real ibdiagnet directories from supported versions; build a version/field
   compatibility matrix and independent importers into the shared node/port/link/finding model.
   Overlay only available rate, width, counters, cable and diagnostic evidence. Preserve
   source file/record, capture time, units, missing values and counter resets. Distinguish
   cumulative counts from interval deltas. Prefer offline import. Active diagnostic execution
   and options require separate explicit authorization.

Unknown is not zero. Down is not proof of a fault. Explicit intent, historical changes and
inference remain distinct. Topology shortest paths are not asserted as forwarding routes.

## Implemented: visual review evidence and host overview
- Lazy per-port wiring diagrams separate observations from references and keep suggested missing ports unknown; capacity issues show up/down comparisons.
- Expandable host cards support search, paging, focused topology and restored navigation. Validated with the compressed field sample and Node interaction checks.

- Implemented scoped host/port explanations and overall port comparisons, validated against unchanged host counts and reduced ports in the U1 field sample.

- Simplified collection/settings information and removed the duplicate detailed graph. Added searched or pasted device groups, upstream topology aggregation, and direct versus shared-infrastructure review items.

- Corrected Host counts to show adapters with per-unit connection records/states, without inferring physical cable counts. Added Slurm-style hostlist expansion, zero-padding preservation and match validation.

- Corrected pasted-list review to show selected devices only, reset stale search/page state, and retain all-candidate browsing and deselection.

- Unified device search and bulk entry in one input with live name search, validated multi-name/Slurm lists, selected-device preview and explicit application.

- Removed the two-step selection that left the overview global after matching. Matches and checkbox changes apply immediately; selected-host links and shared uplinks are labeled. Same-Leaf unselected host links stay out of the diagram while whole-switch capacity evidence is retained.

- Fixed upward-only group expansion hiding Spine downlinks. Explicit switch groups include both directions and expose current neighbors during drill-down, while host-only filtering remains independent.

- Separated connection-level neighbor coloring from device-wide risks. Healthy Spine–Leaf links do not inherit Leaf capacity severity; other device risks remain visible as notes. Validated retained warnings for gaps, non-Active links, same-layer outliers and declared-plan differences.
