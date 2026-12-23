"""Evidence-based topology hypotheses for incomplete build-stage scans.

Layers, chassis and peer references are inferred, never approved wiring intent.
"""
from collections import Counter, defaultdict, deque
from itertools import combinations
import re
import math
from .parser import guid, slot_sort_key, is_fabric_management_link, fabric_management_evidence
from .states import link_ready

UNIT = re.compile(r'^(.+:[^/]+)/([Uu]\d+)$')
NAME_ROLE = re.compile(r'(?:^|[-_;\s])(leaf|spine|core)(?=$|[-_:.\d\s])', re.I)


def _name_role_hint(description, abbreviations=False):
    # Name clues remain separate from structural votes; applying a candidate
    # to an unresolved role requires the caller's explicit acceptance.
    name = description.rsplit(':', 1)[0]
    if abbreviations:
        aliases = {'lf': 'leaf', 'leaf': 'leaf', 'sp': 'spine', 'spine': 'spine', 'core': 'core'}
        tokens = re.split(r'[-_;:.\s/]+', name.casefold())
        hints = {aliases[m[1]] for token in tokens
                 if (m := re.fullmatch(r'(leaf|lf|spine|sp|core)\d*', token))}
    else:
        hints = {value.casefold() for value in NAME_ROLE.findall(name)}
    return next(iter(hints)) if len(hints) == 1 else None


def name_role_candidates(snapshot):
    """Offer unambiguous name hypotheses only for structurally unresolved switches."""
    descriptions = {node['id']: node['description'] for node in snapshot['nodes']
                    if node['kind'] == 'Switch'}
    return {record['node']: role for record in snapshot.get('topology', {}).get('switches', [])
            if record['layer'] is None and record['node'] not in snapshot.get('role_overrides', {})
            and (role := _name_role_hint(descriptions[record['node']], abbreviations=True))}


def _chassis(switches):
    candidates = defaultdict(list)
    for node, value in switches.items():
        match = UNIT.match(value['description'])
        if match:
            candidates[match[1]].append((node, match[2].upper()))
    membership, units, chassis = {}, {}, []
    for base, members in sorted(candidates.items()):
        if len(members) < 2 or len({unit for _, unit in members}) != len(members):
            continue
        identity = 'chassis:' + base
        for node, unit in members:
            membership[node], units[node] = identity, unit
        chassis.append(dict(id=identity, label=base.split(';', 1)[-1].rsplit(':', 1)[0],
                            nodes=sorted(node for node, _ in members),
                            basis='Shared structured description prefix and distinct U-unit suffixes; inferred'))
    return membership, units, chassis


def _structural_peers(adj):
    # Only pairs with shared neighbors are compared, rather than all node pairs.
    shared = Counter()
    for neighbors in adj.values():
        shared.update(combinations(sorted(neighbors), 2))
    similar = {node: set() for node in adj}
    for (a, b), count in shared.items():
        union = len(adj[a]) + len(adj[b]) - count
        if count >= 2 and (count * 5 >= union * 4 or count >= 3 and union - count == 1):
            similar[a].add(b)
            similar[b].add(a)
    return similar


def _access_distances(adj, seeds):
    layers = {node: 0 for node in seeds}
    anchors = {node: node for node in seeds}
    parents = {}
    queue = deque(sorted(seeds))
    while queue:
        node = queue.popleft()
        for peer in sorted(adj[node]):
            if peer not in layers:
                layers[peer] = layers[node] + 1
                anchors[peer] = anchors[node]
                parents[peer] = node
                queue.append(peer)
    return layers, anchors, parents


def _distant_access_groups(adj, host_peers, layers, specified):
    """Recover sparse far-side access cohorts, without folding every long path.

    Exact switch-neighbor twins at a narrower boundary, with ordinary CA
    evidence, can be a second access side. A hostless tier alone is ambiguous.
    Keep the original distance as an alternative rather than approving intent.
    """
    groups = defaultdict(list)
    for node, neighbors in adj.items():
        if len(neighbors) >= 2:
            groups[tuple(sorted(neighbors))].append(node)
    for neighbors, members in sorted(groups.items()):
        distances = {layers.get(node) for node in members}
        if len(members) < 3 or len(distances) != 1:
            continue
        distance = next(iter(distances))
        if distance is None or distance < 3:
            continue
        if any(specified.get(node, 'leaf') != 'leaf' for node in members):
            continue
        if not any(host_peers[node] for node in members):
            continue
        if not all(len(adj[peer]) > len(neighbors) for peer in neighbors):
            continue
        yield sorted(members), distance


def _host_neighborhoods(snapshot, nodes):
    """Find local slot-pattern majorities even if an outlier changes switch sets."""
    hosts = defaultdict(dict)
    for link in snapshot['links']:
        if not link_ready(link) or is_fabric_management_link(link, nodes):
            continue
        for left, right in ((link['a'], link['b']), (link['b'], link['a'])):
            node = nodes[left['node']]
            if node.get('host') and nodes[right['node']]['kind'] == 'Switch':
                slot = (node['adapter'].casefold(), left['port'])
                hosts[node['host'].casefold()].setdefault(slot, []).append(right['node'])
    signatures = defaultdict(list)
    for host, slots in hosts.items():
        if any(len(peers) != 1 for peers in slots.values()):
            continue
        pattern = tuple(sorted(((slot, peers[0]) for slot, peers in slots.items()), key=lambda v: slot_sort_key(v[0])))
        signatures[tuple(sorted(slots, key=slot_sort_key))].append((host, pattern))
    already = {f.get('host') for f in snapshot.get('checks', []) if f['category'] == 'inferred'}
    findings = []
    for members in signatures.values():
        votes = Counter(pattern for _, pattern in members)
        references = [pattern for pattern, count in votes.items() if count >= 2]
        for host, pattern in members:
            if host in already:
                continue
            nearby = [(reference, sum(a == b for a, b in zip(pattern, reference)))
                      for reference in references if reference != pattern]
            nearby = [(ref, score) for ref, score in nearby
                      if score >= 2 and score * 4 >= len(pattern) * 3]
            if not nearby:
                continue
            best = max(score for _, score in nearby)
            winners = [ref for ref, score in nearby if score == best]
            if len(winners) != 1:
                continue
            reference = winners[0]
            total = sum(count for other, count in votes.items()
                        if sum(a == b for a, b in zip(other, reference)) * 4 >= len(reference) * 3)
            count = votes[reference]
            if count * 2 <= total:
                continue
            findings.append(dict(category='inferred', severity='warning', status='host-neighborhood-outlier',
                host=host, votes=count, total=total,
                message='Adapter mapping differs from a nearby host majority, including a different switch set',
                reference=[dict(adapter=s[0], port=s[1], switch=g) for s, g in reference],
                actual=[dict(adapter=s[0], port=s[1], switch=g) for s, g in pattern],
                topology_evidence=dict(agreement=best, slots=len(pattern),
                    reference_hosts=sorted(h for h, p in members if p == reference),
                    basis='Same observed slot signature; at least 75% slot agreement; strict local majority')))
    return findings


def infer(snapshot, roles=None, name_roles=None):
    nodes = {node['id']: node for node in snapshot['nodes']}
    switches = {node: value for node, value in nodes.items() if value['kind'] == 'Switch'}
    management_links = {}
    for link in snapshot['links']:
        evidence = fabric_management_evidence(link, nodes)
        if evidence:
            management_links[link['id']] = evidence
    roles = snapshot.get('role_overrides', {}) if roles is None else roles
    if not isinstance(roles, dict):
        raise ValueError('Switch roles must be a GUID-to-role object')
    specified = {}
    for node, role in roles.items():
        node = guid(node)
        if node not in switches or role not in ('core', 'spine', 'leaf'):
            raise ValueError('Role requires an observed switch GUID and core, spine or leaf: ' + node)
        if node in specified and specified[node] != role:
            raise ValueError('Conflicting roles for switch: ' + node)
        specified[node] = role
    snapshot['role_overrides'] = specified
    manual_layers = {node: {'leaf': 0, 'spine': 1, 'core': 2}[role] for node, role in specified.items()}
    chassis_of, units, chassis = _chassis(switches)
    def intra_chassis(a, b):
        same = a in chassis_of and chassis_of.get(a) == chassis_of.get(b)
        return same and not (a in specified and b in specified and specified[a] != specified[b])
    adj = {node: set() for node in switches}
    host_peers = defaultdict(set)
    external, host_links = [], []
    counts = Counter()
    excluded = 0
    for link in snapshot['links']:
        a, b = link['a']['node'], link['b']['node']
        if not link['reciprocal'] or link['conflict']:
            excluded += 1
            continue
        if link['id'] in management_links:
            counts['management'] += 1
            continue
        if a in switches and b in switches:
            if intra_chassis(a, b):
                counts['intra_chassis'] += 1
            else:
                counts['external_switch'] += 1
                adj[a].add(b); adj[b].add(a)
                external.append(link)
        else:
            for switch, peer in ((a, b), (b, a)):
                if switch in switches and nodes[peer]['kind'] == 'CA':
                    if nodes[peer].get('internal'):
                        counts['aggregation'] += 1
                    else:
                        counts['host'] += 1
                        host_peers[switch].add(peer)
                        host_links.append((switch, link))
    similar = _structural_peers(adj)
    # Sparse builds can have fewer host-facing switches than empty twins.
    # Replicated multi-host attachments can anchor that side without treating
    # one stray CA (or many adapters belonging to one host) as a Leaf vote.
    multi_host_twins = defaultdict(list)
    for node, neighbors in adj.items():
        hosts = {nodes[peer]['host'].casefold() for peer in host_peers[node]
                 if nodes[peer].get('host')}
        if (len(neighbors) >= 2 and len(hosts) >= 2
                and specified.get(node, 'leaf') == 'leaf'
                and not any(host_peers[peer] for peer in neighbors)):
            multi_host_twins[tuple(sorted(neighbors))].append(node)
    seeds, bases, support = set(), {}, {}
    for node in switches:
        if node in specified:
            if specified[node] == 'leaf':
                seeds.add(node)
                bases[node] = 'Manually specified Leaf role'
            continue
        peers = similar[node]
        votes = sum(bool(host_peers[peer]) for peer in peers)
        if len(peers) >= 2:
            access = votes >= 2 and votes * 2 > len(peers)
            if access and host_peers[node]:
                seeds.add(node)
                bases[node] = 'Host-facing structural-peer majority'
                support[node] = dict(votes=votes, total=len(peers), peers=sorted(peers))
            else:
                twins = multi_host_twins.get(tuple(sorted(adj[node])), [])
                if node in twins and len(twins) >= 2:
                    seeds.add(node)
                    bases[node] = 'Replicated multi-host attachment on exact switch-neighbor twins; sparse access anchor'
                    support[node] = dict(votes=len(twins), total=len(peers) + 1,
                                         peers=sorted(twins))
        elif host_peers[node]:
            seeds.add(node)
            bases[node] = 'Direct host attachment; no structural-peer reference'
    layers, anchors, parents = _access_distances(adj, seeds)
    alternatives = {}
    for members, distance in _distant_access_groups(adj, host_peers, layers, specified):
        for node in members:
            seeds.add(node)
            alternatives[node] = [0, distance]
            bases[node] = 'Distant terminal switch-peer cohort with ordinary CA attachment; inferred access side'
            support[node] = dict(votes=sum(bool(host_peers[peer]) for peer in members),
                                 total=len(members), peers=members)
    layers, anchors, parents = _access_distances(adj, seeds)
    for node in parents:
        bases[node] = 'Distance from inferred access layer through reciprocal external links'
    layers.update(manual_layers)
    for node in specified:
        bases[node] = 'Manually specified ' + specified[node] + ' role'
        anchors[node] = node
        parents.pop(node, None)
    # A single shortcut must not lower an otherwise consistent tier.
    for _ in range(3):
        updates = {}
        for node, peers in similar.items():
            if node in seeds or node in specified or len(peers) < 2:
                continue
            votes = Counter(layers[peer] for peer in peers if peer in layers)
            if not votes:
                continue
            layer, count = votes.most_common(1)[0]
            if count >= 2 and count * 2 > len(peers) and layers.get(node) != layer:
                if layer == 0 and not host_peers[node]:
                    alternatives[node] = sorted({0, layers[node]}) if node in layers else [0]
                    support[node] = dict(votes=count, total=len(peers), peers=sorted(peers))
                    continue
                updates[node] = layer
                bases[node] = 'Structural-peer layer majority overrides shortcut distance'
                support[node] = dict(votes=count, total=len(peers), peers=sorted(peers))
        if not updates:
            break
        layers.update(updates)
    # A partially connected, hostless access switch can be two hops from all
    # anchors. Distance alone must not promote it to Core. A strict subset of
    # several host-facing access neighborhoods is evidence for a partial Leaf;
    # equal neighborhoods remain ambiguous, and wider Core neighborhoods do
    # not qualify. Keep the original tier as an alternative, not design proof.
    partial_access = {}
    for node in switches:
        if node in specified or host_peers[node] or layers.get(node) != 2:
            continue
        neighbors = adj[node]
        if not neighbors or any(layers.get(peer) != 1 for peer in neighbors):
            continue
        comparable = [peer for peer in switches if layers.get(peer) == 0 and host_peers[peer]
                      and len(adj[peer] & neighbors) >= min(2, len(neighbors))]
        covering = [peer for peer in comparable if neighbors <= adj[peer]]
        if covering:
            alternatives[node] = [0, 2]
            support[node] = dict(votes=len(covering), total=len(comparable), peers=sorted(covering))
        references = [peer for peer in comparable if neighbors < adj[peer]]
        if len(neighbors) < 3 or len(references) < 2 or len(references) * 2 <= len(comparable):
            continue
        partial_access[node] = references
        alternatives[node] = [0, 2]
        bases[node] = 'Partial switch-neighbor subset of host-facing access majority; inferred Leaf, original upper-tier distance remains an alternative'
        support[node] = dict(votes=len(references), total=len(comparable), peers=sorted(references))
    for node, references in partial_access.items():
        layers[node] = 0
        # Parent/anchor now describe the reference inference, not the old BFS.
        anchors[node] = min(references)
        parents.pop(node, None)
    for node in switches:
        if node not in specified and layers.get(node) == 2 and 0 in alternatives.get(node, []):
            # An equally supported hostless Leaf/Core interpretation cannot
            # safely drive a Core row, uplink direction, or capacity warning.
            layers.pop(node)
            anchors.pop(node, None)
            parents.pop(node, None)
            bases[node] = 'Hostless switch fits access-neighbor evidence as well as an upper-tier distance; Leaf/Core role unresolved'
    # Apply accepted name hypotheses after structural inference. They fill
    # unresolved roles without changing established layers or manual roles.
    name_roles = snapshot.get('name_role_assumptions', {}) if name_roles is None else name_roles
    if not isinstance(name_roles, dict):
        raise ValueError('Name-role assumptions must be a GUID-to-role object')
    accepted_names, name_evidence = {}, {}
    for identity, role in name_roles.items():
        node = guid(identity)
        if (node not in switches or role not in ('leaf', 'spine', 'core')
                or _name_role_hint(switches[node]['description'], abbreviations=True) != role):
            raise ValueError('Name-role assumption requires an unambiguous matching switch name: ' + node)
        if node in specified or node in layers:
            continue
        accepted_names[node] = role
        name_evidence[node] = dict(description=switches[node]['description'],
            structural_layer=None, structural_alternatives=alternatives.get(node, []),
            structural_basis=bases.get(node, 'No reliable host anchor or structural-peer reference'))
        layers[node] = {'leaf': 0, 'spine': 1, 'core': 2}[role]
        bases[node] = 'Name-based ' + role.title() + ' hypothesis accepted by user; not a verified role'
        anchors.pop(node, None)
        parents.pop(node, None)
    if accepted_names or 'name_role_assumptions' in snapshot:
        snapshot['name_role_assumptions'] = accepted_names
    components, component_of = [], {}
    for root in sorted(switches):
        if root in component_of:
            continue
        identity = 'component-' + str(len(components) + 1)
        component_of[root] = identity
        members = [root]
        for node in members:
            for peer in sorted(adj[node]):
                if peer not in component_of:
                    component_of[peer] = identity
                    members.append(peer)
        observed_units = {units.get(node) for node in members}
        unit = next(iter(observed_units)) if len(observed_units) == 1 and None not in observed_units else None
        components.append(dict(id=identity, nodes=sorted(members), unit=unit,
            layers=[dict(layer=layer, count=count) for layer, count in
                    sorted(Counter(layers[n] for n in members if n in layers).items())],
            unresolved=sum(n not in layers for n in members),
            basis='Connected component of reciprocal external switch links; possible plane, not fabric identity'))
    records = [dict(node=node, chassis=chassis_of.get(node), unit=units.get(node),
        component=component_of[node], layer=layers.get(node),
        role='access' if layers.get(node) == 0 else 'tier-' + str(layers[node]) if node in layers else 'unknown',
        role_source='specified' if node in specified else 'name-inferred' if node in accepted_names else 'inferred' if node in layers or alternatives.get(node) else 'unknown',
        name_role_hint=_name_role_hint(switches[node]['description'], abbreviations=node in accepted_names),
        layer_alternatives=alternatives.get(node, []),
        host_adapters=len(host_peers[node]), external_neighbors=len(adj[node]), structural_peers=len(similar[node]),
        basis=bases.get(node, 'No reliable host anchor or structural-peer reference'),
        layer_support=support.get(node), anchor=anchors.get(node), distance_parent=parents.get(node))
        for node in sorted(switches)]
    for record in records:
        if record['node'] in name_evidence:
            record['name_role_evidence'] = name_evidence[record['node']]
    findings = []
    for link in external:
        a, b = link['a']['node'], link['b']['node']
        if a not in layers or b not in layers:
            continue
        distance = abs(layers[a] - layers[b])
        if distance != 1:
            findings.append(dict(category='inferred', severity='warning', status='layer-link-outlier',
                nodes=[a, b], observed=[link],
                message='Connection joins equal or nonadjacent inferred layers; verify whether this wiring is intended',
                topology_evidence=dict(layers=[layers[a], layers[b]],
                    basis='Access anchors and structural-peer layer voting; lateral/bypass designs may be intentional')))
    for node, link in host_links:
        if layers.get(node, 0) > 0:
            findings.append(dict(category='inferred', severity='warning', status='host-on-upper-tier',
                nodes=[node], observed=[link], message='Host connects to an inferred upper tier; verify attachment',
                topology_evidence=dict(layer=layers[node], layer_support=support.get(node))))
    # References predict peer identities only, never a missing cable or an exact port.
    gaps = defaultdict(list)
    for node, peers in similar.items():
        peers = {peer for peer in peers if layers.get(peer) == layers.get(node) and node in layers}
        if len(peers) < 2:
            continue
        votes = Counter(target for peer in peers for target in adj[peer])
        for target, count in votes.items():
            if target == node or target in adj[node] or count < 2 or count * 2 <= len(peers):
                continue
            if target not in layers or abs(layers[target] - layers[node]) != 1:
                continue
            gaps[tuple(sorted((node, target)))].append(dict(node=node, peer=target, votes=count,
                total=len(peers), reference_nodes=sorted(peers)))
    for pair, evidence in sorted(gaps.items()):
        findings.append(dict(category='inferred', severity='warning', status='unobserved-peer-pattern',
            nodes=list(pair), message='Peer-majority connection is not observed; incomplete build or scan, not a confirmed missing cable',
            topology_evidence=dict(support=evidence, ports='Unknown; no port assignment inferred')))
    multiplicity = Counter(tuple(sorted((l['a']['node'], l['b']['node']))) for l in external)
    deficits = defaultdict(list)
    for node, peers in similar.items():
        peers = {p for p in peers if p in layers and layers[p] == layers.get(node)}
        if len(peers) < 2:
            continue
        for target in adj[node]:
            if node not in layers or target not in layers or abs(layers[node] - layers[target]) != 1:
                continue
            pair = tuple(sorted((node, target)))
            votes = Counter(multiplicity[tuple(sorted((peer, target)))] for peer in peers)
            reference, count = votes.most_common(1)[0]
            if reference > multiplicity[pair] and count >= 2 and count * 2 > len(peers):
                deficits[pair].append(dict(node=node, observed=multiplicity[pair], reference=reference,
                    votes=count, total=len(peers), reference_nodes=sorted(peers)))
    for pair, evidence in sorted(deficits.items()):
        findings.append(dict(category='inferred', severity='warning', status='parallel-link-deficit',
            nodes=list(pair), message='Fewer parallel links than structural-peer majority; possible incomplete wiring or scan',
            topology_evidence=dict(support=evidence, ports='Unknown; no missing port assignment inferred')))
    # Repeated modules offer a port-level reference without a design file.
    module_ports = defaultdict(list)
    for link in external:
        for left, right in ((link['a'], link['b']), (link['b'], link['a'])):
            a, b = left['node'], right['node']
            if a in chassis_of and b in chassis_of:
                module_ports[(chassis_of[a], left['port'])].append(
                    (a, (chassis_of[b], right['port']), link))
    port_outliers = {}
    for (chassis_id, port), members in module_ports.items():
        if len({node for node, _, _ in members}) != len(members):
            continue
        votes = Counter(peer for _, peer, _ in members)
        reference, count = votes.most_common(1)[0]
        if count < 2 or count * 2 <= len(members):
            continue
        for node, peer, link in members:
            if peer == reference:
                continue
            outlier = port_outliers.setdefault(link['id'], dict(category='inferred', severity='warning',
                status='module-port-pattern-outlier', nodes=[link['a']['node'], link['b']['node']],
                observed=[link], message='Spine/Leaf port mapping differs across repeated chassis modules; suspected wiring outlier',
                topology_evidence=dict(support=[])))
            outlier['topology_evidence']['support'].append(dict(node=node, port=port,
                reference_chassis=reference[0], reference_peer_port=reference[1], votes=count,
                total=len(members), reference_nodes=sorted(n for n, p, _ in members if p == reference)))
    findings += list(port_outliers.values())
    # Assess Leaf, and Spine when a higher tier is observed in its component.
    # Width * reported lane rate is only a relative signalling-capacity index,
    # never an assertion of payload throughput.
    component_layers = defaultdict(set)
    for node, layer in layers.items():
        component_layers[component_of[node]].add(layer)
    has_upper = {node: any(value > layers[node] for value in component_layers[component_of[node]])
                 for node in switches if node in layers}
    capacity_nodes = [node for node in switches if layers.get(node) == 0 or
                      layers.get(node) == 1 and has_upper.get(node)]
    by_node = {node: defaultdict(set) for node in capacity_nodes}
    active_rates = {node: defaultdict(dict) for node in capacity_nodes}
    def relative_rate(link):
        samples = {(r.get('width'), r.get('reported_rate_gbps')) for r in link['observations']}
        if len(samples) != 1:
            return None
        width, rate = next(iter(samples))
        if width is None or rate is None or isinstance(width, bool) or isinstance(rate, bool):
            return None
        try:
            value = float(width) * float(rate)
            return value if width > 0 and rate > 0 and math.isfinite(value) else None
        except (ValueError, TypeError, OverflowError):
            return None
    for link in snapshot['links']:
        for local, remote in ((link['a'], link['b']), (link['b'], link['a'])):
            node, peer = local['node'], remote['node']
            if node not in by_node:
                continue
            if link['id'] in management_links:
                category = 'management'
            elif intra_chassis(node, peer) or nodes[peer].get('internal'):
                category = 'internal'
            elif nodes[peer]['kind'] == 'CA' or peer in layers and layers[peer] < layers[node]:
                category = 'downlink'
            elif peer in layers and layers[peer] > layers[node]:
                category = 'uplink'
            else:
                category = 'unclassified'
            by_node[node][category].add(local['port'])
            if link_ready(link):
                by_node[node]['active_' + category].add(local['port'])
                active_rates[node][category][local['port']] = relative_rate(link)
    capacity = []
    for node in sorted(capacity_nodes):
        ports, rates = by_node[node], active_rates[node]
        up, down = len(ports['active_uplink']), len(ports['active_downlink'])
        rate_values = list(rates['uplink'].values()) + list(rates['downlink'].values())
        rates_complete = bool(up and down and all(value is not None for value in rate_values))
        ratio = None
        if rates_complete:
            numerator, denominator = sum(rates['downlink'].values()), sum(rates['uplink'].values())
            if math.isfinite(numerator) and math.isfinite(denominator) and denominator > 0:
                ratio = numerator / denominator
                if not math.isfinite(ratio):
                    ratio = None
            rates_complete = ratio is not None
        upper_reference = has_upper.get(node, False) or bool(ports['uplink'])
        status, risk = 'unknown', 'unknown'
        if upper_reference:
            if down and not up:
                status, risk = 'no-active-uplink', 'high'
            elif ratio is not None:
                status, risk = ('potential-oversubscription', 'high') if ratio > 1 + 1e-12 else ('within-reported-capacity', 'none')
            elif down > up:
                status, risk = 'downlink-port-excess', 'review'
            elif up:
                status, risk = 'rates-unknown', 'unknown'
        entry = dict(node=node, role='leaf' if layers[node] == 0 else 'spine',
            uplink_ports=len(ports['uplink']), downlink_ports=len(ports['downlink']),
            active_uplink_ports=up, active_downlink_ports=down, internal_ports=len(ports['internal']),
            unclassified_ports=len(ports['unclassified']), active_port_ratio=down / up if up else None,
            reported_capacity_ratio=ratio, rates_complete=rates_complete, status=status, risk_level=risk,
            basis='Distinct ports and reciprocal conflict-free links reporting logical Active and physical LinkUp. Capacity ratio compares sums of width * reported rate; not measured payload throughput or congestion.')
        capacity.append(entry)
        if ports['management']:
            entry['management_ports'] = len(ports['management'])
            entry['basis'] += ' Dedicated FNM management ports are excluded from data up/down sums.'
        if risk in ('high', 'review'):
            message = ('Potential capacity bottleneck: reported downlink capacity exceeds uplinks; not measured congestion'
                       if status == 'potential-oversubscription' else
                       'No verified ready (Active / LinkUp) uplink for an observed higher tier; potential isolation or capacity loss'
                       if status == 'no-active-uplink' else
                       'More ready (Active / LinkUp) downlink ports than uplinks; rates are incomplete, so capacity risk is unconfirmed')
            findings.append(dict(category='inferred', severity='error' if risk == 'high' else 'warning',
                risk_level=risk, status=status, nodes=[node], message=message, topology_evidence=entry))
    findings += _host_neighborhoods(snapshot, nodes)
    topology = dict(method='Observed external adjacency, host anchors and structural-peer voting',
        assumptions=['Structured U-unit prefixes suggest chassis membership, not verified physical inventory',
                     'Similar switches may share a peer pattern; irregular designs can produce outliers',
                     'Layers are hypotheses; one-sided/conflicting links do not establish hierarchy',
                     'A hostless Leaf and an upper switch can be structurally indistinguishable; alternatives require role review',
                     'Non-Active reciprocal connections remain structural evidence; unobserved is not absent'],
        chassis=chassis, switches=records, components=components, link_counts=dict(counts), capacity=capacity,
        excluded_links=excluded, unresolved_switches=sum(node not in layers for node in switches),
        findings=findings)
    if accepted_names:
        topology['method'] += '; user-accepted name hypotheses fill unresolved roles'
        topology['assumptions'].append('Accepted switch-name roles remain unverified hypotheses; original structural uncertainty is retained')
    if management_links:
        topology['management_links'] = sorted(management_links)
        topology['management_evidence'] = management_links
        topology['management_basis'] = 'Reported external FNM labels or the verified Q3400_RA port-145 reference; evidence basis is retained per link. Excluded from data hierarchy, host patterns and data-port capacity; raw observations remain available.'
    snapshot['topology'] = topology
    return topology
