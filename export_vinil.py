#!/usr/bin/env python3
"""Лише читання: експорт товарів фіду vinil (плівки, алькантара, павербанки) з магазину —
назва, опис і пошукові запити обома мовами + дані фіду. → reports/vinil_export_<store>.json"""
import json
import time
import urllib.request
from pathlib import Path

import rename_report as rr


def api(path):
    for i in range(4):
        try:
            return json.loads(rr.get(f"{rr.API}{path}", auth=True))
        except Exception:  # noqa: BLE001
            time.sleep(3 * (i + 1))
    return {}


def main():
    feed = rr.load_vinil_models()
    store = rr.load_store()
    out = []
    for ext, m in feed.items():
        p = store.get(ext)
        if not p:
            continue
        ru = api(f"/products/{p['id']}").get("product", {})
        uk = api(f"/products/translation/{p['id']}?lang=uk")
        uk = uk.get("translation", uk)
        out.append({"ext": ext, "prom_id": p["id"], "status": p["status"], "feed_name": m["name"], "cat": m["cat"],
                    "params": m["params"], "size": m["size"],
                    "name_ru": ru.get("name"), "desc_ru": ru.get("description"), "kw_ru": ru.get("keywords"),
                    "name_uk": uk.get("name"), "desc_uk": uk.get("description"), "kw_uk": uk.get("keywords"),
                    "group": ru.get("group", {}).get("name") if isinstance(ru.get("group"), dict) else None,
                    "price": ru.get("price"), "presence": ru.get("presence")})
        time.sleep(0.1)
    Path(f"reports/vinil_export_{rr.STORE}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[{rr.STORE}] у фіді vinil: {len(feed)}, у магазині: {len(out)}")


if __name__ == "__main__":
    main()
