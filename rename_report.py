#!/usr/bin/env python3
"""Пробний звіт масового перейменування (НІЧОГО не змінює на Prom).

1. Бере очищені фіди магазину з GitHub Pages (лише EasyDrop: взуття/сумки/одяг).
2. Групує розміри в моделі (group_id), будує SEO-назву за правилами seo_names.py.
3. Через API читає товари магазину (id, external_id, поточна назва).
4. Пише reports/rename_<store>.csv — модель, поточна назва, нова UA/RU, позначки — і
   reports/rename_<store>_summary.txt зі зведенням.

Позначки:
  слабка   — у назві постачальника замало даних (бренд/модель не визначені) → не перейменовуємо;
  дубль    — кілька карток із такою самою назвою (зазвичай та сама модель двічі у постачальника) — інформаційно;
  кирилиця — у назві моделі лишились кириличні слова постачальника → переглянути;
  без змін — нова назва збігається з поточною;
  оброблено — модель уже є в журналі optimized_<store>.json.
"""
import csv
import html
import json
import os
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

import seo_names
import vinil_names

STORE = os.environ.get("STORE", "vibewear")
FEED_SET = os.environ.get("FEED_SET", "easydrop")       # easydrop (взуття/сумки) або vinil (плівки, алькантара, павербанки)
FEEDS = ["vinil"] if FEED_SET == "vinil" else ["easydrop1", "easydrop2", "easydrop3"]
RULES_VERSION = vinil_names.RULES_VERSION if FEED_SET == "vinil" else seo_names.RULES_VERSION
PAGES = os.environ.get("PAGES_BASE", "https://voniatytskyi.github.io/prom-feed-filter")
API = "https://my.prom.ua/api/v1"
TOKEN = os.environ.get(f"PROM_TOKEN_{STORE.upper()}", "")
TPL = "nana" if STORE == "nanamoda" else ("vintex" if STORE == "vintex" else "vibewear")   # шаблон назви для магазину (seo_names.build)
SIZE_TAIL = re.compile(r"(\s+\d{2}(?:[.,]5)?)+\s*$")


def get(url, auth=False, tries=4):
    h = {"User-Agent": "rename-report"}
    if auth:
        h["Authorization"] = f"Bearer {TOKEN}"
    for i in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=120).read()
        except Exception as e:  # noqa
            if i == tries - 1:
                raise
            time.sleep(5 * (i + 1))


def load_vinil_models():
    """Кожна пропозиція vinil — окрема «модель». Розмір беремо з назви; якщо в трійці однакових
    товарів розміри в назвах повторюються — беремо ширину з характеристик."""
    models = {}
    raw = get(f"{PAGES}/{STORE}/vinil.xml?{int(time.time())}")
    root = ET.fromstring(raw)
    cats = {c.get("id"): (c.text or "").strip() for c in root.iter("category")}
    for o in root.iter("offer"):
        ext = o.get("id")
        name = html.unescape((o.findtext("name_ua") or o.findtext("name") or "")).strip()
        params = {(p.get("name") or ""): (p.text or "").strip() for p in o.findall("param")}
        models[ext] = {"group": ext, "feed": "vinil", "name": name, "cat": cats.get(o.findtext("categoryId") or "", ""),
                       "params": params, "ext": [ext], "size": vinil_names.size_cm(name)}
    fam = defaultdict(list)
    for m in models.values():
        fam[re.sub(r"\d{2,3}\s*[xх×*]\s*\d{2,3}", "#", m["name"].lower())].append(m)
    for ms in fam.values():
        sizes = [m["size"] for m in ms]
        if len(ms) > 1 and len(set(sizes)) < len(sizes):
            for m in ms:
                w = vinil_names.param_width_cm(m["params"])
                if w and m["size"]:
                    m["size"] = (w, m["size"][1])
                    m["size_fixed"] = True
    return models


def load_feed_models():
    models = {}  # group_id -> dict
    for f in FEEDS:
        raw = get(f"{PAGES}/{STORE}/{f}.xml?{int(time.time())}")
        root = ET.fromstring(raw)
        cats = {c.get("id"): (c.text or "").strip() for c in root.iter("category")}
        for it in root.iter("item"):
            ext, g = it.get("id"), it.get("group_id") or it.get("id")
            name = html.unescape(it.findtext("name") or "").strip()
            size = next((p.text or "" for p in it.findall("param") if (p.get("name") or "").lower() in ("розмір", "размер")), "")
            m = models.setdefault(g, {"group": g, "feed": f, "name": name, "cat": cats.get(it.findtext("categoryId") or "", ""),
                                      "sizes": [], "desc": "", "ext": []})
            m["ext"].append(ext)
            if size:
                m["sizes"].append(size.strip())
            if not m["desc"]:
                m["desc"] = re.sub(r"<[^>]+>", " ", html.unescape(it.findtext("description") or ""))[:2000]
    return models


def load_store():
    prods, last, t = {}, None, time.time()
    while True:
        url = f"{API}/products/list?limit=100" + (f"&last_id={last}" if last else "")
        d = json.loads(get(url, auth=True))
        ps = d.get("products") or []
        for p in ps:
            if p.get("external_id"):
                prods[str(p["external_id"])] = {"id": p["id"], "name": p.get("name") or "", "status": p.get("status"),
                                                 "name_uk": ((p.get("name_multilang") or {}).get("uk") or ""),
                                                 "vg": p.get("variation_group_id")}
        if not ps:                       # Prom інколи віддає неповну сторінку посеред списку — кінець лише на порожній
            break
        nxt = min(p["id"] for p in ps)
        if last is not None and nxt >= last:
            break
        last = nxt
        time.sleep(0.2)
    print(f"Товарів у магазині через API: {len(prods)} (за {int(time.time() - t)} с)")
    return prods


def build_rows():
    """Повертає (rows, store): рядки звіту з полем _ext (коди розмірів, що є в магазині)."""
    journal_path = Path(f"optimized_{STORE}.json")
    done = set(json.loads(journal_path.read_text())["items"]) if journal_path.exists() else set()
    models = load_vinil_models() if FEED_SET == "vinil" else load_feed_models()
    store = load_store()
    print(f"Моделей у фідах: {len(models)}")

    rows = []
    by_name = defaultdict(list)
    for g, m in models.items():
        in_store = [e for e in m["ext"] if e in store]
        if not in_store:
            continue
        cur = store[in_store[0]]["name"]
        if FEED_SET == "vinil":
            v = vinil_names.build(m["name"], m["cat"], m["params"], m.get("size"))
            ua, ru = v[STORE]
            r = {TPL + "_ua": ua, TPL + "_ru": ru, "check": v["check"]}
        else:
            r = seo_names.build(m["name"], m["cat"], m["sizes"], m["desc"])
        row = {"group_id": g, "feed": m["feed"], "розмірів_у_магазині": len(in_store),
               "prom_id_приклад": store[in_store[0]]["id"], "категорія_постачальника": m["cat"],
               "назва_постачальника": m["name"], "поточна_назва_в_магазині": cur,
               "нова_UA": r[TPL + "_ua"], "нова_RU": r[TPL + "_ru"], "позначка": "", "_ext": in_store,
               "_sizes": m.get("sizes") or [], "_desc": (m.get("desc") or "")[:600]}
        flags = []
        if any(e in done for e in in_store):
            flags.append("оброблено")
        if r["check"]:
            flags.append("слабка")
        model_part = "" if FEED_SET == "vinil" else seo_names.clean_model(m["name"], "")
        if m.get("size_fixed"):
            flags.append("розмір з характеристик")
        if re.search(r"[А-Яа-яІіЇїЄєҐґЁё]{3,}", model_part):
            flags.append("кирилиця")
        if SIZE_TAIL.sub("", cur).strip().lower() == r[TPL + "_ru"].lower():
            flags.append("без змін")
        row["позначка"] = ", ".join(flags)
        rows.append(row)
        by_name[r[TPL + "_ua"].lower()].append(row)
    for name, rs in by_name.items():
        if len(rs) > 1:
            for row in rs:
                row["позначка"] = ", ".join(x for x in [row["позначка"], f"дубль ({len(rs)})"] if x)

    def status(row):
        f = row["позначка"]
        if "оброблено" in f or "без змін" in f:
            return "пропуск"
        if "слабка" in f:
            return "вручну"
        if "кирилиця" in f:
            return "переглянути"
        return "перейменувати"

    for row in rows:
        row["рішення"] = status(row)
    order = {"перейменувати": 0, "переглянути": 1, "вручну": 2, "пропуск": 3}
    rows.sort(key=lambda r: (order[r["рішення"]], r["нова_UA"]))
    return rows, store


def main():
    if not TOKEN:
        print("Немає ключа API"); return 1
    rows, store = build_rows()
    order = {"перейменувати": 0, "переглянути": 1, "вручну": 2, "пропуск": 3}

    out = Path("reports"); out.mkdir(exist_ok=True)
    suffix = f"{STORE}_vinil" if FEED_SET == "vinil" else STORE
    cols = ["рішення", "позначка", "поточна_назва_в_магазині", "нова_UA", "нова_RU", "назва_постачальника",
            "категорія_постачальника", "розмірів_у_магазині", "prom_id_приклад", "group_id", "feed"]
    with open(out / f"rename_{suffix}.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, delimiter=";", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    cnt = defaultdict(int); sizes = defaultdict(int)
    for row in rows:
        cnt[row["рішення"]] += 1; sizes[row["рішення"]] += row["розмірів_у_магазині"]
    summary = [f"Магазин: {STORE}, правила: {RULES_VERSION}, дата: {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}",
               f"Моделей у магазині (фіди: {', '.join(FEEDS)}): {len(rows)}"]
    for k in order:
        summary.append(f"  {k}: {cnt[k]} моделей / {sizes[k]} розмірів")
    (out / f"rename_{suffix}_summary.txt").write_text("\n".join(summary) + "\n", encoding="utf-8")
    print("\n".join(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
