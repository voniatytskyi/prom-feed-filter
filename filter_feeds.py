#!/usr/bin/env python3
"""
Фільтр фідів постачальників для кількох магазинів (VibeWear, Nana-moda, Vintex).

Підтримує формати: EasyDrop (<shop><catalog><items><item>) і YML (<yml_catalog>…<offers><offer>).
Кожен рядок секрету FEEDS / файлу feeds.txt:  «магазин/назва посилання»
(старий формат без магазину «назва посилання» теж працює — файл кладеться в корінь).

Що робить:
  1. Завантажує кожен фід із feeds.txt.
  2. Вирізає товари з уцінкою / браком / нюансом / дефектом / розпаровкою, б/у
     та товари 18+:
       - у назві, описі чи будь-якому параметрі (наприклад «Розмір = 41 уцінка»),
       - за службовими кодами постачальника (lot820-…, LOT: 3088-…, Rzp127-…),
       - якщо категорія постачальника називається «Уцінка…», «Брак», «18+» тощо.
     Фрази на кшталт «без потертості», «без браку» НЕ вважаються браком;
     «Unisex/унісекс» не вважається секс-товаром.
     Звичайні розпродажі (SALE, «Розпродаж») НЕ чіпаються.
  3. Записує очищений фід у папку output/ (той самий формат, решта тексту без змін)
     і звіт removed_<name>.csv з переліком вирізаних товарів.

Захист від збоїв: якщо постачальник віддав порожній/битий файл або фільтр
вирізав би підозріло багато товарів, старий очищений фід НЕ перезаписується —
інакше Prom міг би масово зняти товари з продажу.

Запуск:  python filter_feeds.py            (потрібен лише Python 3.8+, без бібліотек)
         python filter_feeds.py --local f.xml   (перевірка на локальному файлі)
"""
import content_gen
import argparse
import csv
import datetime
import json
import html
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
FEEDS_FILE = BASE / "feeds.txt"
OUT_DIR = BASE / "output"

# --- Правила -----------------------------------------------------------------
# Початок слова (кирилиця/латиниця), щоб не ловити шматки інших слів.
_W = r"(?:^|[^а-яіїєґёa-z])"
# «клей» = сліди клею (уцінка). Перевіряється лише в назві й характеристиках
# (в описах плівок «з акриловим клеєм» — це властивість товару). Лише окреме слово: «самоклеюча», «клейка основа», «клеїться» не чіпаємо.
_GLUE = r"кле(?:й|ю|єм|ем|я)(?![а-яіїєґёa-z])"
# плями й відсутні устілки = уцінка («плямистий» — це візерунок, не чіпаємо)
_DEFECT = r"плям(?!ист)|пятн(?!ист)|(?:не\s+ма(?:є|ють)|без|немає)\s+устіл|(?:нет|без)\s+стел[ье]к"
BAD_WORDS = re.compile(
    _W + r"(уцін|уцен|брак|дефект|нюанс|некондиц|пошкодж|повреж|розпар|распар|"
    r"б/у|вживан|секонд|секс|sex\b|інтим|интим|еротик|эротик|18\+|" + _GLUE + "|" + _DEFECT + r")",
    re.I,
)
# В описах — лише однозначні слова: фрази на кшталт «приховує дефекти пластику»
# трапляються у звичайних рекламних текстах і не означають брак товару.
BAD_DESC = re.compile(
    _W + r"(уцін|уцен|брак|розпар|распар|б/у|вживан|секонд|секс|sex\b|інтим|интим|еротик|эротик|18\+)",
    re.I,
)
BAD_CATEGORY = re.compile(_W + r"(уцін|уцен|брак|розпар|секс|sex\b|інтим|интим|18\+)", re.I)
# Службові коди постачальника для уцінки та розпарок: «lot820-…», «LOT: 3088-…», «Rzp127-…».
# Слово LOT у назві моделі (Nike x Off-White «LOT 30:50», CLOT, Merlot) НЕ чіпаємо.
BAD_CODE = re.compile(r"^\s*(lot|rzp)\s*:?\s*\d", re.I)       # у коді товару
BAD_CODE_NAME = re.compile(r"^\s*(lot\s*:\s*\d|rzp\s*:?\s*\d)", re.I)  # у назві: «LOT: 3088 …»
NEGATIONS = re.compile(r"без\s+(?:(?:слід\w*|следо\w*|залишк\w*|остатк\w*)\s+)?(потертост\w*|дефект\w*|брак\w*|нюанс\w*|кле\w*)", re.I)

# Додаткові правила з файлу exclude_rules.txt (бренди зі скаргами, ознаки копій, конкретні коди)
RULES_FILE = BASE / "exclude_rules.txt"
CODE_TAIL = re.compile(r"(\d+)\s*$")


def load_rules():
    codes, brands, phrases, items = set(), [], [], []
    if not RULES_FILE.exists():
        return codes, brands, phrases, items
    for raw in RULES_FILE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        kind, value = (s.strip() for s in line.split(":", 1))
        if not value:
            continue
        if kind == "code":
            codes.add(value.lower())
        elif kind == "brand":
            brands.append(re.compile(value, re.I))
        elif kind == "phrase":
            phrases.append(re.compile(value, re.I))
        elif kind == "item":
            items.append(re.compile(value, re.I))
    return codes, brands, phrases, items


EX_CODES, EX_BRANDS, EX_PHRASES, EX_ITEMS = load_rules()


GENERIC_CAT_WORDS = re.compile(r"літо|зима|sale|сумки|bags|взуття|одяг|premium|lux", re.I)
LETTERS = re.compile(r"[a-zа-яіїєґё]", re.I)


def is_brand_category(cat: str, brand_re) -> bool:
    """Категорія присвячена лише цьому бренду («Gucci», «💎HERMES💎», «ЛІТО HERMES»),
    а не змішана («•Hérmes • PRADA • GUCCI • CELINE •»)."""
    if not brand_re.search(cat):
        return False
    rest = GENERIC_CAT_WORDS.sub(" ", brand_re.sub(" ", cat))
    return not LETTERS.search(rest)


def extra_reason(name: str, code: str, desc: str, cat: str = "") -> str:
    tail = CODE_TAIL.search(code)
    if code.lower() in EX_CODES or (tail and tail.group(1) in EX_CODES):
        return f"у списку виключень: {code}"
    for r in EX_BRANDS:
        if r.search(name):
            return f"бренд зі скаргою: {r.search(name).group(0)}"
        # Назви на кшталт «Chep Beige», «Trainer High» без бренду — бренд видно лише з категорії
        if cat and is_brand_category(cat, r):
            return f"бренд зі скаргою (категорія): {cat}"
    for r in EX_PHRASES:
        m = r.search(name) or r.search(desc)
        if m:
            return f"ознака копії: {m.group(0).strip()}"
    for r in EX_ITEMS:  # тип товару: шукається лише в назві та категорії, не в описі
        m = r.search(name) or (cat and r.search(cat))
        if m:
            return f"виключений тип товару: {m.group(0).strip()}"
    return ""

# Запобіжники
MIN_ITEMS = 1000          # фіди EasyDrop: менше товарів — вважаємо, що файл битий
MIN_ITEMS_SMALL = 50      # інші (невеликі) фіди, напр. vinil-aksesuar
MAX_REMOVED_SHARE = 0.15  # вирізали б більше 15% — щось не так, не публікуємо

ITEM_RE = re.compile(r"[ \t]*<(item|offer)\b[^>]*>.*?</\1>[ \t]*\r?\n?", re.S)
CAT_RE = re.compile(r'<category\s+id="([^"]+)"[^>]*>(.*?)</category>', re.S)
TAG_RE = {t: re.compile(rf"<{t}>(.*?)</{t}>|<{t}\s[^>]*>(.*?)</{t}>", re.S)
          for t in ("name", "name_ua", "categoryId", "vendorCode", "description", "description_ua")}
PARAM_RE = re.compile(r"<param\b[^>]*>(.*?)</param>", re.S)
ATTR_ID = re.compile(r'<(?:item|offer)\b[^>]*?\bid="([^"]*)"')
ATTR_ID_ALL = ATTR_ID


def clean(text: str) -> str:
    return NEGATIONS.sub(" ", html.unescape(text or ""))


def first(tag: str, block: str) -> str:
    m = TAG_RE[tag].search(block)
    return html.unescape(m.group(1) if m.group(1) is not None else m.group(2)).strip() if m else ""


def reason(block: str, bad_cats: dict, cats: dict = None) -> str:
    """Повертає причину видалення або '' якщо товар залишається."""
    cat_id = first("categoryId", block)
    if cat_id in bad_cats:
        return f"категорія: {bad_cats[cat_id]}"
    name = " ".join(x for x in (first("name", block), first("name_ua", block)) if x)
    code = first("vendorCode", block)
    if BAD_CODE.search(code) or BAD_CODE_NAME.search(name):
        return f"службовий код: {code}"
    if BAD_WORDS.search(clean(name)):
        return "назва"
    for p in PARAM_RE.findall(block):
        if BAD_WORDS.search(clean(p)):
            return f"параметр: {html.unescape(p).strip()}"
    desc = " ".join(x for x in (first("description", block), first("description_ua", block)) if x)
    if BAD_DESC.search(clean(desc)):
        return "опис"
    return extra_reason(name, code, html.unescape(desc), (cats or {}).get(cat_id, ""))


# --- Власні товари магазину -----------------------------------------------------
# Prom видаляє товари, яких немає у файлі імпорту. Товарів, доданих вручну, у постачальника
# немає, тому вони описані в own_items/<магазин>/<фід>.xml і додаються до очищеного фіду.
# Ціну, наявність і кількість беремо з Prom, щоб імпорт не скасовував зміни з кабінету
# і не повертав у продаж уже проданий товар.
OWN_DIR = BASE / "own_items"
OWN_API = "https://my.prom.ua/api/v1/products/by_external_id/"
PRICE_TAG = re.compile(r"<price>[^<]*</price>")


def fetch_own(ext_id: str, store: str):
    """Поточний товар із Prom або None (немає ключа, товару чи зв'язку)."""
    token = os.environ.get(f"PROM_TOKEN_{store.upper()}", "").strip()
    if not token:
        return None
    try:
        req = urllib.request.Request(OWN_API + urllib.parse.quote(ext_id, safe=""),
                                     headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(req, timeout=60) as r:
            p = json.load(r).get("product")
        # видалений імпортом товар має повернутися, тому його стан не переносимо у фід
        return None if not p or p.get("status") == "deleted" else p
    except Exception as e:  # noqa: BLE001 — фід публікується й без свіжих даних
        print(f"::warning::[{store}] власний товар {ext_id}: не прочитано з Prom: {e}")
        return None


def own_items(name: str, prev_xml: str = ""):
    """Повертає (категорії, товари) власного файлу для фіду «магазин/фід»."""
    path = OWN_DIR / f"{name}.xml"
    if not path.exists():
        return "", []
    text = path.read_text(encoding="utf-8")
    prev = {ATTR_ID.search(m.group(0)).group(1): m.group(0)
            for m in ITEM_RE.finditer(prev_xml) if ATTR_ID.search(m.group(0))}
    blocks = []
    for m in ITEM_RE.finditer(text):
        block = m.group(0)
        ext_id = ATTR_ID.search(block).group(1)
        p = fetch_own(ext_id, Path(name).parent.name)
        if p:
            if p.get("price"):
                block = PRICE_TAG.sub(f"<price>{round(float(p['price']), 2):.12g}</price>", block, count=1)
            qty = p.get("quantity_in_stock")
            if p.get("presence") != "available" or qty == 0:
                block = mark_unavailable(block)
            elif qty is None:
                block = QTY_TAG.sub("", block)
            else:
                block = QTY_TAG.sub(f"<quantity_in_stock>{qty}</quantity_in_stock>", block)
        elif ext_id in prev:  # Prom не відповів — лишаємо останні відомі ціну й наявність
            block = prev[ext_id]
        blocks.append(block)
    return "".join(m.group(0) for m in CAT_LINE_RE.finditer(text)), blocks


def add_own(xml: str, cats: str, blocks: list) -> str:
    if not blocks:
        return xml
    i = max(xml.rfind("</items>"), xml.rfind("</offers>"))
    if i < 0:
        return xml
    xml = xml[:i] + "".join(blocks) + xml[i:]
    return xml.replace("</categories>", cats + "</categories>", 1)


def filter_feed(xml: str, prev_xml: str = "", state: dict = None, own: tuple = ("", [])):
    cats = {cid: html.unescape(n).strip() for cid, n in CAT_RE.findall(xml)}
    bad_cats = {cid: n for cid, n in cats.items() if BAD_CATEGORY.search(n)}
    removed, total = [], 0

    def repl(m):
        nonlocal total
        total += 1
        block = m.group(0)
        why = reason(block, bad_cats, cats)
        if why:
            idm = ATTR_ID.search(block)
            removed.append({
                "id": idm.group(1) if idm else "",
                "vendorCode": first("vendorCode", block),
                "name": first("name", block),
                "reason": why,
            })
            return ""
        return block

    out = add_own(ITEM_RE.sub(repl, xml), *own)
    tomb, new_state = tombstones(out, prev_xml, state or {})
    if tomb:
        i = max(out.rfind("</items>"), out.rfind("</offers>"))
        out = out[:i] + "".join(tomb) + out[i:]
    filter_feed.last_state = new_state
    filter_feed.last_tombs = len(tomb)
    return drop_empty_categories(out), total, removed


# --- Зниклі товари ------------------------------------------------------------
# EasyDrop не ставить проданому товару «немає в наявності», а просто прибирає його з файлу.
# Часті оновлення Prom (раз на 4 год) не чіпають товари, яких немає у файлі, а правило
# «немає у файлі → Приховані» спрацьовує лише під час повного імпорту раз на добу.
# Тому товар, що зник, ще KEEP_DAYS днів лишається у фіді з наявністю «ні» і кількістю 0 —
# так Prom знімає його з продажу на найближчому оновленні.
KEEP_DAYS = 7
AVAIL_ATTR = re.compile(r'(<(?:item|offer)\b[^>]*\bavailable=")[^"]*(")')
CLOSE_RE = re.compile(r"</(item|offer)>\s*$")
AVAIL_TAG = re.compile(r"<available>[^<]*</available>")
QTY_TAG = re.compile(r"<quantity_in_stock>[^<]*</quantity_in_stock>")


def mark_unavailable(block: str) -> str:
    block = AVAIL_ATTR.sub(r"\1false\2", block, count=1)
    if AVAIL_TAG.search(block):
        block = AVAIL_TAG.sub("<available>false</available>", block)
    if QTY_TAG.search(block):
        block = QTY_TAG.sub("<quantity_in_stock>0</quantity_in_stock>", block)
    else:
        block = CLOSE_RE.sub(lambda m: f"<quantity_in_stock>0</quantity_in_stock></{m.group(1)}>\n", block.rstrip()) 
    if not block.endswith("\n"):
        block += "\n"
    return block


def tombstones(new_out: str, prev_xml: str, state: dict):
    """Повертає (блоки зниклих товарів з наявністю «ні», новий стан {id: дата_зникнення})."""
    if not prev_xml:
        return [], {}
    today = datetime.date.today()
    new_ids = set(ATTR_ID_ALL.findall(new_out))
    cats = {cid: html.unescape(n).strip() for cid, n in CAT_RE.findall(prev_xml)}
    tomb, new_state = [], {}
    for m in ITEM_RE.finditer(prev_xml):
        block = m.group(0)
        idm = ATTR_ID.search(block)
        if not idm or idm.group(1) in new_ids:
            continue
        # товар, який щойно додали в exclude_rules.txt, не тримаємо: він має зникнути з фіду одразу
        if extra_reason(first("name", block), first("vendorCode", block), "", cats.get(first("categoryId", block), "")):
            continue
        iid = idm.group(1)
        gone_since = state.get(iid, today.isoformat())
        if (today - datetime.date.fromisoformat(gone_since)).days >= KEEP_DAYS:
            continue
        new_state[iid] = gone_since
        tomb.append(mark_unavailable(block))
    return tomb, new_state


CAT_LINE_RE = re.compile(r'[ \t]*<category\s+id="([^"]+)"([^>]*)>.*?</category>[ \t]*\r?\n?', re.S)
PARENT_RE = re.compile(r'parentId="([^"]+)"')
CATID_RE = re.compile(r"<categoryId>\s*([^<\s]+)\s*</categoryId>")


def drop_empty_categories(xml: str) -> str:
    """Прибирає категорії, у яких не лишилося жодного товару («Уцінка», «Gucci» тощо),
    щоб Prom не створював порожні групи. Батьківські категорії непорожніх груп лишаються."""
    parents = {cid: (PARENT_RE.search(attrs) or [None, None])[1] for cid, attrs in CAT_LINE_RE.findall(xml)}
    keep = set()
    for cid in set(CATID_RE.findall(xml)):
        while cid and cid not in keep:
            keep.add(cid)
            cid = parents.get(cid)
    return CAT_LINE_RE.sub(lambda m: m.group(0) if m.group(1) in keep else "", xml)


def download(url: str, tries: int = 3) -> str:
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "feed-filter/1.0"})
            with urllib.request.urlopen(req, timeout=300) as r:
                return r.read().decode("utf-8")
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(10 * (i + 1))
    raise RuntimeError(f"не вдалося завантажити фід: {last}")


def read_feeds():
    # На GitHub посилання з ключами лежать у секреті FEEDS (той самий формат, що й feeds.txt),
    # щоб вони не потрапили у публічний репозиторій.
    # FEEDS_OVERRIDE (необов'язковий секрет) — рядки в тому самому форматі; рядок з тим самим
    # «магазин/назва» замінює посилання з FEEDS, новий — додається. Так можна змінити посилання
    # одного магазину, не переписуючи весь секрет FEEDS.
    text = os.environ.get("FEEDS") or FEEDS_FILE.read_text(encoding="utf-8")
    text += "\n" + os.environ.get("FEEDS_OVERRIDE", "")
    feeds = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, url = line.split(None, 1)
        feeds[key.strip("/")] = url.strip()
    return list(feeds.items())


def process(name: str, xml: str) -> bool:
    """name — «магазин/фід» (файли в output/магазин/) або просто «фід» (у корені output/)."""
    folder = OUT_DIR / Path(name).parent
    base = Path(name).name
    prev_path = folder / f"{base}.xml"
    state_path = folder / f"missing_{base}.json"
    prev_xml = prev_path.read_text(encoding="utf-8") if prev_path.exists() else ""
    try:
        state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    except ValueError:
        state = {}
    out, total, removed = filter_feed(xml, prev_xml, state, own_items(name, prev_xml))
    share = len(removed) / total if total else 1
    print(f"[{name}] товарів: {total}, вирізано: {len(removed)} ({share:.1%}), "
          f"зниклих з наявністю «ні»: {filter_feed.last_tombs}")

    min_items = MIN_ITEMS if "easydrop" in base else MIN_ITEMS_SMALL
    if total < min_items or ("</items>" not in out and "</offers>" not in out):
        print(f"[{name}] ПОМИЛКА: фід виглядає неповним — старий файл залишено без змін")
        return False
    if share > MAX_REMOVED_SHARE:
        print(f"[{name}] ПОМИЛКА: вирізано понад {MAX_REMOVED_SHARE:.0%} — перевірте правила, старий файл залишено")
        return False

    store = Path(name).parent.name
    if base.startswith("easydrop"):
        try:
            out, n = content_gen.enrich(out, store)
            if n:
                print(f"[{name}] характеристики додано для {n} моделей")
        except Exception as e:  # noqa: BLE001 — без характеристик фід усе одно публікується
            print(f"::warning::[{name}] характеристики не додано: {e}")

    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / f"{base}.xml.tmp"
    tmp.write_text(out, encoding="utf-8")
    os.replace(tmp, prev_path)  # атомарна заміна: Prom ніколи не бачить напівзаписаний файл

    state_path.write_text(json.dumps(filter_feed.last_state, ensure_ascii=False, indent=0), encoding="utf-8")

    with open(folder / f"removed_{base}.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["id", "vendorCode", "name", "reason"], delimiter=";")
        w.writeheader()
        w.writerows(removed)
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", help="перевірити фільтр на локальному XML-файлі")
    ap.add_argument("--min-items", type=int, default=None)
    ap.add_argument("--max-share", type=float, default=None)
    args = ap.parse_args()

    global MIN_ITEMS, MIN_ITEMS_SMALL, MAX_REMOVED_SHARE
    if args.min_items is not None:
        MIN_ITEMS = MIN_ITEMS_SMALL = args.min_items
    if args.max_share is not None:
        MAX_REMOVED_SHARE = args.max_share

    if args.local:
        ok = process(Path(args.local).stem + "_filtered", Path(args.local).read_text(encoding="utf-8"))
        sys.exit(0 if ok else 1)

    ok_all = True
    cache = {}  # один і той самий фід постачальника завантажується лише раз на запуск
    for name, url in read_feeds():
        try:
            if url not in cache:
                cache[url] = download(url)
            ok_all &= process(name, cache[url])
        except Exception as e:  # noqa: BLE001
            print(f"[{name}] ПОМИЛКА: {e} — старий файл залишено")
            ok_all = False
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
