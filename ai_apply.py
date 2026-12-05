#!/usr/bin/env python3
"""Застосовує назви, складені вручну/AI, для моделей «переглянути» і «вручну».

Вхід: reports/ai_fields.json — {group_id: {type_ua, type_ru, gender, brand, model, color_ua, color_ru,
       feat_ua, feat_ru, season}} або {group_id: {"skip": true}}.
З полів складаються назви за шаблоном магазину (як у seo_names), далі запис через API, журнал optimized_<store>.json
(rules_version = ai-v1). Змінні: STORE, PROM_TOKEN_<STORE>, DRY=1 — лише показати.
"""
import json
import re
import os
import sys
import time
from datetime import date
from pathlib import Path

import rename_report as rr
import rename_apply as ra

VERSION = "ai-v1"
GENDER = {"чоловічі": ("чоловічі", "мужские", "чоловіча", "мужская", "чоловічий", "мужской"),
          "жіночі": ("жіночі", "женские", "жіноча", "женская", "жіночий", "женский"),
          "унісекс": ("унісекс", "унисекс", "унісекс", "унисекс", "унісекс", "унисекс"),
          "": ("", "", "", "", "", "")}


def compose(f, store):
    """→ (ua, ru)"""
    g = GENDER.get(f.get("gender") or "", GENDER[""])
    form = f.get("form", "p")              # p — множина (кросівки), f — жін. рід (сумка), m — чол. рід (гаманець)
    gi = {"p": (0, 1), "f": (2, 3), "m": (4, 5)}[form]
    g_ua, g_ru = g[gi[0]], g[gi[1]]
    t_ua, t_ru = f["type_ua"], f["type_ru"]
    bm = " ".join(x for x in (f.get("brand"), f.get("model")) if x)
    bm_ru = " ".join(x for x in (f.get("brand"), f.get("model_ru") or f.get("model")) if x)
    m_ru = f.get("model_ru") or f.get("model")
    c_ua, c_ru = f.get("color_ua") or "", f.get("color_ru") or ""
    fe_ua, fe_ru = f.get("feat_ua") or "", f.get("feat_ru") or ""
    j = lambda *a: " ".join(x for x in a if x).replace("  ", " ").strip()
    if store == "nanamoda":
        win = f.get("season") == "winter" and form == "p"
        s_ua, s_ru = ("зимові", "зимние") if win else ("", "")
        if win:   # «зимові» вже на початку — не повторюємо в особливостях
            fe_ua = j(*[w for w in fe_ua.split() if w != "зимові"]); fe_ru = j(*[w for w in fe_ru.split() if w != "зимние"])
        if not f.get("brand"):   # без бренду: «Кросівки високі з ремінцями — чоловічі білі»
            return (j(t_ua, f.get("model"), "—", s_ua, g_ua, fe_ua, c_ua), j(t_ru, m_ru, "—", s_ru, g_ru, fe_ru, c_ru))
        return (j(bm, "—", s_ua, g_ua, t_ua.lower(), fe_ua, c_ua), j(bm_ru, "—", s_ru, g_ru, t_ru.lower(), fe_ru, c_ru))
    return (j(t_ua, g_ua, bm, c_ua, fe_ua), j(t_ru, g_ru, bm_ru, c_ru, fe_ru))


def main():
    store, dry = rr.STORE, os.environ.get("DRY") == "1"
    fields = json.loads(Path("reports/ai_fields.json").read_text(encoding="utf-8"))
    journal = json.loads(ra.JOURNAL.read_text()) if ra.JOURNAL.exists() else {"store": store, "items": {}}
    rows, st = rr.build_rows()
    todo = []
    for r in rows:
        f = fields.get(str(r["group_id"]))
        if not f or f.get("skip"):
            continue
        ua, ru = compose(f, store)
        if re.search(r"[іїєґІЇЄҐ]", ru) or re.search(r"[ыэёъЫЭЁЪ]", ua):
            print(f"   ⚠ змішування мов, пропущено: {ua} | {ru}")
            continue
        exts = [e for e in r["_ext"] if journal["items"].get(e, {}).get("name_uk") != ua]
        if exts:
            todo.append((r, ua, ru, exts))
    print(f"[{store}] до запису: {len(todo)} моделей, {sum(len(t[3]) for t in todo)} розмірів")
    for r, ua, ru, _ in todo[:25]:
        print(f"   {r['назва_постачальника'][:55]:55} → {ua}")
    if dry:
        return 0
    ok = errs = 0
    today = date.today().isoformat()
    try:
        for r, ua, ru, exts in todo:
            ids = {e: st[e]["id"] for e in exts}
            res = ra.call("POST", "/products/edit", [{"id": pid, "name": ru} for pid in ids.values()])
            done = set(map(str, res.get("processed_ids") or []))
            for e, pid in ids.items():
                if str(pid) not in done:
                    errs += 1
                    continue
                tr = ra.call("PUT", "/products/translation", {"product_id": pid, "lang": "uk", "name": ua})
                prev = journal["items"].get(e) or {}
                journal["items"][e] = {"prom_id": pid, "date": today, "rules_version": VERSION, "model": r["назва_постачальника"],
                                       "source_name_ru": prev.get("source_name_ru", st[e]["name"]), "source_name_uk": prev.get("source_name_uk"),
                                       "name_ru": ru, "name_uk": ua,
                                       "fields": ["name_ru", "name_uk"] if not tr.get("_http_error") else ["name_ru"]}
                ok += 1
                time.sleep(0.1)
    finally:
        ra.JOURNAL.write_text(json.dumps(journal, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"[{store}] записано розмірів: {ok}, помилок: {errs}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
