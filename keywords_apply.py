#!/usr/bin/env python3
"""Запис пошукових запитів у VibeWear / Nana-moda.

RU-запити — у основне поле (products/edit keywords), UA — у переклад (products/translation, lang=uk).
Частини назви беруться з назв VibeWear (журнал optimized_vibewear.json), набори фраз — keywords_gen.
Журнал: keywords_<store>.json — повторно пишемо лише змінені.

Змінні: STORE, PROM_TOKEN_<STORE>, MODE (test | live), TEST_N (скільки моделей у тесті), SHARD «i/N».
У режимі test: пише запити лише в ПЕРШИЙ розмір N моделей і читає назад цей розмір та сусідній —
щоб побачити, чи Prom приймає довжину, чи не стирає назву і чи успадковують запити інші розміри.
"""
import json
import os
import sys
import time
from datetime import date
from pathlib import Path

import keywords_gen as kg
import rename_apply as ra

STORE = ra.STORE
MODE = os.environ.get("MODE", "test")
TEST_N = int(os.environ.get("TEST_N", "3"))
SHARD = os.environ.get("SHARD")
KJ = Path(f"keywords_{STORE}.json")
SHARD_OUT = os.environ.get("SHARD_OUT")


def parts_by_model():
    vw = json.loads(Path("optimized_vibewear.json").read_text(encoding="utf-8"))["items"]
    out = {}
    for v in vw.values():
        m = v.get("model")
        if m and m not in out and v.get("name_uk"):
            p = kg.parse(v["name_uk"], v["name_ru"])
            if p and p["brand"]:
                out[m] = p
    return out


def plan():
    j = json.loads(ra.JOURNAL.read_text(encoding="utf-8"))["items"]
    parts = parts_by_model()
    kj = json.loads(KJ.read_text(encoding="utf-8"))["items"] if KJ.exists() else {}
    st = "vibewear" if STORE == "vibewear" else "nana"
    models = {}
    for ext, v in j.items():
        p = parts.get(v.get("model"))
        if not p or not v.get("prom_id"):
            continue
        models.setdefault(v["model"], {"p": p, "items": []})["items"].append((ext, v["prom_id"]))
    todo = []
    for i, (m, d) in enumerate(sorted(models.items())):
        if SHARD:
            k, n = map(int, SHARD.split("/"))
            if i % n != k:
                continue
        ua, ru = kg.phrases(d["p"], st, "ua"), kg.phrases(d["p"], st, "ru")
        if not ua or not ru:
            continue
        # інший prom_id — товар видалявся і створений імпортом заново, тож запитів у нього немає
        items = [(e, pid) for e, pid in d["items"]
                 if (kj.get(e) or {}).get("kw_uk") != ua or (kj.get(e) or {}).get("kw_ru") != ru
                 or kj[e].get("prom_id") != pid]
        if items:
            todo.append((m, ua, ru, items))
    return todo, kj


def show(pid):
    p = get(f"/products/{pid}")
    t = get(f"/products/translation/{pid}?lang=uk")
    pr = p.get("product", p)
    tr = t.get("translation", t)
    return (f"{pid}: RU «{pr.get('name')}» | запити RU «{pr.get('keywords')}» || UA «{tr.get('name')}» | "
            f"запити UA «{tr.get('keywords')}»")


def get(path):
    import urllib.request
    req = urllib.request.Request(f"{ra.API}{path}", headers={"Authorization": f"Bearer {ra.TOKEN}"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=60).read())
    except Exception as e:   # noqa: BLE001
        return {"_err": str(e)}


def write(ids, ua, ru):
    ok, all_errs = [], []
    for i in range(0, len(ids), 100):   # Prom приймає до 100 товарів за раз
        chunk = ids[i:i + 100]
        res = ra.call("POST", "/products/edit", [{"id": pid, "keywords": ru} for pid in chunk])
        if res.get("_http_error"):
            all_errs.append(res.get("_body") or res.get("_http_error"))
            continue
        errs = res.get("errors") or {}
        if isinstance(errs, dict) and any(not str(k).isdigit() for k in errs):
            all_errs.append(errs)      # помилка всього запиту — нічого не записано
            continue
        bad = set(map(str, errs.keys())) if isinstance(errs, dict) else set()
        if bad:
            all_errs.append(errs)
        # processed_ids не містить товари, де запити вже такі самі — це не помилка
        for pid in chunk:
            if str(pid) in bad:
                continue
            tr = ra.call("PUT", "/products/translation", {"product_id": pid, "lang": "uk", "keywords": ua})
            ok.append((pid, not tr.get("_http_error"), tr))
            time.sleep(0.05)
    return ok, (all_errs or None)


def main():
    todo, kj = plan()
    print(f"[{STORE}] моделей до запису: {len(todo)}, розмірів: {sum(len(t[3]) for t in todo)}")
    if MODE == "test":
        for m, ua, ru, items in todo[:TEST_N]:
            first, other = items[0][1], (items[1][1] if len(items) > 1 else None)
            print(f"\n== {m}\n   UA ({len(ua)} симв.): {ua}\n   RU ({len(ru)} симв.): {ru}")
            print("   ДО:      ", show(first))
            ok, errs = write([first], ua, ru)
            print("   відповідь:", ok, errs)
            time.sleep(3)
            print("   ПІСЛЯ:   ", show(first))
            if other:
                print("   СУСІДНІЙ:", show(other))
        return 0
    out = {} if SHARD_OUT else kj
    n_ok = n_err = 0
    today = date.today().isoformat()
    try:
        for m, ua, ru, items in todo:
            ids = [pid for _, pid in items]
            ok, errs = write(ids, ua, ru)
            okd = {pid: tr_ok for pid, tr_ok, _ in ok}
            for e, pid in items:
                if pid in okd:
                    out[e] = {"prom_id": pid, "date": today, "kw_ru": ru, "kw_uk": ua if okd[pid] else None}
                    n_ok += 1
                else:
                    n_err += 1
            if errs and n_err < 20:
                print("   ✗", m, str(errs)[:200])
    finally:
        if SHARD_OUT:
            Path(SHARD_OUT).write_text(json.dumps(out, ensure_ascii=False) + "\n", encoding="utf-8")
        else:
            KJ.write_text(json.dumps({"store": STORE, "items": out}, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(f"[{STORE}] записано розмірів: {n_ok}, помилок: {n_err}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
