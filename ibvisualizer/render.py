"""Bundle offline assets without interpolating untrusted HTML."""
import json
from pathlib import Path

def render(snapshot):
    root = Path(__file__).parent
    payload = json.dumps(snapshot, ensure_ascii=True).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return (root.joinpath("report.html").read_text()
        .replace("/*STYLE*/", root.joinpath("report.css").read_text())
        .replace("/*SCRIPT*/", root.joinpath("report.js").read_text())
        .replace("/*DATA*/", payload))
