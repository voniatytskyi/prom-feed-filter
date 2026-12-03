#!/usr/bin/env python3
"""Зводить записи журналу з паралельних потоків (shard_*.json) в optimized_<store>.json."""
import json, sys
from pathlib import Path

store, files = sys.argv[1], sys.argv[2:]
path = Path(f"optimized_{store}.json")
journal = json.loads(path.read_text()) if path.exists() else {"_about": "Журнал оптимізованих товарів", "store": store, "items": {}}
added = 0
for f in files:
    items = json.loads(Path(f).read_text())
    journal["items"].update(items)
    added += len(items)
path.write_text(json.dumps(journal, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(f"Додано записів: {added}, усього в журналі: {len(journal['items'])}")
