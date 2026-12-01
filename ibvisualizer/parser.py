"""Parse node-by-node iblinkinfo without discarding unknown input."""
import re
from collections import Counter, defaultdict
from datetime import datetime
from .states import state_code, state_ready

HEADER = re.compile(r'^(CA|Switch|Router):\s*(.*):\s*$')
GUID = re.compile(r'^(0x[0-9a-fA-F]+)\s+(.+)$')
ROW = re.compile(
    r'^\s*(?:(0x[0-9a-fA-F]+)\s+)?(\d+)\s+([A-Za-z0-9_./-]+)\[([^]]*)\]'
    r'\s*==\(\s*(.*?)\s*\)==>\s*(?:(\d+)\s+)?([A-Za-z0-9_./-]*)\[([^]]*)\]'
    r'\s*"([^"]*)"\s*\((.*?)\)\s*$')
HOST = re.compile(r'^(.*?)\s+(HCA-\d+|mlx\d+_\d+|rdma_\d+)$', re.I)


def normalize_hosts(snapshot):
    """Group explicit adapter names only when the host name is unambiguous."""
    candidates = defaultdict(list)
    for node in snapshot['nodes']:
        match = HOST.match(node['description']) if node['kind'] == 'CA' else None
        node['host'], node['adapter'] = match.groups() if match else (None, None)
        node['host_candidate'] = node['host']
        node['host_ambiguous'] = False
        if node['host']:
            candidates[node['host'].casefold()].append(node)
    for host, nodes in candidates.items():
        slots = Counter(n['adapter'].casefold() for n in nodes)
        if host not in ('localhost', 'localhost.localdomain', 'unknown', '(none)') and max(slots.values()) == 1:
            continue
        for node in nodes:
            node['host'] = None
            node['host_ambiguous'] = True
        finding = dict(category='identity', severity='warning', status='ambiguous-host',
                       host_candidate=nodes[0]['host_candidate'],
                       nodes=sorted(n['id'] for n in nodes),
                       message='Ambiguous host name; adapters kept separate by GUID')
        if finding not in snapshot['issues']:
            snapshot['issues'].append(finding)
        snapshot['coverage'] = 'partial'
    return snapshot

def guid(value):
    return "0x" + format(int(value, 16), "016x")


def port_id(value):
    return int(value) if value.isdigit() else value


def port_sort_key(value):
    return (0, value) if isinstance(value, int) else (1, str(value))


def slot_sort_key(value):
    return value[0], port_sort_key(value[1])


def fabric_management_evidence(link, nodes):
    """Classify explicit FNM labels or the verified Q3400_RA port-145 map.

    The numeric reference was checked against ibdiagnet PortLabels (all units)
    and active MlnxExtPortInfo IsFNMPort records. It is a model reference, not
    a label supplied by a numeric-only scan. Never classify by peer hostname,
    port count, or a generic out-of-range-port assumption.
    """
    for end in (link['a'], link['b']):
        node, port = nodes[end['node']], end['port']
        if node['kind'] != 'Switch':
            continue
        if isinstance(port, str) and re.fullmatch(r'FNM\d+(?:pl\d+)?', port):
            return dict(node=end['node'], port=port, label=port, basis='reported-fnm-label')
        if port == 145 and re.search(r':Q3400[_-]RA(?:/[Uu]\d+)?$', node['description'], re.I):
            return dict(node=end['node'], port=port, label='FNM1', basis='Q3400_RA-model-reference',
                        reference='Port 145 -> FNM1; verified against ibdiagnet PortLabels and active IsFNMPort evidence. Original numeric source ID is retained.')
    return None


def is_fabric_management_link(link, nodes):
    return fabric_management_evidence(link, nodes) is not None


def _port_contexts(nodes, records, lids):
    """Separate repeated named CA labels by observed peer unit, not by cable.

    ibdiagnet may print one CA label for several unit records. Only distinct
    U units of the same structured switch qualify; other multiple peers still
    conflict. No numeric IB port or physical-panel mapping is invented.
    """
    candidates = defaultdict(set)
    for record in records:
        peers = lids.get(record['remote_lid'], set())
        if len(peers) != 1 or record['remote_port'] is None:
            continue
        local, peer = record['node'], next(iter(peers))
        if nodes[local]['kind'] == 'CA' and isinstance(record['port'], str) and nodes[peer]['kind'] == 'Switch':
            candidates[(local, record['port'])].add(peer)
        if nodes[local]['kind'] == 'Switch' and nodes[peer]['kind'] == 'CA' and isinstance(record['remote_port'], str):
            candidates[(peer, record['remote_port'])].add(local)
    contexts = {}
    for endpoint, peers in candidates.items():
        if len(peers) < 2:
            continue
        units = [re.fullmatch(r'(.+:[^/]+)/([Uu]\d+)', nodes[peer]['description']) for peer in peers]
        if (all(units) and len({m[1] for m in units}) == 1
                and len({m[2].upper() for m in units}) == len(peers)):
            contexts[endpoint] = peers
    for record in records:
        peers = lids.get(record['remote_lid'], set())
        if len(peers) != 1:
            continue
        peer = next(iter(peers))
        if peer in contexts.get((record['node'], record['port']), set()):
            record['port_context'] = peer
        if record['node'] in contexts.get((peer, record['remote_port']), set()):
            record['remote_port_context'] = record['node']


def parse(text, source="input"):
    nodes, records, issues = {}, [], []
    comments, metadata = [], defaultdict(list)
    header = None
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        if line.lstrip().startswith('#'):
            comments.append(dict(line=number, raw=line))
            field = re.match(r'^#\s*(Running timestamp|File created at|File closed at|Running version|Running command)\s*:\s*(.*?)\s*$', line)
            if field:
                metadata[field[1]].append(field[2])
            continue
        match = HEADER.match(line)
        if match:
            kind, description = match.groups()
            identity = None
            g = GUID.match(description)
            if g:
                identity, description = guid(g[1]), g[2]
            header = (kind, description, identity)
            if identity:
                nodes.setdefault(identity, dict(id=identity, kind=kind,
                    description=description, lids=[], host=None, adapter=None))
            continue
        match = ROW.match(line)
        if not match or not header:
            issues.append(dict(severity="warning", category="parse",
                message="Unrecognized input line", line=number, raw=line))
            continue
        local_guid, lid, port, label, body, rl, rp, rlabel, remote, note = match.groups()
        kind, description, identity = header
        identity = guid(local_guid) if local_guid else identity
        if not identity:
            issues.append(dict(severity="warning", category="parse",
                message="Local GUID unavailable", line=number, raw=line))
            continue
        node = nodes.setdefault(identity, dict(id=identity, kind=kind,
            description=description, lids=[], host=None, adapter=None))
        if int(lid) not in node["lids"]:
            node["lids"].append(int(lid))
        host = HOST.match(description) if kind == "CA" else None
        if host:
            node["host"], node["adapter"] = host.groups()
        width = re.search(r'(\d+)X', body)
        rate = re.search(r'([\d.]+)\s*Gbps', body)
        # Fixed-width ibdiagnet output may print "GbpsInitialize" without
        # whitespace. Parse states after the rate unit, retaining the raw line.
        state_text = body[rate.end():] if rate else re.sub(r'^\s*\d+X\s*', '', body)
        # Preserve state names, including spaces and rdma-core's unknown ?(n)
        # spelling. These are source fields, not a fixed vocabulary to coerce.
        states = re.fullmatch(r'\s*([^/]+?)\s*/\s*([^/]+?)\s*', state_text)
        records.append(dict(node=identity, lid=int(lid), port=port_id(port),
            label=label.strip(), state=states[1] if states else "Unknown",
            physical_state=states[2] if states else "Unknown",
            width=int(width[1]) if width else None,
            reported_rate_gbps=float(rate[1]) if rate else None,
            remote_lid=int(rl) if rl else None,
            remote_port=port_id(rp) if rp else None,
            remote_description=remote, remote_label=rlabel.strip(),
            annotation=note.strip(), line=number, raw=line))
    if not records:
        raise ValueError("No supported iblinkinfo port records found")
    lids = {}
    for node in nodes.values():
        for lid in node["lids"]:
            lids.setdefault(lid, set()).add(node["id"])
        node["internal"] = "Aggregation Node" in node["description"]
    _port_contexts(nodes, records, lids)
    links, ports, peers = {}, {}, {}
    def endpoint(node, port, context=''):
        return node, port, context
    def endpoint_sort(value):
        node, port, context = value
        return node, port_sort_key(port), context
    def endpoint_dict(value):
        result = dict(node=value[0], port=value[1])
        if value[2]:
            result['port_context'] = value[2]
        return result
    def issue(message, record):
        item = dict(severity="warning", category="integrity",
            message=message, node=record["node"], port=record["port"],
            line=record["line"])
        if record.get('port_context'):
            item['port_context'] = record['port_context']
        issues.append(item)
    for record in records:
        local = endpoint(record['node'], record['port'], record.get('port_context', ''))
        if local in ports and any(ports[local][k] != record[k] for k in
                ("state", "physical_state", "remote_lid", "remote_port")):
            issue("Conflicting observations for one local port", record)
        ports[local] = record
        candidates = lids.get(record["remote_lid"], set())
        if record["remote_port"] is None:
            if record["state"] == "Active":
                issue("Active port has no reported peer", record)
            continue
        if len(candidates) != 1:
            issue("Peer LID unresolved or ambiguous; link not verified", record)
            continue
        peer = endpoint(next(iter(candidates)), record['remote_port'], record.get('remote_port_context', ''))
        peers.setdefault(local, set()).add(peer)
        key = tuple(sorted((local, peer), key=endpoint_sort))
        link = links.setdefault(key, dict(
            a=endpoint_dict(key[0]), b=endpoint_dict(key[1]), observations=[]))
        link["observations"].append(record)
    for key, link in links.items():
        ends = set(key)
        link["reciprocal"] = ends == {endpoint(r['node'], r['port'], r.get('port_context', ''))
                                     for r in link["observations"]}
        if not link["reciprocal"]:
            issue("Only one endpoint confirms this connection", link["observations"][0])
        link["active"] = all(state_code(r["state"]) == "active"
                             for r in link["observations"])
        link['state_ready'] = state_ready(link['observations'])
        link["conflict"] = any(len(peers.get(e, set())) > 1 for e in key)
        if link["reciprocal"]:
            for e, other in ((key[0], key[1]), (key[1], key[0])):
                if peers.get(e) != {other}:
                    link["conflict"] = True
        if link["conflict"]:
            issue("One port is associated with conflicting peers",
                  link["observations"][0])
        observed = {(r["width"], r["reported_rate_gbps"])
                    for r in link["observations"]}
        if len(observed) > 1:
            issue("Link ends report different width/rate", link["observations"][0])
        link['id'] = '|'.join(str(e[0]) + ':' + str(e[1]) + ('@' + e[2] if e[2] else '') for e in key)
    for local, record in ports.items():
        for peer in peers.get(local, set()):
            if peer in ports and local not in peers.get(peer, set()):
                issue("Peer does not confirm this connection", record)
    snapshot = dict(schema_version=1, source=source,
        coverage="partial" if issues else "observed-fabric",
        nodes=list(nodes.values()), ports=list(ports.values()),
        links=list(links.values()), issues=issues)
    current_records = {id(r) for r in ports.values()}
    superseded = [r for r in records if id(r) not in current_records]
    if superseded:
        snapshot['extra_observations'] = superseded
    if comments:
        snapshot['source_comments'] = comments
    if metadata:
        snapshot['source_metadata'] = dict(metadata)
        stamps = set(metadata.get('Running timestamp', []))
        if len(stamps) == 1:
            stamp = next(iter(stamps))
            if re.fullmatch(r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d UTC \+0000', stamp):
                try:
                    snapshot['collected_at'] = datetime.strptime(stamp, '%Y-%m-%d %H:%M:%S UTC %z').isoformat()
                except ValueError:
                    pass
    return normalize_hosts(snapshot)
