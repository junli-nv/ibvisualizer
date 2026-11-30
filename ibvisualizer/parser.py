"""Parse node-by-node iblinkinfo without discarding unknown input."""
import re
from collections import Counter, defaultdict

HEADER = re.compile(r'^(CA|Switch|Router):\s*(.*):\s*$')
GUID = re.compile(r'^(0x[0-9a-fA-F]+)\s+(.+)$')
ROW = re.compile(
    r'^\s*(?:(0x[0-9a-fA-F]+)\s+)?(\d+)\s+(\d+)\[([^]]*)\]'
    r'\s*==\(\s*(.*?)\s*\)==>\s*(?:(\d+)\s+)?(\d*)\[([^]]*)\]'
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

def parse(text, source="input"):
    nodes, records, issues = {}, [], []
    header = None
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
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
        states = re.search(r'(\w+)\s*/\s*(\w+)\s*$', body)
        width = re.search(r'(\d+)X', body)
        rate = re.search(r'([\d.]+)\s*Gbps', body)
        records.append(dict(node=identity, lid=int(lid), port=int(port),
            label=label.strip(), state=states[1] if states else "Unknown",
            physical_state=states[2] if states else "Unknown",
            width=int(width[1]) if width else None,
            reported_rate_gbps=float(rate[1]) if rate else None,
            remote_lid=int(rl) if rl else None,
            remote_port=int(rp) if rp else None,
            remote_description=remote, remote_label=rlabel.strip(),
            annotation=note.strip(), line=number, raw=line))
    if not records:
        raise ValueError("No supported iblinkinfo port records found")
    lids = {}
    for node in nodes.values():
        for lid in node["lids"]:
            lids.setdefault(lid, set()).add(node["id"])
        node["internal"] = "Aggregation Node" in node["description"]
    links, ports, peers = {}, {}, {}
    def issue(message, record):
        issues.append(dict(severity="warning", category="integrity",
            message=message, node=record["node"], port=record["port"],
            line=record["line"]))
    for record in records:
        endpoint = (record["node"], record["port"])
        if endpoint in ports and any(ports[endpoint][k] != record[k] for k in
                ("state", "remote_lid", "remote_port")):
            issue("Conflicting observations for one local port", record)
        ports[endpoint] = record
        candidates = lids.get(record["remote_lid"], set())
        if record["remote_port"] is None:
            if record["state"] == "Active":
                issue("Active port has no reported peer", record)
            continue
        if len(candidates) != 1:
            issue("Peer LID unresolved or ambiguous; link not verified", record)
            continue
        peer = (next(iter(candidates)), record["remote_port"])
        peers.setdefault(endpoint, set()).add(peer)
        key = tuple(sorted((endpoint, peer)))
        link = links.setdefault(key, dict(
            a=dict(node=key[0][0], port=key[0][1]),
            b=dict(node=key[1][0], port=key[1][1]), observations=[]))
        link["observations"].append(record)
    for key, link in links.items():
        ends = set(key)
        link["reciprocal"] = ends == {(r["node"], r["port"])
                                     for r in link["observations"]}
        if not link["reciprocal"]:
            issue("Only one endpoint confirms this connection", link["observations"][0])
        link["active"] = all(r["state"] == "Active"
                             for r in link["observations"])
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
        link["id"] = "|".join(str(e[0]) + ":" + str(e[1]) for e in key)
    for endpoint, record in ports.items():
        for peer in peers.get(endpoint, set()):
            if peer in ports and endpoint not in peers.get(peer, set()):
                issue("Peer does not confirm this connection", record)
    return normalize_hosts(dict(schema_version=1, source=source,
        coverage="partial" if issues else "observed-fabric",
        nodes=list(nodes.values()), ports=list(ports.values()),
        links=list(links.values()), issues=issues))
