# IBVisualizer roadmap

Long-term goal: visualize ibdiagnet output with connectivity and diagnostic evidence.
Start with iblinkinfo. Do not run ibdiagnet in this phase.

1. Current: node-by-node import, snapshots, read-only collection, interactive topology,
   exact port evidence, explicit intent, historical changes and cautious peer voting.
   Validate synthetic miswires and the L20 fabric; keep field data ignored.
2. Next: explicit multi-fabric identity, multiple entry points, additional output versions,
   host aliases, HCA mappings, large layouts and reviewed wiring-plan editing.
3. Later: obtain real ibdiagnet directories from supported versions; build a version/field
   compatibility matrix and independent importers into the shared node/port/link/finding model.
   Overlay only available rate, width, counters, cable and diagnostic evidence. Preserve
   source file/record, capture time, units, missing values and counter resets. Distinguish
   cumulative counts from interval deltas. Prefer offline import. Active diagnostic execution
   and options require separate explicit authorization.

Unknown is not zero. Down is not proof of a fault. Explicit intent, historical changes and
inference remain distinct. Topology shortest paths are not asserted as forwarding routes.
