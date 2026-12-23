"""Visualize one saved iblinkinfo scan as an offline HTML report."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from .parser import parse
from .checks import consistency, operational
from .input import read_input
from .topology import infer, name_role_candidates


def review_name_roles(snapshot, topology):
    candidates = name_role_candidates(snapshot)
    if not candidates:
        return topology
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print('Name-based role candidates for {} unresolved switch GUIDs were not applied. '
              'Run in an interactive terminal to review them; unresolved roles are retained.'.format(len(candidates)))
        return topology
    descriptions = {node['id']: node['description'] for node in snapshot['nodes']}
    print('Names suggest the following role hypotheses for {} unresolved switch GUIDs:'.format(len(candidates)))
    for node, role in sorted(candidates.items()):
        print('  {} <- {} ({})'.format(role.title(), descriptions[node], node))
    print('These are name-based assumptions, not verified roles. '
          'Only unresolved roles will be filled; observed connections and explicit roles are preserved. '
          'Layer-dependent checks use accepted hypotheses.')
    try:
        answer = input('Accept these name-based role hypotheses? [y/N]: ').strip().casefold()
    except EOFError:
        answer = ''
    if answer not in ('y', 'yes'):
        print('Name-based hypotheses declined; unresolved roles are retained.')
        return topology
    result = infer(snapshot, name_roles=candidates)
    print('Accepted name-based hypotheses; the report labels them as unverified name inference.')
    return result

def parser():
    p = argparse.ArgumentParser(description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter, epilog="""Examples
  # Read a saved scan; open the generated HTML manually.
  ibvisualizer-cli --input iblinkinfo.txt.gz --html topology.html
  # Correct inferred switch layers using your role file.
  ibvisualizer-cli --input iblinkinfo.txt.gz --html roles-report.html --roles switch-roles.json

Role file example: 2 Core, 3 Spine, 5 Leaf (switch-roles.json)
  {
    "roles": {
      "0x0000000000000101": "core",
      "0x0000000000000102": "core",
      "0x0000000000000201": "spine",
      "0x0000000000000202": "spine",
      "0x0000000000000203": "spine",
      "0x0000000000000301": "leaf",
      "0x0000000000000302": "leaf",
      "0x0000000000000303": "leaf",
      "0x0000000000000304": "leaf",
      "0x0000000000000305": "leaf"
    }
  }
  Replace the example keys with actual switch GUIDs from the report's
  View source port records -> Device / GUID column. For a multi-unit switch,
  assign each unit GUID. Omitted switches keep automatic inference.
  Runnable input: examples/layered-demo.txt
  Matching roles: examples/switch-roles.json (JSON only, not INI).

This program reads local files only. It does not collect from the fabric,
or open a browser automatically. Existing --html output is replaced after
analysis. Input and role files cannot be used as output.
When connection evidence leaves switch roles unresolved, an interactive
terminal offers matching LF/LEAF, SP/SPINE and CORE name hypotheses.
The default answer is No. Non-interactive runs retain unresolved roles.""")
    p.add_argument("--input", type=Path, required=True, metavar="FILE",
                   help="saved iblinkinfo text, plain or compressed (gzip/bzip2/xz/ZIP/tar)")
    p.add_argument("--html", type=Path, required=True, metavar="REPORT",
                   help="output HTML report (replaces existing file); open it manually in a browser")
    p.add_argument("--roles", type=Path, metavar="FILE",
                   help="optional switch-role JSON file; format and GUID instructions below")
    return p

def main(argv=None):
    args = parser().parse_args(argv)
    try:
        for option, source_path in (('--input', args.input), ('--roles', args.roles)):
            if source_path is not None and (args.html.resolve() == source_path.resolve() or
                    args.html.exists() and source_path.exists() and args.html.samefile(source_path)):
                raise ValueError('--html must not overwrite ' + option + ': ' + str(source_path))
        text, source = read_input(args.input)
        if text.lstrip().startswith('{'):
            raise ValueError("--input requires iblinkinfo text; JSON files are only used by --roles")
        snapshot = parse(text, source)
        snapshot.setdefault('collected_at', None)
        snapshot['imported_at'] = datetime.now(timezone.utc).isoformat()
        snapshot["checks"] = consistency(snapshot) + operational(snapshot)
        roles = None
        if args.roles:
            role_file = json.loads(args.roles.read_text(encoding="utf-8"))
            if not isinstance(role_file, dict) or not isinstance(role_file.get('roles'), dict):
                raise ValueError('--roles requires a JSON object with a roles object')
            roles = role_file['roles']
        topology = infer(snapshot, roles)
        topology = review_name_roles(snapshot, topology)
        snapshot['checks'] += topology['findings']
        from .render import render
        args.html.write_text(render(snapshot), encoding="utf-8")
        print("IBVisualizer: {} nodes, {} links, {} ports; coverage={}".format(
            len(snapshot["nodes"]), len(snapshot["links"]), len(snapshot["ports"]),
            snapshot["coverage"]))
        print("{} collection issues; {} check findings".format(
            len(snapshot["issues"]), len(snapshot["checks"])))
        coverage = snapshot['check_coverage']
        print('Peer-pattern coverage: {checked_hosts}/{recognized_hosts} recognized hosts checked; '
              '{ungrouped_adapters} ungrouped adapters ({ambiguous_adapters} ambiguous)'.format(**coverage))
        print('Port states: ' + ', '.join('{}={}'.format(state, count) for state, count in
              sorted(Counter(p['state'] for p in snapshot['ports']).items())))
        print('Inferred hierarchy: {} chassis candidates; {} external switch components; '
              '{} unresolved switches'.format(len(topology['chassis']), len(topology['components']),
                                              topology['unresolved_switches']))
        for component in topology['components']:
            print('  {}{}: {}'.format(component['id'], ' / ' + component['unit'] if component['unit'] else '',
                ', '.join('L{}={}'.format(tier['layer'], tier['count']) for tier in component['layers'])
                or 'No inferred layers'))
        for item in snapshot["issues"] + snapshot["checks"]:
            context = item.get("host", item.get("node", ' <-> '.join(item.get('nodes', []))))
            print("[{} / {}] {} {}".format(item["category"], item["severity"],
                context, item["message"]).strip())
        return 1 if snapshot["issues"] or snapshot["checks"] else 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print("ibvisualizer: " + str(exc), file=sys.stderr)
        return 2
