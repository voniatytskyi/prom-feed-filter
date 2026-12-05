#!/usr/bin/env python3
"""Ручне виправлення назви одного товару на Prom (RU і UA) з перевіркою: що стоїть одразу після запису."""
import json, os, sys, time, urllib.request
STORE = os.environ["STORE"]; TOKEN = os.environ[f"PROM_TOKEN_{STORE.upper()}"]
PID = int(os.environ["PID"]); RU = os.environ.get("NAME_RU", "").strip(); UK = os.environ.get("NAME_UK", "").strip()
API = "https://my.prom.ua/api/v1"
def call(method, path, body=None):
    req = urllib.request.Request(API + path, data=json.dumps(body).encode() if body is not None else None, method=method,
                                 headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
    raw = urllib.request.urlopen(req, timeout=60).read()
    return json.loads(raw) if raw.strip() else {}
def show(tag):
    p = call("GET", f"/products/{PID}")["product"]; u = call("GET", f"/products/translation/{PID}?lang=uk")
    print(f"{tag}: RU «{p['name']}» | UA «{(u.get('translation') or u).get('name')}» | різновид: {p.get('is_variation')} основний: {p.get('variation_base_id')}")
show("До")
if RU: print("edit RU:", call("POST", "/products/edit", [{"id": PID, "name": RU}]))
if UK: print("PUT UA:", call("PUT", "/products/translation", {"product_id": PID, "lang": "uk", "name": UK}))
show("Одразу після"); time.sleep(20); show("Через 20 с")
