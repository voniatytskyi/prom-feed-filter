#!/usr/bin/env python3
"""Вивантажує моделі «переглянути» і «вручну» (з описом) для обробки назв вручну/AI: reports/ai_input_<store>.json"""
import json, re
from pathlib import Path
import rename_report as rr
rows, store = rr.build_rows()
out = []
for r in rows:
    if r["рішення"] not in ("переглянути", "вручну"):
        continue
    d = re.sub(r"\s+", " ", r["_desc"]).strip()
    out.append({"g": r["group_id"], "d": r["рішення"], "flag": r["позначка"], "src": r["назва_постачальника"],
                "cat": r["категорія_постачальника"], "cur": r["поточна_назва_в_магазині"], "sizes": sorted(set(r["_sizes"]))[:12],
                "desc": d, "n": len(r["_ext"])})
Path("reports").mkdir(exist_ok=True)
Path(f"reports/ai_input_{rr.STORE}.json").write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding="utf-8")
print(f"Вивантажено моделей: {len(out)}, розмірів: {sum(x['n'] for x in out)}")
