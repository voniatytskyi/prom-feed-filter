#!/usr/bin/env python3
"""Звіряє випадкову вибірку з журналу перейменування з тим, що зараз стоїть на Prom (назви RU і UA),
і перевіряє назви на змішування мов та кириличні літери-двійники в латинських словах."""
import json, os, random, re, sys, urllib.request

STORE = os.environ.get("STORE", "vibewear"); N = int(os.environ.get("SAMPLE", "40"))
TOKEN = os.environ[f"PROM_TOKEN_{STORE.upper()}"]
API = "https://my.prom.ua/api/v1"
def get(path):
    try:
        return json.load(urllib.request.urlopen(urllib.request.Request(API + path, headers={"Authorization": f"Bearer {TOKEN}"}), timeout=60))
    except Exception as e:  # noqa
        return {"_err": str(e)}
items = list(json.load(open(f"optimized_{STORE}.json"))["items"].values())
IDS = [int(x) for x in os.environ.get("IDS", "").split(",") if x.strip()]
if IDS:   # детально про конкретні товари: різновиди, основний товар
    for pid in IDS:
        p = get(f"/products/{pid}").get("product") or {}
        u = get(f"/products/translation/{pid}?lang=uk")
        print(pid, {k: p.get(k) for k in ("name", "external_id", "is_variation", "variation_base_id", "variation_group_id", "date_modified")}, "UA:", (u.get("translation") or u).get("name"))
        b = p.get("variation_base_id")
        if b and b != pid:
            bp = get(f"/products/{b}").get("product") or {}
            bu = get(f"/products/translation/{b}?lang=uk")
            inj = any(v["prom_id"] == b for v in items)
            print("   основний:", b, bp.get("name"), "| UA:", (bu.get("translation") or bu).get("name"), "| у журналі:", inj)
    sys.exit(0)
random.seed(); sample = random.sample(items, min(N, len(items)))
strip = lambda s: re.sub(r"(\s+\d{2}(?:[.,]5)?)+\s*$", "", s or "").strip()
mixed = lambda s: any(re.search(r"[A-Za-z]", t) and re.search(r"[А-Яа-яІіЇїЄєҐґ]", t) for t in s.split())
ok = gone = bad = 0
for v in sample:
    p = get(f"/products/{v['prom_id']}").get("product")
    if not p:
        gone += 1; continue
    u = get(f"/products/translation/{v['prom_id']}?lang=uk"); uk = (u.get("translation") or u).get("name", "")
    issues = []
    if strip(p["name"]) != v["name_ru"]: issues.append(f"RU на Prom: «{p['name']}»")
    if strip(uk) != v["name_uk"]: issues.append(f"UA на Prom: «{uk}»")
    if re.search(r"[іїєґ]", p["name"]): issues.append("українські літери в RU")
    if re.search(r"[ыэёъ]", uk): issues.append("російські літери в UA")
    if mixed(uk) or mixed(p["name"]): issues.append("кириличні двійники в латинському слові")
    if issues:
        bad += 1; print(f"✗ {v['prom_id']} {v['name_uk']}\n    " + "; ".join(issues))
    else:
        ok += 1; print(f"✓ {v['prom_id']} {uk}")
print(f"\n[{STORE}] вибірка {len(sample)}: збігається {ok}, розбіжності {bad}, товар видалено з магазину {gone}")
