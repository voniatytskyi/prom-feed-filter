#!/usr/bin/env python3
"""Опис і характеристики для карток VibeWear (у фід для імпорту Prom).

Вхід: SEO-назва VibeWear (журнал optimized_vibewear.json) + опис постачальника («Матеріал : …  Виробник : …») + розміри.
Вихід: params [(назва, значення)] у назвах характеристик Prom і description_ua / description_ru (HTML).
Ніяких «оригінал», «репліка», «копія», «в стилі».
"""
import html
import re

import keywords_gen as kg

CONTENT_VERSION = "content-v1"

COLOR_STEMS = [("чорн", "Чорний"), ("біл", "Білий"), ("сір", "Сірий"), ("графіт", "Сірий"), ("беж", "Бежевий"), ("пісочн", "Бежевий"),
    ("крем", "Бежевий"), ("коричн", "Коричневий"), ("шоколад", "Коричневий"), ("руд", "Рудий"), ("срібл", "Сріблястий"),
    ("золот", "Золотистий"), ("рож", "Рожевий"), ("пудр", "Рожевий"), ("син", "Синій"), ("блакит", "Блакитний"),
    ("зелен", "Зелений"), ("олив", "Оливковий"), ("хакі", "Хакі"), ("м'ят", "М'ятний"), ("черв", "Червоний"),
    ("бордо", "Бордовий"), ("молоч", "Молочний"), ("жовт", "Жовтий"), ("помаранч", "Помаранчевий"), ("фіолет", "Фіолетовий"),
    ("бузк", "Бузковий")]


def color_value(color):
    parts = [x for x in (color or "").lower().split("-") if x not in ("темно", "світло")]
    w = parts[0] if parts else ""
    return next((v for st, v in COLOR_STEMS if w.startswith(st)), "")


COLOR_NOUN = {  # колір із назви (мн.) → значення характеристики «Колір»
    "чорні": "Чорний", "білі": "Білий", "сірі": "Сірий", "бежеві": "Бежевий", "коричневі": "Коричневий", "сині": "Синій",
    "блакитні": "Блакитний", "зелені": "Зелений", "червоні": "Червоний", "рожеві": "Рожевий", "жовті": "Жовтий",
    "помаранчеві": "Помаранчевий", "фіолетові": "Фіолетовий", "бордові": "Бордовий", "оливкові": "Оливковий",
    "кремові": "Бежевий", "хакі": "Хакі", "срібні": "Сріблястий", "золоті": "Золотистий", "молочні": "Молочний",
    "пісочні": "Бежевий", "темно-сині": "Темно-синій", "графітові": "Сірий", "м'ятні": "М'ятний", "бузкові": "Бузковий",
}
GENDER = {"чоловічі": "Чоловіча", "жіночі": "Жіноча", "унісекс": "Унісекс"}
GENDER_RU = {"Чоловіча": "мужские", "Жіноча": "женские", "Унісекс": "унисекс"}
SHOE_TYPES = {"Кросівки", "Кеди", "Черевики", "Чоботи", "Уггі", "Сліпони", "Шльопанці", "Сандалі", "Туфлі", "Лофери",
              "Мокасини", "Босоніжки", "Дутики", "Мюлі", "Кросівки-сандалі"}
COUNTRY = [(r"в['’ʼ]?[єе]тнам|вьетнам|vietnam", "В'єтнам"), (r"китай|china", "Китай"), (r"туреч|турц|turkey", "Туреччина"),
           (r"[іи]?ндоне[зс]", "Індонезія"), (r"[іи]нд[іи]я", "Індія"), (r"україн|украин", "Україна"), (r"польщ|польш", "Польща")]
MAT = [(r"натуральн\w* шк[іi]р|натуральн\w* кож", "Натуральна шкіра", "натуральной кожи"),
       (r"еко[\s-]?шк[іi]р|эко[\s-]?кож|екошк|экокож|шт\w* кож|шт\w* шк", "Екошкіра", "экокожи"),
       (r"замш|suede", "Замша", "замши"), (r"нубук", "Нубук", "нубука"), (r"шк[іi]р|кож|leather", "Шкіра", "кожи"),
       (r"с[іi]тк|сетк|mesh", "Сітка", "сетки"), (r"текст|ткан|нейлон|nylon|cordura|кордур", "Текстиль", "текстиля"),
       (r"хутр|\bмех", "Хутро", "меха")]
# Орієнтовна відповідність розміру довжині устілки (см)
CM = {35: 22.5, 36: 23, 37: 23.5, 38: 24, 39: 25, 40: 25.5, 41: 26, 42: 26.5, 43: 27.5, 44: 28, 45: 29, 46: 29.5, 47: 30}


def supplier_fields(desc):
    t = html.unescape(re.sub(r"<[^>]+>", " ", desc or ""))
    m = re.search(r"Мат[еe]р[іи]ал\w*\s*:\s*(.*?)(?:Вироб|Произв|$)", t, re.I | re.S)
    mat = (m.group(1) if m else "").strip(" ,.;-")
    c = re.search(r"(?:Виробник|Производитель)\w*\s*:\s*([^\n<]{0,40})", t, re.I)
    ctext = c.group(1) if c else ""
    found = [v for pat, v in COUNTRY if re.search(pat, ctext, re.I)]
    country = found[0] if len(found) == 1 else ""   # «В'єтнам (по факту Китай)» — не вгадуємо
    mats = []
    for pat, ua, ru in MAT:
        if re.search(pat, mat, re.I) and not any(ua in x[0] or x[0] in ua for x in mats):
            mats.append((ua, ru))
    return mats, country


def season_of(p, mats, text):
    if p["season"] or "з хутром" in p["feats"] or "термо" in p["feats"] or any(m[0] == "Хутро" for m in mats):
        return ("Зима", "зимние", "зимові") if p["type"] == "Уггі" or "з хутром" in p["feats"] else ("Зима", "зимние", "зимові")
    if p["type"] in ("Шльопанці", "Сандалі", "Босоніжки", "Мюлі", "Кросівки-сандалі"):
        return ("Літо", "летние", "літні")
    if re.search(r"cordura|gore|gtx", text, re.I) or "водонепроникні" in p["feats"]:
        return ("Весна/Осінь", "демисезонные", "демісезонні")
    if p["type"] in SHOE_TYPES:
        return ("Весна/Осінь", "демисезонные", "демісезонні")
    return ("", "", "")


def size_line(sizes, lang):
    nums = sorted({int(float(s.replace(",", "."))) for s in sizes if re.fullmatch(r"\d{2}([.,]5)?", s.strip())})
    nums = [n for n in nums if n in CM]
    if not nums:
        return ""
    pairs = "; ".join(f"{n} = {str(CM[n]).replace('.', ',')} см" for n in nums)
    return (f"Орієнтовна довжина устілки: {pairs}." if lang == "ua" else f"Ориентировочная длина стельки: {pairs}.")


def build(name_uk, name_ru, supplier_desc, sizes):
    p = kg.parse(name_uk, name_ru)
    if not p or not p["brand"]:
        return None
    mats, country = supplier_fields(supplier_desc)
    text = f"{name_uk} {supplier_desc}"
    season, season_ru, season_ua_adj = season_of(p, mats, text)
    shoes = p["type"] in SHOE_TYPES
    params = [("Виробник", p["brand"])]
    if shoes:
        params.append(("Вид взуття", p["type"]))
    if p["gender"] in GENDER:
        params.append(("Стать", GENDER[p["gender"]]))
    if season:
        params.append(("Сезон", season))
    col = color_value(p["color"])
    if col:
        params.append(("Колір", col))
    upper = [m[0] for m in mats if m[0] != "Хутро"]
    if upper:
        params.append(("Матеріал верху" if shoes else "Матеріал", "/".join(upper)))
    if any(m[0] == "Хутро" for m in mats) or "з хутром" in p["feats"]:
        params.append(("Матеріал підкладки", "Хутро"))
    if country:
        params.append(("Країна виробник", country))
    if p["type"] in ("Кросівки", "Кеди"):
        params.append(("Застібка", "Шнурівка"))
    params.append(("Стан", "Новий"))
    params.append(("Вікова група", "Доросла"))

    title_ua = f"{p['type']} {p['brand']} {p['model']}".strip()
    title_ru = f"{p['type_ru']} {p['brand']} {p['model']}".strip()
    up = [m for m in mats if m[0] != "Хутро"]
    mat_ua = ", ".join(m[0].lower() for m in up)
    mat_ru = ", ".join(m[1] for m in up)
    who_ua = {"чоловічі": "для чоловіків", "жіночі": "для жінок", "унісекс": "для чоловіків і жінок"}.get(p["gender"], "")
    who_ru = {"чоловічі": "для мужчин", "жіночі": "для женщин", "унісекс": "для мужчин и женщин"}.get(p["gender"], "")
    warm = "з хутром" in p["feats"] or "термо" in p["feats"] or any(m[0] == "Хутро" for m in mats)
    wet = "водонепроникні" in p["feats"] or bool(re.search(r"gore|gtx|cordura", name_uk, re.I))

    head_ua = " ".join(x for x in [season_ua_adj, p["type"].lower(), who_ua] if x)
    head_ru = " ".join(x for x in [season_ru, p["type_ru"].lower(), who_ru] if x)
    if not shoes:
        head_ua, head_ru = (who_ua and f"{p['type'].lower()} {who_ua}"), (who_ru and f"{p['type_ru'].lower()} {who_ru}")
    ua = [f"<p><b>{html.escape(title_ua)}</b>{' — ' + head_ua if head_ua else ''}.{' Колір: ' + p["color"] + '.' if col and p["color"] else ''}</p>"]
    ru = [f"<p><b>{html.escape(title_ru)}</b>{' — ' + head_ru if head_ru else ''}.{' Цвет: ' + p['color_ru'] + '.' if col and p['color_ru'] else ''}</p>"]

    b_ua, b_ru = [], []
    if mat_ua:
        b_ua.append(f"Матеріал верху: {mat_ua}." if shoes else f"Матеріал: {mat_ua}.")
        b_ru.append(f"Верх выполнен из {mat_ru}." if shoes else f"Изготовлено из {mat_ru}.")
    if warm:
        b_ua.append("Всередині утеплення, тож ноги лишаються в теплі навіть у мороз.")
        b_ru.append("Внутри утепление, поэтому ногам тепло даже в мороз.")
    if wet:
        b_ua.append("Матеріал верху краще тримає вологу, ніж звичайний текстиль, — зручно в сльоту.")
        b_ru.append("Материал верха лучше держит влагу, чем обычный текстиль, — удобно в слякоть.")
    if shoes:
        if season == "Зима":
            b_ua.append("Пасують до пуховика, парки, джинсів і теплих спортивних штанів.")
            b_ru.append("Подходят к пуховику, парке, джинсам и теплым спортивным штанам.")
        elif season == "Літо":
            b_ua.append("Легка модель на літо: для міста, відпочинку й поїздок.")
            b_ru.append("Легкая модель на лето: для города, отдыха и поездок.")
        else:
            b_ua.append("Універсальна пара на щодень: пасує до джинсів, карго, спортивних костюмів і легких курток.")
            b_ru.append("Универсальная пара на каждый день: подходит к джинсам, карго, спортивным костюмам и легким курткам.")
    if b_ua:
        ua.append("<p>" + " ".join(b_ua) + "</p>")
        ru.append("<p>" + " ".join(b_ru) + "</p>")
    if shoes:
        nums = sorted({int(float(x.replace(",", "."))) for x in sizes if re.fullmatch(r"\d{2}([.,]5)?", x.strip())})
        if nums:
            rng = f"{nums[0]}–{nums[-1]}" if len(nums) > 1 else str(nums[0])
            ua.append(f"<p>{'Розміри' if len(nums) > 1 else 'Розмір'}: {rng}. {size_line(sizes, 'ua')} Не впевнені з розміром — напишіть довжину стопи, підкажемо.</p>")
            ru.append(f"<p>{'Размеры' if len(nums) > 1 else 'Размер'}: {rng}. {size_line(sizes, 'ru')} Не уверены с размером — напишите длину стопы, подскажем.</p>")
    ua.append(("<p>✔ Примірка на Новій пошті перед оплатою.<br>✔ Не підійшов розмір — обміняємо або повернемо гроші.<br>" if shoes else
               "<p>✔ Огляд на Новій пошті перед оплатою.<br>✔ Не сподобалося — повернемо гроші.<br>")
              +
              "✔ Відправка Новою поштою по всій Україні.</p>")
    ru.append(("<p>✔ Примерка на Новой почте перед оплатой.<br>✔ Не подошел размер — обменяем или вернем деньги.<br>" if shoes else
               "<p>✔ Осмотр на Новой почте перед оплатой.<br>✔ Не понравилось — вернем деньги.<br>")
              +
              "✔ Отправка Новой почтой по всей Украине.</p>")
    return {"params": params, "description_ua": "".join(ua), "description_ru": "".join(ru)}


# ---------- Вбудовування у фід (filter_feeds.process) ----------
ENRICH_STORES = {"vibewear"}       # магазини, у фід яких додаються характеристики
DESC_IN_FEED = set()               # магазини, у фід яких додається ще й опис (якщо імпорт оновлює «Опис»)
_ITEM = re.compile(r"<(item|offer)\b[^>]*>.*?</\1>", re.S)


def _journal(store):
    import json
    from pathlib import Path
    p = Path(f"optimized_{store}.json")
    return json.loads(p.read_text(encoding="utf-8"))["items"] if p.exists() else {}


def enrich(xml, store):
    """Додає <param> (і за потреби опис) у товари фіду магазину. Повертає (xml, скільки моделей доповнено)."""
    if store not in ENRICH_STORES:
        return xml, 0
    journal = _journal(store)
    groups = {}
    for m in _ITEM.finditer(xml):
        it = m.group(0)
        iid = re.search(r'\bid="([^"]+)"', it)
        g = re.search(r'group_id="([^"]+)"', it)
        key = g.group(1) if g else (iid.group(1) if iid else "")
        d = groups.setdefault(key, {"ids": [], "sizes": [], "desc": ""})
        if iid:
            d["ids"].append(iid.group(1))
        d["sizes"] += re.findall(r'<param name="Розмір"[^>]*>([^<]*)<', it)
        if not d["desc"]:
            dm = re.search(r"<description>(.*?)</description>", it, re.S)
            d["desc"] = html.unescape(dm.group(1)) if dm else ""
    built = {}
    for key, d in groups.items():
        j = next((journal[i] for i in d["ids"] if i in journal), None)
        if j and j.get("name_uk") and j.get("name_ru"):
            r = build(j["name_uk"], j["name_ru"], d["desc"], d["sizes"])
            if r:
                built[key] = r

    def repl(m):
        it = m.group(0)
        iid = re.search(r'\bid="([^"]+)"', it)
        g = re.search(r'group_id="([^"]+)"', it)
        r = built.get(g.group(1) if g else (iid.group(1) if iid else ""))
        if not r:
            return it
        have = set(re.findall(r'<param name="([^"]+)"', it))
        add = "".join(f'<param name="{html.escape(k)}">{html.escape(v)}</param>\n' for k, v in r["params"] if k not in have)
        if store in DESC_IN_FEED:
            it = re.sub(r"<description>.*?</description>", "", it, flags=re.S)
            add += (f"<description>{html.escape(r['description_ru'])}</description>\n"
                    f"<description_ua>{html.escape(r['description_ua'])}</description_ua>\n")
        tag = m.group(1)
        return it[: -len(f"</{tag}>")] + add + f"</{tag}>"

    return _ITEM.sub(repl, xml), len(built)
