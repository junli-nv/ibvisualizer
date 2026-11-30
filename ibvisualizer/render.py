"""Bundle offline assets without interpolating untrusted HTML."""
import json
from pathlib import Path

def render(snapshot):
    root = Path(__file__).parent
    # HTML uses indices for repeated observations; exported snapshots stay lossless.
    data = dict(snapshot)
    records = list(snapshot['ports'])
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
    data['links'] = [dict(link, observations=[observation_index(r) for r in link['observations']])
                     for link in snapshot['links']]
    data['extra_observations'] = records[len(snapshot['ports']):]
    payload = json.dumps(data, ensure_ascii=True, separators=(',', ':')).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return (root.joinpath("report.html").read_text()
        .replace("/*STYLE*/", root.joinpath("report.css").read_text())
        .replace("/*SCRIPT*/", root.joinpath("hosts.js").read_text() + "\n" + root.joinpath("group_review.js").read_text() + "\n" + root.joinpath("review.js").read_text() + "\n" + root.joinpath("report.js").read_text())
        .replace("/*DATA*/", payload))
