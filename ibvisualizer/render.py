"""Bundle offline assets without interpolating untrusted HTML."""
import json
from pathlib import Path
from .states import reference, state_ready

def render(snapshot):
    root = Path(__file__).parent
    # HTML uses indices for repeated observations; exported snapshots stay lossless.
    data = dict(snapshot)
    data['state_reference'] = reference()
    records = list(snapshot['ports']) + list(snapshot.get('extra_observations', []))
    indices = {}
    def record_key(record):
        return record['node'], record['port'], record['line']
    for index, record in enumerate(records):
        indices.setdefault(record_key(record), []).append(index)
    def observation_index(record):
        key = record_key(record)
        for index in indices.get(key, []):
            if records[index] == record:
                return index
        index = len(records)
        records.append(record)
        indices.setdefault(key, []).append(index)
        return index
    data['links'] = [dict(link, state_ready=state_ready(link['observations']), observations=[observation_index(r) for r in link['observations']])
                     for link in snapshot['links']]
    data['extra_observations'] = records[len(snapshot['ports']):]
    payload = json.dumps(data, ensure_ascii=True, separators=(',', ':')).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    script = "\n".join(root.joinpath(name).read_text(encoding="utf-8") for name in
                       ("hosts.js", "group_review.js", "review.js", "models.js", "report.js"))
    return (root.joinpath("report.html").read_text(encoding="utf-8")
        .replace("/*STYLE*/", root.joinpath("report.css").read_text(encoding="utf-8"))
        .replace("/*SCRIPT*/", script)
        .replace("/*DATA*/", payload))
