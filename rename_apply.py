#!/usr/bin/env python3
"""Масове перейменування товарів магазину на Prom за правилами seo_names.py.

Бере ті самі рядки, що й пробний звіт (rename_report.build_rows), і обробляє лише
рішення «перейменувати». Для кожного розміру моделі:
  * назва RU — POST /products/edit (пакетами);
  * назва UA — PUT /products/translation (по одному товару).
Prom сам дописує розмір до назви різновиду.

Кожен змінений товар записується в журнал optimized_<store>.json зі старою назвою —
наступні запуски його пропускають, а зміну можна відкотити.

Змінні: STORE, PROM_TOKEN_<STORE>, LIMIT_MODELS (скільки моделей за запуск, 0 = всі),
TIME_BUDGET_MIN (зупинитись і зберегти журнал після стількох хвилин).
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

import rename_report as rr
import seo_names

STORE = rr.STORE
TOKEN = rr.TOKEN
API = rr.API
LIMIT = int(os.environ.get("LIMIT_MODELS", "0") or 0)
BUDGET = float(os.environ.get("TIME_BUDGET_MIN", "300")) * 60
JOURNAL = Path(f"optimized_{STORE}.json")
PLAN_OUT = os.environ.get("PLAN_OUT")      # лише скласти план і записати у файл (для паралельних потоків)
PLAN_IN = os.environ.get("PLAN_IN")        # взяти план із файлу
SHARD = os.environ.get("SHARD")            # «i/N» — обробити лише кожну N-ту модель, починаючи з i
SHARD_OUT = os.environ.get("SHARD_OUT")    # куди записати нові записи журналу цього потоку


def call(method, path, body):
    data = json.dumps(body).encode()
    req = urllib.request.Request(f"{API}{path}", data=data, method=method, headers={
        "Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
    for attempt in range(5):
        try:
            raw = urllib.request.urlopen(req, timeout=60).read()
            return json.loads(raw) if raw.strip() else {}
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < 4:
                time.sleep(5 * (attempt + 1)); continue
            return {"_http_error": e.code, "_body": e.read()[:300].decode("utf-8", "replace")}
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt < 4:
                time.sleep(5 * (attempt + 1)); continue
            return {"_http_error": str(e)}


NEW = {}


def save(journal):
    if SHARD_OUT:
        Path(SHARD_OUT).write_text(json.dumps(NEW, ensure_ascii=False) + "\n", encoding="utf-8")
    else:
        JOURNAL.write_text(json.dumps(journal, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main():
    if not TOKEN:
        print("Немає ключа API"); return 1
    t0 = time.time()
    journal = json.loads(JOURNAL.read_text()) if JOURNAL.exists() else {
        "_about": "Журнал оптимізованих товарів: external_id → що змінено і стара назва", "store": STORE, "items": {}}
    if PLAN_IN:
        plan = json.loads(Path(PLAN_IN).read_text(encoding="utf-8"))
        todo, store = plan["todo"], plan["store"]
        if SHARD:
            i, n = map(int, SHARD.split("/"))
            todo = todo[i::n]
        return run(todo, store, journal, t0)
    rows, store = rr.build_rows()
    todo = [r for r in rows if r["рішення"] == "перейменувати"]
    # Уже перейменовані попередньою версією правил (не пілот v1), якщо нові правила дають іншу назву
    # і модель за новими правилами не «слабка» й не «кирилиця» — перезаписуємо.
    redo = []

    def drifted(e):
        """Назва на Prom уже не та, що ми записали (Prom перебудував назви різновидів під час імпорту)."""
        x, cur = journal["items"].get(e), store.get(e) or {}
        if not x or x.get("rules_version") == "names-v1":
            return False
        ru, uk = (cur.get("name") or "").strip(), (cur.get("name_uk") or "").strip()
        # Prom дописує розмір у кінець — тому порівнюємо початок назви
        return bool(ru and not ru.startswith(x.get("name_ru") or "\x00")) or bool(uk and not uk.startswith(x.get("name_uk") or "\x00"))
    for r in rows:
        is_ai = any((journal["items"].get(e) or {}).get("rules_version", "").startswith("ai") for e in r["_ext"])
        if "оброблено" not in r["позначка"] and not is_ai:
            continue
        dr = [e for e in r["_ext"] if drifted(e)]
        if dr:
            r["_drift"] = dr
            x = journal["items"][dr[0]]
            if x.get("rules_version", "").startswith("ai") or "слабка" in r["позначка"] or "кирилиця" in r["позначка"]:
                r["нова_RU"], r["нова_UA"] = x["name_ru"], x["name_uk"]    # відновлюємо записану назву, а не за правилами
                r["_keep_version"] = x.get("rules_version")
            redo.append(r)
            continue
        if "слабка" in r["позначка"] or "кирилиця" in r["позначка"]:
            continue
        ents = [journal["items"].get(e) for e in r["_ext"]]
        if any(x and x.get("rules_version") not in ("names-v1", rr.RULES_VERSION) and x.get("name_uk") != r["нова_UA"]
               for x in ents):
            redo.append(r)
    if redo:
        print(f"Перезапис (нові правила {rr.RULES_VERSION} або назву змінив імпорт Prom): {len(redo)} моделей, "
              f"з них змінив імпорт: {sum(1 for r in redo if r.get('_drift'))}")
        for r in redo[:20]:
            print("    →", r["нова_UA"])
    todo = redo + todo
    if LIMIT:
        todo = todo[:LIMIT]
    if PLAN_OUT:
        keep = ("нова_UA", "нова_RU", "назва_постачальника", "_ext", "_drift", "_keep_version")
        need = {e for r in todo for e in r["_ext"]}
        Path(PLAN_OUT).write_text(json.dumps({"todo": [{k: r[k] for k in keep if k in r} for r in todo],
                                              "store": {e: store[e] for e in need}}, ensure_ascii=False), encoding="utf-8")
        print(f"План: {len(todo)} моделей, {len(need)} розмірів → {PLAN_OUT}")
        return 0
    return run(todo, store, journal, t0)


def run(todo, store, journal, t0):
    print(f"До перейменування: {len(todo)} моделей, {sum(len(r['_ext']) for r in todo)} розмірів")
    stats = {"models": 0, "ru_ok": 0, "uk_ok": 0, "errors": 0}
    errors = []
    today = date.today().isoformat()
    try:
        for i, r in enumerate(todo, 1):
            if time.time() - t0 > BUDGET:
                print(f"Час вичерпано — зупиняюсь на моделі {i}; решту оброблять наступні запуски")
                break
            exts = [e for e in r["_ext"] if e not in journal["items"] or e in (r.get("_drift") or [])
                    or (journal["items"][e].get("rules_version") not in ("names-v1", rr.RULES_VERSION)
                        and journal["items"][e].get("name_uk") != r["нова_UA"])]
            if not exts:
                continue
            ids = {e: store[e]["id"] for e in exts}
            res = call("POST", "/products/edit", [{"id": pid, "name": r["нова_RU"]} for pid in ids.values()])
            ok = set(map(str, res.get("processed_ids") or []))
            if res.get("_http_error") or res.get("errors"):
                stats["errors"] += 1
                errors.append(f"{r['нова_UA'][:60]}: {json.dumps(res.get('errors') or res, ensure_ascii=False)[:200]}")
            for e, pid in ids.items():
                if str(pid) not in ok:
                    continue
                stats["ru_ok"] += 1
                tr = call("PUT", "/products/translation", {"product_id": pid, "lang": "uk", "name": r["нова_UA"]})
                uk_ok = not tr.get("_http_error") and not tr.get("errors") and tr.get("status") != "error"
                stats["uk_ok"] += uk_ok
                if not uk_ok and len(errors) < 30:
                    errors.append(f"UA {pid}: {json.dumps(tr, ensure_ascii=False)[:200]}")
                prev = journal["items"].get(e) or {}
                journal["items"][e] = NEW[e] = {
                    "prom_id": pid, "date": today, "rules_version": r.get("_keep_version") or rr.RULES_VERSION, "model": r["назва_постачальника"],
                    "source_name_ru": prev.get("source_name_ru", store[e]["name"]), "source_name_uk": prev.get("source_name_uk"),
                    "name_ru": r["нова_RU"], "name_uk": r["нова_UA"],
                    "fields": ["name_ru", "name_uk"] if uk_ok else ["name_ru"]}
                time.sleep(0.1)
            stats["models"] += 1
            if i % 100 == 0:
                save(journal)
                print(f"  … {i}/{len(todo)} моделей, розмірів RU {stats['ru_ok']}, UA {stats['uk_ok']}, "
                      f"{int((time.time() - t0) / 60)} хв")
    finally:
        save(journal)
    print(f"Готово: моделей {stats['models']}, назв RU {stats['ru_ok']}, UA {stats['uk_ok']}, моделей з помилками {stats['errors']}")
    for e in errors[:30]:
        print("   ", e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
