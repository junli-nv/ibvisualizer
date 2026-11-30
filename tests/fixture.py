"""Synthetic GUIDs and hosts only; no field data."""
def fabric(swapped=False, count=3):
    nodes, edges = {}, []
    for i in (1, 2):
        nodes[i] = ("Switch", "Leaf-" + str(i), [])
    for h in range(1, count + 1):
        for card in (1, 2):
            node = h * 16 + card
            nodes[node] = ("CA", "demo-%02d HCA-%d" % (h, card), [])
            switch = 3-card if swapped and h == count else card
            edges.append(((node, 1), (switch, h)))
    for a, b in edges:
        nodes[a[0]][2].append((a[1], b))
        nodes[b[0]][2].append((b[1], a))
    lines = []
    for node, (kind, desc, ports) in nodes.items():
        prefix = "0x%016x " % node
        lines.append(kind + ": " + (prefix if kind == "Switch" else "") + desc + ":")
        for port, (peer, peer_port) in ports:
            lines.append(("  " + (prefix if kind == "CA" else "") +
                '%d %d[ ] ==( 4X 106.25 Gbps Active/ LinkUp)==> %d %d[ ] "%s" ( )')
                % (node, port, peer, peer_port, nodes[peer][1]))
        if kind == "Switch":
            lines.append(' %d 64[ ] ==( Down/ Polling)==> [ ] "" ( )' % node)
    return "\n".join(lines) + "\n"
