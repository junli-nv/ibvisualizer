"""Read-only IB discovery and offline topology reports."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
from .parser import parse
from .checks import compare, consistency, intent

def parser():
    p = argparse.ArgumentParser(description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter, epilog="""Examples
  # Collect once on a fabric-connected host and open the HTML in a browser.
  ibvisualizer-cli --html topology.html --json snapshot.json
  # Visualize saved iblinkinfo output without accessing the fabric.
  ibvisualizer-cli --input links.txt --html topology.html
  # Check a reviewed wiring plan; keep historical changes separate.
  ibvisualizer-cli --input links.txt --expected wiring.json --baseline yesterday.json --html checked.html
  # Export observed active links as a DRAFT plan; review before approving.
  ibvisualizer-cli --input links.txt --write-expected draft.json""")
    p.add_argument("--input", type=Path, help="saved iblinkinfo text or snapshot JSON")
    p.add_argument("--html", type=Path, help="self-contained interactive HTML")
    p.add_argument("--json", type=Path, help="normalized snapshot with checks")
    p.add_argument("--expected", type=Path, help="reviewed GUID/port wiring plan JSON")
    p.add_argument("--baseline", type=Path, help="earlier snapshot JSON")
    p.add_argument("--write-expected", type=Path, help="export DRAFT plan, not approval")
    p.add_argument("--ca", help="local CA used for discovery")
    p.add_argument("--port", type=int, help="local CA port used for discovery")
    p.add_argument("--timeout", type=float, default=30, help="discovery timeout seconds")
    p.add_argument("-x", "--debug", action="store_true", help="diagnostics on stderr")
    return p

def main(argv=None):
    args = parser().parse_args(argv)
    try:
        import math
        if not math.isfinite(args.timeout) or args.timeout <= 0:
            raise ValueError("--timeout must be finite and positive")
        if args.port is not None and args.port < 1:
            raise ValueError("--port must be positive")
        if args.input and (args.ca or args.port):
            raise ValueError("--ca/--port apply only to live collection")
        outputs = [p for p in (args.html, args.json, args.write_expected) if p]
        if len({p.resolve() for p in outputs}) != len(outputs):
            raise ValueError("Output paths must be distinct")
        for path in outputs:
            if path.exists():
                raise ValueError("Refusing to overwrite: " + str(path))
        if args.input:
            text = args.input.read_text()
            source = str(args.input)
        else:
            command = ["iblinkinfo"]
            if args.ca:
                command += ["-C", args.ca]
            if args.port:
                command += ["-P", str(args.port)]
            if args.debug:
                print("Running: " + repr(command), file=sys.stderr)
            result = subprocess.run(command, text=True, capture_output=True,
                                    timeout=args.timeout)
            if result.returncode:
                raise ValueError("iblinkinfo failed: " + result.stderr.strip())
            if result.stderr.strip():
                print(result.stderr, file=sys.stderr)
                raise ValueError("Discovery emitted diagnostics; save and inspect raw output")
            text, source = result.stdout, " ".join(command)
        snapshot = json.loads(text) if text.lstrip().startswith("{") else parse(text, source)
        if snapshot.get("schema_version") != 1:
            raise ValueError("Unsupported snapshot version")
        if not all(isinstance(snapshot.get(k), list) for k in ("nodes", "ports", "links", "issues")):
            raise ValueError("Invalid snapshot structure")
        now = datetime.now(timezone.utc).isoformat()
        snapshot.setdefault("collected_at", None if args.input else now)
        if args.input:
            snapshot["imported_at"] = now
        snapshot["checks"] = consistency(snapshot)
        for path, baseline in ((args.expected, False), (args.baseline, True)):
            if path:
                reference = json.loads(path.read_text())
                if not baseline and reference.get("status") == "draft-review-required":
                    raise ValueError("Review the draft plan and set status=approved before --expected")
                snapshot["checks"] += compare(snapshot, reference, baseline)
        if args.html:
            from .render import render
            args.html.write_text(render(snapshot))
        if args.json:
            args.json.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n")
        if args.write_expected:
            draft = intent(snapshot)
            draft["status"] = "draft-review-required"
            args.write_expected.write_text(json.dumps(draft, indent=2) + "\n")
        print("IBVisualizer: {} nodes, {} links, {} ports; coverage={}".format(
            len(snapshot["nodes"]), len(snapshot["links"]), len(snapshot["ports"]),
            snapshot["coverage"]))
        print("{} collection issues; {} wiring findings".format(
            len(snapshot["issues"]), len(snapshot["checks"])))
        for item in snapshot["issues"] + snapshot["checks"]:
            context = item.get("host", item.get("node", ""))
            if item.get("expected"):
                context = " <-> ".join(e["node"] + ":" + str(e["port"])
                    for e in (item["expected"]["a"], item["expected"]["b"]))
            print("[{} / {}] {} {}".format(item["category"], item["severity"],
                context, item["message"]).strip())
        return 1 if snapshot["issues"] or snapshot["checks"] else 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print("ibvisualizer: " + str(exc), file=sys.stderr)
        return 2
