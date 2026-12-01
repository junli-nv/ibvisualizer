"""Peer-pattern and observed connection-state checks for one scan."""
from collections import Counter, defaultdict
from .parser import slot_sort_key, is_fabric_management_link
from .states import link_ready, state_ready, evidence, differences, idle_unconnected

def consistency(snapshot):
    nodes = {n["id"]: n for n in snapshot["nodes"]}
    hosts, groups = defaultdict(dict), defaultdict(list)
    for link in snapshot["links"]:
        if not link_ready(link) or is_fabric_management_link(link, nodes):
            continue
        for left, right in ((link["a"], link["b"]), (link["b"], link["a"])):
            n, peer = nodes[left["node"]], nodes[right["node"]]
            if n["host"] and peer["kind"] == "Switch":
                slot = (n["adapter"].casefold(), left["port"])
                hosts[n["host"].casefold()].setdefault(slot, []).append(
                    (peer["id"], n["id"], right["port"]))
    for host, slots in hosts.items():
        if any(len(values) != 1 for values in slots.values()):
            continue
        pattern = tuple(sorted(((slot, values[0][0]) for slot, values in slots.items()), key=lambda v: slot_sort_key(v[0])))
        signature = tuple(sorted(slots, key=slot_sort_key))
        switches = tuple(sorted({values[0][0] for values in slots.values()}))
        groups[(signature, switches)].append((host, pattern))
    coverage = dict(recognized_adapters=sum(bool(n.get('host')) for n in nodes.values()),
                    ungrouped_adapters=sum(n['kind'] == 'CA' and not n.get('internal')
                                          and not n.get('host') for n in nodes.values()),
                    ambiguous_adapters=sum(bool(n.get('host_ambiguous')) for n in nodes.values()),
                    recognized_hosts=len({n['host'].casefold() for n in nodes.values() if n.get('host')}),
                    eligible_hosts=sum(len(members) for members in groups.values()),
                    checked_hosts=0)
    results = []
    for members in groups.values():
        votes = Counter(pattern for _, pattern in members)
        reference, count = votes.most_common(1)[0]
        if count < 2 or count * 2 <= len(members):
            continue
        coverage['checked_hosts'] += len(members)
        for host, pattern in members:
            if pattern != reference:
                results.append(dict(category="inferred", severity="warning",
                    status="suspected", host=host, votes=count, total=len(members),
                    message="Adapter-to-switch mapping differs from group majority",
                    reference=[dict(adapter=s[0], port=s[1], switch=g) for s, g in reference],
                    actual=[dict(adapter=s[0], port=s[1], switch=g) for s, g in pattern]))
    snapshot['check_coverage'] = coverage
    return results


def operational(snapshot):
    """Interpret all saved state fields, preserving uncertainty and idle ports."""
    findings, linked = [], set()
    for link in snapshot['links']:
        records = link['observations']
        linked.update((r['node'], r['port'], r.get('port_context'), r['line']) for r in records)
        if state_ready(records):
            continue
        notes = differences(records)
        findings.append(dict(category='observation', severity='warning',
            status='not-active' if not link['active'] else 'physical-state-review', observed=[link],
            state_evidence=evidence(records), state_notes=notes,
            message='Reported logical/physical port states require review; not a confirmed cable fault. ' + ' '.join(notes)))
    unlinked = defaultdict(list)
    for record in snapshot['ports'] + snapshot.get('extra_observations', []):
        key = (record['node'], record['port'], record.get('port_context'), record['line'])
        if key in linked:
            continue
        unlinked[key[:3]].append(record)
    for records in unlinked.values():
        notes = differences(records)
        if all(idle_unconnected(r) for r in records) and not notes:
            continue
        record = records[0]
        # No resolved link is invented, even if a state suggests a live port.
        finding = dict(category='observation', severity='warning', status='port-state-review',
                       node=record['node'], port=record['port'], state_evidence=evidence(records),
                       state_notes=notes + ['No resolved peer connection; absence of a peer in this scan is not proof of a missing cable.'],
                       message='Port state requires review; peer connection is unresolved in this scan')
        if record.get('port_context'):
            finding['port_context'] = record['port_context']
        findings.append(finding)
    return findings
