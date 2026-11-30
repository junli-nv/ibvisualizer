"""Explicit wiring intent, snapshot differences and cautious peer voting."""
from collections import Counter, defaultdict
from .parser import guid

def endpoint(value):
    return guid(value["node"]), int(value["port"])

def key(link):
    return tuple(sorted((endpoint(link["a"]), endpoint(link["b"]))))

def intent(snapshot):
    return dict(schema_version=1, links=[
        dict(a=l["a"], b=l["b"]) for l in snapshot["links"]
        if l["active"] and l["reciprocal"] and not l["conflict"]])

def compare(snapshot, reference, baseline=False):
    actual = {key(l): l for l in snapshot["links"]}
    known = {(p["node"], p["port"]): p for p in snapshot["ports"]}
    results, wanted, occupied = [], set(), {}
    if not isinstance(reference.get("links"), list):
        raise ValueError("Reference must contain a links list")
    for link in reference["links"]:
        pair = key(link)
        if any(p < 1 for _, p in pair) or pair[0] == pair[1]:
            raise ValueError("Invalid reference endpoint")
        for e in pair:
            if e in occupied and occupied[e] != pair:
                raise ValueError("Reference assigns one port to multiple peers")
            occupied[e] = pair
        wanted.add(pair)
        observed = actual.get(pair)
        if observed and observed["active"] and not observed["conflict"]:
            if observed["reciprocal"]:
                continue
            status = "one-sided"
        else:
            changed = [k for k in actual if k != pair and set(k) & set(pair)]
            status = ("unobserved" if any(e not in known for e in pair)
                      else "rewired" if changed else "not-active")
        changed = [k for k in actual if k != pair and set(k) & set(pair)]
        results.append(dict(category="baseline" if baseline else "expected",
            severity="warning" if baseline or status in ("unobserved", "one-sided") else "error",
            status=status, expected=link, observed=[actual[k] for k in changed],
            message={"unobserved": "Reference endpoint not observed; coverage unknown",
                "rewired": "Observed peer differs from reference",
                "not-active": "Reference connection is not observed active",
                "one-sided": "Only one endpoint confirms the reference connection"}[status]))
    if baseline:
        for pair in actual.keys() - wanted:
            results.append(dict(category="baseline", severity="info",
                status="added", observed=[actual[pair]],
                message="Connection absent from baseline"))
    return results

def consistency(snapshot):
    nodes = {n["id"]: n for n in snapshot["nodes"]}
    hosts, groups = defaultdict(dict), defaultdict(list)
    for link in snapshot["links"]:
        if not link["active"] or not link["reciprocal"] or link["conflict"]:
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
        pattern = tuple(sorted((slot, values[0][0]) for slot, values in slots.items()))
        signature = tuple(sorted(slots))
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
    """Describe connected non-Active links without asserting a wiring fault."""
    return [dict(category='observation', severity='warning', status='not-active',
                 observed=[link],
                 message='Reported peer connection is not Active; investigate link state, not proof of miswiring')
            for link in snapshot['links'] if not link['active']]
