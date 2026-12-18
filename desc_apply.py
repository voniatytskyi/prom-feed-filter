#!/usr/bin/env python3
"""Запис опису (UA + RU) у картки VibeWear через API Prom за шаблоном content_gen.py.

Імпорт Prom опис не оновлює (галочки «Опис» вимкнені), тож записаний опис не зітреться.
Ручні описи не чіпаємо: перезаписуємо лише порожній опис, однорядковий опис постачальника
(«Матеріал : … Виробник : …») або наш попередній опис (журнал desc_<store>.json).

Дані моделі: опублікований фід магазину (output/<store>/easydrop*.xml з GitHub Pages) + журнал назв optimized_<store>.json.
Змінні: STORE, PROM_TOKEN_<STORE>, MODE (test | live), TEST_N, SHARD «i/N», SHARD_OUT.
"""
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

import content_gen as cg
import rename_apply as ra

STORE = ra.STORE
MODE = os.environ.get("MODE", "test")
TEST_N = int(os.environ.get("TEST_N", "3"))
SHARD = os.environ.get("SHARD")
SHARD_OUT = os.environ.get("SHARD_OUT")
DJ = Path(f"desc_{STORE}.json")
BASE = "https://voniatytskyi.github.io/prom-feed-filter"
SUPPLIER_DESC = re.compile(r"^\s*(<p>)?\s*(Мат[еe]р[іи]ал|Вироб|Произв)", re.I)


def h(s):
    return hashlib.md5(s.encode()).hexdigest()[:12]


def load_models():
    models = {}
    for n in (1, 2, 3):
        xml = urllib.request.urlopen(f"{BASE}/{STORE}/easydrop{n}.xml", timeout=180).read().decode("utf-8")
        for m in cg._ITEM.finditer(xml):
            it = m.group(0)
            iid = re.search(r'\bid="([^"]+)"', it).group(1)
            g = re.search(r'group_id="([^"]+)"', it)
            d = models.setdefault(g.group(1) if g else iid, {"ids": [], "sizes": [], "desc": ""})
            d["ids"].append(iid)
            d["sizes"] += re.findall(r'<param name="Розмір"[^>]*>([^<]*)<', it)
            if not d["desc"]:
                dm = re.search(r"<description>(.*?)</description>", it, re.S)
                d["desc"] = html.unescape(dm.group(1)) if dm else ""
    return models


def plan():
    journal = json.loads(ra.JOURNAL.read_text(encoding="utf-8"))["items"]
    dj = json.loads(DJ.read_text(encoding="utf-8"))["items"] if DJ.exists() else {}
    todo = []
    for i, (g, d) in enumerate(sorted(load_models().items())):
        if SHARD:
            k, n = map(int, SHARD.split("/"))
            if i % n != k:
                continue
        j = next((journal[e] for e in d["ids"] if e in journal and journal[e].get("name_uk")), None)
        if not j:
            continue
        r = cg.build(j["name_uk"], j["name_ru"], d["desc"], d["sizes"])
        if not r:
            continue
        hh = h(r["description_ua"] + r["description_ru"])
        items = [(e, journal[e]["prom_id"]) for e in d["ids"]
                 if e in journal and journal[e].get("prom_id") and (dj.get(e) or {}).get("h") != hh]
        if items:
            todo.append((g, r, hh, items))
    return todo, dj


def current(pid):
    req = urllib.request.Request(f"{ra.API}/products/{pid}", headers={"Authorization": f"Bearer {ra.TOKEN}"})
    for attempt in range(3):
        try:
            p = json.loads(urllib.request.urlopen(req, timeout=60).read())
            return (p.get("product") or {}).get("description") or ""
        except Exception:  # noqa: BLE001
            time.sleep(3 * (attempt + 1))
    return None


def write(pid, r):
    res = ra.call("POST", "/products/edit", [{"id": pid, "description": r["description_ru"]}])
    if res.get("_http_error") or (res.get("errors") or {}):
        return False, res
    tr = ra.call("PUT", "/products/translation", {"product_id": pid, "lang": "uk", "description": r["description_ua"]})
    return not tr.get("_http_error"), tr


def main():
    todo, dj = plan()
    print(f"[{STORE}] моделей до запису: {len(todo)}, позицій: {sum(len(t[3]) for t in todo)}")
    out = {} if SHARD_OUT else dj
    today, n_ok, n_skip, n_err = date.today().isoformat(), 0, 0, 0
    try:
        for idx, (g, r, hh, items) in enumerate(todo):
            if MODE == "test" and idx >= TEST_N:
                break
            # ручний опис (не порожній, не постачальника, не наш) — модель пропускаємо повністю
            cur = current(items[0][1])
            ours = (dj.get(items[0][0]) or {}).get("h")
            plain = re.sub(r"<[^>]+>", " ", cur or "").strip()
            if cur is None or (plain and not SUPPLIER_DESC.match(cur) and not ours):
                n_skip += len(items)
                continue
            for e, pid in items:
                ok, res = write(pid, r)
                if ok:
                    out[e] = {"prom_id": pid, "date": today, "h": hh}
                    n_ok += 1
                else:
                    n_err += 1
                    if n_err < 20:
                        print("   ✗", pid, str(res)[:200])
                time.sleep(0.05)
            if MODE == "test":
                print(f"\n== {g}: {items[0][1]}\n   UA: {r['description_ua'][:300]}\n   ПІСЛЯ: {current(items[0][1])[:300]}")
    finally:
        if SHARD_OUT:
            Path(SHARD_OUT).write_text(json.dumps(out, ensure_ascii=False) + "\n", encoding="utf-8")
        elif MODE != "test" or n_ok:
            DJ.write_text(json.dumps({"store": STORE, "items": out}, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(f"[{STORE}] записано позицій: {n_ok}, пропущено (ручний опис): {n_skip}, помилок: {n_err}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
