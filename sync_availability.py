#!/usr/bin/env python3
"""Швидке оновлення наявності на Prom через API (без чекання 4-годинного імпорту).

Порівнює щойно опубліковані очищені фіди магазину (output/<store>/*.xml) з попередньою
версією (prev/<store>/*.xml) і для товарів, у яких змінилась наявність, одразу ставить
на Prom «в наявності» / «немає в наявності» через /products/edit_by_external_id.

* Змінюється ЛИШЕ статус наявності (presence). Ціни, назви, кількість — не чіпаємо:
  їх і далі оновлює імпорт Prom.
* Розміри однієї моделі (group_id) надсилаються разом, кожен зі своїм статусом із фіду —
  щоб розмір, який успадковує наявність від основного товару, не змінився помилково.
* Нові товари (яких не було в попередній версії) пропускаємо — їх створить імпорт.
* Якщо змін підозріло багато (MAX_CHANGES) — магазин пропускається, нічого не змінюється.

Ключі: змінні середовища PROM_TOKEN_VIBEWEAR / PROM_TOKEN_NANAMODA / PROM_TOKEN_VINTEX.
Режим: SYNC_MODE=dry (лише показати, що змінилося б) або live (змінювати).
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

API = "https://my.prom.ua/api/v1/products/edit_by_external_id"
STORES = ("vibewear", "nanamoda", "vintex")
MAX_CHANGES = int(os.environ.get("SYNC_MAX_CHANGES", "1500"))
BATCH = 50
HIDE_EMPTY_STORES = {"nanamoda", "vibewear"}  # модель без жодного розміру в наявності ховається з вітрини, з'явився розмір — показується знову
READY_STORES = {"vintex"}      # магазини, де товари в наявності мають статус «Готово до відправки» (in_stock)


def ensure_ready(token: str, store: str, mode: str) -> None:
    """Ставить «Готово до відправки» (in_stock=true) усім товарам магазину, що в наявності, але без цієї позначки.
    Імпорт Prom може її скидати — тому перевіряємо кожен запуск. Для малих магазинів (Vintex ~170 товарів)."""
    h = {"Authorization": f"Bearer {token}"}
    todo, last = [], None
    for _ in range(50):
        url = "https://my.prom.ua/api/v1/products/list?limit=100" + (f"&last_id={last}" if last else "")
        ps = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=60)).get("products") or []
        if not ps:
            break
        todo += [p["id"] for p in ps if p.get("presence") == "available" and not p.get("in_stock")]
        nxt = min(p["id"] for p in ps)
        if last is not None and nxt >= last:
            break
        last = nxt
    print(f"[{store}] «Готово до відправки» бракує у {len(todo)} товарів у наявності")
    if mode != "live" or not todo:
        return
    for i in range(0, len(todo), BATCH):
        body = json.dumps([{"id": pid, "in_stock": True} for pid in todo[i:i + BATCH]]).encode()
        req = urllib.request.Request("https://my.prom.ua/api/v1/products/edit", data=body, method="POST",
                                     headers={**h, "Content-Type": "application/json"})
        d = json.load(urllib.request.urlopen(req, timeout=60))
        print(f"[{store}] поставлено: {len(d.get('processed_ids') or [])}, помилки: {d.get('errors') or {}}")


def parse(path: Path) -> dict:
    """ext_id -> (available: bool, group_id: str)."""
    out = {}
    if not path.exists():
        return out
    for _, el in ET.iterparse(path, events=("end",)):
        if el.tag not in ("item", "offer"):
            continue
        ext = el.get("id")
        if ext:
            av = el.get("available")
            if av is None:
                av = el.findtext("available") or "true"
            out[ext] = (av.strip().lower() == "true", el.get("group_id") or "")
        el.clear()
    return out


def load(dirpath: Path) -> dict:
    items = {}
    for f in sorted(dirpath.glob("*.xml")):
        items.update(parse(f))
    return items


def plan(prev: dict, new: dict) -> tuple:
    """Повертає (core_changes, payload) — payload: ext_id -> bool."""
    core = {}
    for ext, (av_old, _) in prev.items():
        if ext in new:
            av_new = new[ext][0]
            if av_new != av_old:
                core[ext] = av_new
        elif av_old:                      # зник із файлу, а був у наявності
            core[ext] = False
    groups = {new[e][1] for e in core if e in new and new[e][1]}
    groups |= {prev[e][1] for e in core if e not in new and prev[e][1]}
    payload = dict(core)
    if groups:
        for ext, (av, g) in new.items():
            if g in groups and ext not in payload:
                payload[ext] = av
    return core, payload


def model_status(new: dict, payload: dict) -> dict:
    """ext_id -> on_display / not_on_display: модель (group_id) видима, якщо хоч один її розмір у наявності."""
    model_av = {}
    for ext, (av, g) in new.items():
        key = g or ext
        model_av[key] = model_av.get(key, False) or av
    out = {}
    for ext in payload:
        key = (new[ext][1] or ext) if ext in new else ext
        out[ext] = "on_display" if model_av.get(key, False) else "not_on_display"
    return out


def send(token: str, payload: dict, ready: bool = False, status: dict = None) -> dict:
    stats = {"ok": 0, "not_found": 0, "errors": 0}
    samples = []
    items = [{"id": e, "presence": "available" if av else "not_available"} for e, av in payload.items()]
    if status:
        for it in items:
            it["status"] = status[it["id"]]
    if ready:
        for it in items:
            if it["presence"] == "available":
                it["in_stock"] = True
    for i in range(0, len(items), BATCH):
        body = json.dumps(items[i:i + BATCH]).encode()
        req = urllib.request.Request(API, data=body, method="POST", headers={
            "Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        for attempt in range(3):
            try:
                d = json.load(urllib.request.urlopen(req, timeout=60))
                break
            except (urllib.error.URLError, TimeoutError) as e:
                if attempt == 2:
                    stats["errors"] += len(items[i:i + BATCH])
                    samples.append(f"запит не пройшов: {e}")
                    d = None
                time.sleep(3)
        if not d:
            continue
        stats["ok"] += len(d.get("processed_ids") or [])
        for ext, err in (d.get("errors") or {}).items():
            if "не найден" in json.dumps(err, ensure_ascii=False).lower() or "not found" in json.dumps(err).lower():
                stats["not_found"] += 1
            else:
                stats["errors"] += 1
                if len(samples) < 10:
                    samples.append(f"{ext}: {json.dumps(err, ensure_ascii=False)}")
        time.sleep(0.5)
    return stats, samples


def main() -> int:
    mode = os.environ.get("SYNC_MODE", "dry").strip().lower()
    prev_root, new_root = Path(sys.argv[1] if len(sys.argv) > 1 else "prev"), Path(sys.argv[2] if len(sys.argv) > 2 else "output")
    print(f"Режим: {mode}")
    rc = 0
    for store in STORES:
        token = os.environ.get(f"PROM_TOKEN_{store.upper()}", "").strip()
        if not token:
            print(f"[{store}] немає ключа — пропущено")
            continue
        if store in READY_STORES:
            try:
                ensure_ready(token, store, mode)
            except Exception as e:  # noqa: BLE001 — не зупиняє решту
                print(f"::warning::[{store}] «Готово до відправки»: {e}")
        prev, new = load(prev_root / store), load(new_root / store)
        if not prev or not new:
            print(f"[{store}] немає попередньої або нової версії фіду — пропущено")
            continue
        core, payload = plan(prev, new)
        off = sum(1 for v in core.values() if not v)
        print(f"[{store}] змінилась наявність: {len(core)} (знято {off}, повернуто {len(core) - off}); "
              f"разом із розмірами тих самих моделей до відправки: {len(payload)}")
        for ext, av in list(core.items())[:15]:
            print(f"    {ext}: {'→ в наявності' if av else '→ немає в наявності'}")
        if len(core) > MAX_CHANGES:
            print(f"::warning::[{store}] змін {len(core)} > {MAX_CHANGES} — підозріло, нічого не змінюю")
            continue
        if mode != "live" or not payload:
            continue
        status = model_status(new, payload) if store in HIDE_EMPTY_STORES else None
        if status:
            hid = sum(1 for v in status.values() if v == "not_on_display")
            print(f"[{store}] моделі без розмірів: ховаю {hid} позицій, показую {len(status) - hid}")
        stats, samples = send(token, payload, ready=store in READY_STORES, status=status)
        same = len(payload) - stats["ok"] - stats["not_found"] - stats["errors"]
        print(f"[{store}] змінено на Prom: {stats['ok']}, вже був правильний статус: {max(same, 0)}, "
              f"немає в магазині: {stats['not_found']}, помилок: {stats['errors']}")
        for s in samples:
            print("    ", s)
        if stats["errors"]:
            rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
