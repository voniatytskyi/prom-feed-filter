#!/usr/bin/env python3
"""Виправлення типу в назвах, де правила поставили «Кросівки» замість сандалів, мюлів, лоферів, сумок тощо.

Бере назви VibeWear з журналу, знаходить моделі з такими словами, складає AI-поля з правильним типом
і пише їх у reports/ai_fields_pending.json (застосовує ai_apply після схвалення).
"""
import csv
import json
import re
from pathlib import Path

import keywords_gen as kg
import ai_compact as ac

RULES = [  # (шаблон у назві, тип UA)
    (r"\bmoon\s*boot\b", "Дутики"), (r"\bsandals?\b", "Сандалі"), (r"\bmules?\b", "Мюлі"), (r"\bslippers?\b", "Тапочки"),
    (r"\bloafers?\b", "Лофери"), (r"\b(carryall|neverfull|speedy)\b", "Сумка"),
    (r"(?<!ice )\bboots?\b", "Черевики"),
]


def adapt(col, form):
    if not col or form == "p":
        return col
    parts = col.split("-")
    last = parts[-1]
    m = re.match(r"^(.*?)(і)$", last)
    if m:
        last = m.group(1) + ("я" if m.group(1).endswith("син") else "а")
    return "-".join(parts[:-1] + [last])


def main():
    groups = {}
    for row in csv.DictReader(open("reports/rename_vibewear.csv", encoding="utf-8-sig"), delimiter=";"):
        groups.setdefault(row["назва_постачальника"], row["group_id"])
    j = json.loads(Path("optimized_vibewear.json").read_text(encoding="utf-8"))["items"]
    pend = json.loads(Path("reports/ai_fields_pending.json").read_text(encoding="utf-8") or "{}")
    out, seen = [], set()
    for v in j.values():
        ua, ru = v.get("name_uk") or "", v.get("name_ru") or ""
        if not ua.startswith("Кросівки") or ua in seen:
            continue
        t = next((t for pat, t in RULES if re.search(pat, ua, re.I)), None)
        if not t:
            continue
        seen.add(ua)
        g = groups.get(v.get("model"))
        p = kg.parse(ua, ru)
        if not g or not p:
            print("✗ немає групи/розбору:", ua)
            continue
        t_ru, form = ac.TYPES[t]
        feat_ua = " ".join(p["feats"])
        winter = p["season"] or t == "Дутики"
        f = {"form": form, "type_ua": t, "type_ru": t_ru, "gender": p["gender"] if form == "p" else "",
             "brand": p["brand"], "model": p["model"], "color_ua": adapt(p["color"], form),
             "color_ru": ac.tr_phrase(adapt(p["color"], form), "") if p["color"] else "",
             "feat_ua": feat_ua, "feat_ru": " ".join(p["feats_ru"])}
        if winter:
            f["season"] = "winter"
        if p["brand"] == "Moon Boot" and p["model"]:
            f["brand"], f["model"] = "Moon Boot", p["model"]
        pend[g] = f
        out.append((ua, g))
    Path("reports/ai_fields_pending.json").write_text(json.dumps(pend, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(f"виправлено типів: {len(out)} моделей")
    return out


if __name__ == "__main__":
    main()
