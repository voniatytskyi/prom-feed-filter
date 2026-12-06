#!/usr/bin/env python3
"""Автоматичний розбір назв «переглянути/вручну» у компактні AI-рядки (для ai_compact.py).

Розбирає назву постачальника на тип, стать, бренд, модель (латиниця/цифри), колір і особливості (словник ai_compact).
Назви, які не вдалося розібрати повністю, йдуть у reports/ai_left_<store>.txt — їх доробляю вручну.
Використання: python ai_auto.py vibewear  → reports/ai_auto_<store>.txt
"""
import json
import re
import sys
from pathlib import Path

import seo_names as sn
from ai_compact import TYPES, WORDS, tr_color_word, COLOR_STEMS

TYPE_WORDS = {  # словоформи → тип
    "кросівки": "Кросівки", "кроссовки": "Кросівки", "кеди": "Кеди", "кеды": "Кеди", "черевики": "Черевики", "ботинки": "Черевики",
    "чоботи": "Чоботи", "уггі": "Уггі", "угги": "Уггі", "сліпони": "Сліпони", "шльопанці": "Шльопанці", "шльопки": "Шльопанці",
    "сандалі": "Сандалі", "туфлі": "Туфлі", "лофери": "Лофери", "мокасини": "Мокасини", "босоніжки": "Босоніжки", "тапочки": "Тапочки",
    "дутики": "Дутики", "мюлі": "Мюлі", "окуляри": "Окуляри", "штани": "Штани", "шорти": "Шорти", "джинси": "Джинси",
    "сумка": "Сумка", "сумочка": "Сумка", "футболка": "Футболка", "кофта": "Кофта", "куртка": "Куртка", "шапка": "Шапка", "кепка": "Кепка",
    "панама": "Панама", "косметичка": "Косметичка", "ключниця": "Ключниця", "візитниця": "Візитниця", "картхолдер": "Картхолдер",
    "сорочка": "Сорочка", "худі": "Худі", "шопер": "Шопер", "барсетка": "Барсетка", "валіза": "Валіза", "шкарпетки": "Шкарпетки",
    "гаманець": "Гаманець", "кошелек": "Гаманець", "ремінь": "Ремінь", "ремень": "Ремінь", "рюкзак": "Рюкзак", "клатч": "Клатч",
    "чохол": "Чохол", "костюм": "Костюм", "світшот": "Світшот", "пуховик": "Пуховик", "шарф": "Шарф", "жилет": "Жилет",
    "лонгслів": "Лонгслів", "брелок": "Брелок", "пакет": "Пакет", "портмоне": "Портмоне", "вітровка": "Вітровка",
    "гаманець-візитниця": "Гаманець-візитниця", "сумка-шопер": "Сумка-шопер", "сумка-клатч": "Сумка-клатч", "сумка-рюкзак": "Сумка-рюкзак",
    "клатч-гаманець": "Клатч-гаманець", "тревел-кейс": "Тревел-кейс", "поясна": None,
}
GENDER_W = {"жіночий": "ж", "жіноча": "ж", "жіночі": "ж", "жіночій": "ж", "чоловічий": "ч", "чоловіча": "ч", "чоловічі": "ч", "унісекс": "у",
            "дитячі": None}
DROP = {"якість", "є", "есть", "lux", "premium", "люкс", "топ", "новинка", "хіт", "+", "&"}
FEAT_EXTRA = {  # ua → ru
    "великий": "большой", "подвійний": "двойной", "гладкий": "гладкий", "напис": "надпись", "книжка": "книжка", "конверт": "конверт",
    "овал": "овал", "стеганий": "стеганый", "фірмовій": "фирменной", "коробці": "коробке", "полоскою": "полоской", "моногам": "монограмма",
    "моногама": "монограмма", "монограма": "монограмма", "клітка": "клетка", "логотип": "логотип", "буква": "буква", "текстиль": "текстиль",
    "магнітна": "магнитная", "коробка": "коробка", "магніт": "магнит", "середній": "средний", "маленька": "маленькая",
    "шкіра": "кожа", "еко-шкіра": "эко-кожа", "екошкіра": "экокожа", "замша": "замша", "хутро": "мех", "термо": "термо",
}
WORDS.update(FEAT_EXTRA)
FEMN = {"великий": "велика", "подвійний": "подвійна", "гладкий": "гладка", "стеганий": "стегана", "маленький": "маленька"}


def parse(src, cat, sizes):
    s = sn.fix_scripts(src)
    s = re.sub(r"[\U0001F300-\U0001FAFF☀-➿⭐️ \xa0]", " ", s)
    s = re.sub(r"\(([а-яіїєґ]+)\s*[/\\-]\s*([а-яіїєґ]+)\)", lambda m: f" {m.group(1).rstrip('о')}о-{m.group(2)} ", s, flags=re.I)  # (біло/жовті)
    s = re.sub(r"\(([а-яіїєґ]+)\)", r" \1 ", s, flags=re.I)                 # (чорні)
    s = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", s)
    s = re.sub(r"\bno\s*brand\b|\bбезбренд\b|\bне бренд\b", " ", s, flags=re.I)
    s = re.sub(r"(?<=\d)([АВЕКМНОРСТХаеорсх])\b", lambda m: m.group(1).translate(sn.HOMO), s)   # «1906А» → «1906A»
    s = re.sub(r"\b(?:люксова|люкс)\s+якість\b|\bвеликан\b|\bмаломір\w*|\bбільшомір\w*|\*?оріг\w*\*?|[•*!]+", " ", s, flags=re.I)
    s = re.sub(r"(?<=[а-яіїєґ])\+", " ", s)
    s = s.replace("полоскоюм", "полоскою").replace("стеганный", "стеганий")
    pack = re.search(r"пакуван|упаков", cat, re.I)
    if not pack:   # пакування в назві товару — не особливість моделі
        s = re.sub(r"(?:\b(?:з|із|в|у|та|\+)\s+)?(?:\b(?:оригінальн|фірмов|магнітн|брендован|подарунков|звичайн|крафтов)\w*\s+)*"
                   r"\bкороб\w*(?:\s+(?:магніт\w*|оригінал\w*))?", " ", s, flags=re.I)
        s = re.sub(r"(?:\b(?:з|із|та|\+)\s+)?\bпиль(?:овик|ник)\w*", " ", s, flags=re.I)
    s = re.sub(r"\bзима\b", " зимові ", s, flags=re.I)
    s = re.sub(r"(?<=\w)-(?=\s|$)", " ", s)
    s = re.sub(r"\bрозпродаж\b|\bsale\b|\s[-–—]\s", " ", s, flags=re.I)
    s = re.sub(r"^\W*\d{3,5}\s+(?=[A-Za-z])", "", s)
    brand = next((b for b, pat in BRANDS2 if sn._has(pat, s)), "")
    if not brand:
        brand = next((b for pat, b in sn.MODEL_BRAND if sn._has(pat, s)), "")
        mb = True
    else:
        mb = False
    if brand and not mb:
        pat = dict(BRANDS2)[brand]
        s = re.sub(rf"(?:{pat})", " ¤ ", s, count=1, flags=re.I)
    typ = gen = None
    model, feats, colors = [], [], []
    toks = re.findall(r"[^\s/]+", s)
    i = 0
    after_brand = False
    for t in toks:
        lw = t.lower().strip(",.:;")
        if not lw:
            continue
        if lw == "¤":
            after_brand = True; continue
        if lw in TYPE_WORDS and typ is not None and lw in ("візитниця", "клатч", "шопер", "рюкзак"):
            feats.append(lw); continue
        if lw in TYPE_WORDS and typ is None and TYPE_WORDS[lw]:
            typ = TYPE_WORDS[lw]; continue
        if lw in GENDER_W:
            if GENDER_W[lw] is None:
                return None
            gen = GENDER_W[lw]; continue
        if lw in EN_TYPE and typ is None:
            typ = EN_TYPE[lw]
        if lw in DROP:
            continue
        if "-" in lw and re.fullmatch(r"[а-яіїєґʼ'-]+", lw) and all(x not in WORDS and tr_color_word(x) for x in lw.split("-") if x):
            (feats if feats and feats[-1] in ("з", "із", "зі") else colors).append(lw); continue
        if re.fullmatch(r"[a-z0-9à-ÿ][a-z0-9à-ÿ'.\-&]*", lw):
            if typ == "Окуляри" and re.fullmatch(r"\d{2,3}", lw) and len(model) >= 2 and re.fullmatch(r"\d{2,3}", model[-1]):
                model.pop(); continue   # розміри окулярів «57 17 140»
            model.append(t[:1].upper() + t[1:].lower() if (t.isupper() and len(t) > 4 and not re.search(r"\d", t))
                         else t if not t.islower() or len(t) <= 2 else t[:1].upper() + t[1:]); continue
        if re.search(r"[a-z]", lw) and re.search(r"[а-яіїєґё]", lw):
            return None
        c = tr_color_word(lw) if lw not in WORDS else None
        if c is not None:
            if feats and feats[-1] in ("з", "із", "зі", "та") or lw.endswith(("им", "ою", "ими", "ім")):
                feats.append(lw)   # «з чорним» — особливість, а не основний колір
            else:
                colors.append(lw)
            continue
        if lw in WORDS and WORDS[lw]:
            feats.append(lw); continue
        if re.fullmatch(r"[\d.,x×х\-]+(см|cm)?", lw):
            continue
        return None   # невідоме слово
    if re.search(r"wallet\s+on\s+chain|\bwoc\b", src, re.I):
        typ = "Сумка"
    if not typ:
        typ = type_from_cat(cat, sizes, src)
        if not typ:
            return None
    form = TYPES[typ][1]
    if gen is None:
        g_ua, _ = sn.gender(sizes, f"{src} {cat}") if form == "p" else ("", "")
        gen = {"чоловічі": "ч", "жіночі": "ж", "унісекс": "у"}.get(g_ua, "")
        if not gen and re.search(r"жіноч|женск", cat, re.I):
            gen = "ж"
        if not gen and re.search(r"чоловіч|мужск", cat, re.I):
            gen = "ч"
    if not colors and not any(re.search(r"(им|ою|ими|ім)$", w) for w in feats):
        colors = [EN_COLOR[w.lower()] for w in model if w.lower() in EN_COLOR][:2]
    mat = {"напис": "з написом", "рептилія": "під рептилію", "хутро": "з хутром", "хутром": "з хутром", "замша": adapt("замшеві", form), "шкіра": adapt("шкіряні", form),
           "еко-шкіра": "з екошкіри", "екошкіра": "з екошкіри"}
    out = []
    for w in feats:
        for x in mat.get(w, w).split():
            if not (x == "з" and out and out[-1] == "з"):
                out.append(x)
    out2 = []
    for x in out:   # «з синім червоним» → «з синім і червоним»
        if out2 and re.search(r"(им|ім)$", x) and re.search(r"(им|ім)$", out2[-1]) and tr_color_word(x) and tr_color_word(out2[-1]):
            out2.append("і")
        out2.append(x)
    feats = out2
    colors = [c for i, c in enumerate(colors) if c not in colors[:i]]
    if len(colors) == 2 and "-" not in colors[0] + colors[1]:
        st = re.sub(r"(ий|ій|а|я|і|е|є|ого|им|ою)$", "", colors[0])
        col = st + ("ьо-" if st.endswith("син") else "о-") + adapt(colors[1], form)
    else:
        col = " ".join(adapt(c, form) for c in colors)
    while feats and feats[-1] in ("з", "із", "зі", "та", "і", "й", "на", "у", "в", "для", "без", "під"):
        feats.pop()
    while feats and feats[0] in ("та", "і", "й"):
        feats.pop(0)
    fe_l = []
    for i, w in enumerate(feats):
        prev = feats[i - 1] if i else ""
        if re.search(r"(ий|ій)$", w) and prev not in ("з", "із", "зі", "на", "у", "в", "під") and w not in ("напис",):
            w = adapt(w, form)
        fe_l.append(w)
    fe = " ".join(fe_l)
    mdl = re.sub(r"(\d) ([a-z])\b", lambda m: m.group(1) + m.group(2).upper(), " ".join(model))
    if (not mdl and not (brand and (colors or feats))) or (not brand and (len(model) < 2 and not re.search(r"[A-Za-z]{4}", mdl))):
        return None   # без моделі — назва все одно буде загальною, лишаємо як є
    if pack and typ not in ("Коробка", "Пакет", "Пакування"):
        return None
    if not brand and not mdl:
        return None
    return f"{typ}|{gen}|{brand}|{mdl}|{col}|{fe}"


BRANDS2 = [("Yves Saint Laurent", r"yves\s*saint\s*laurent|\bysl\b"), ("Saint Laurent", r"saint\s*laurent"),
           ("Michael Kors", r"michael\s*kors|\bmk\b"), ("Calvin Klein", r"calvin\s*klein|\bck\b"), ("Tommy Hilfiger", r"tommy\s*hilfiger"),
           ("Marc Jacobs", r"marc\s*jacobs"), ("Hermes", r"herm[eè]s"), ("Gucci", r"\bgucci\b"), ("Polo Ralph Lauren", r"ralph\s*lauren"),
           ("Tiffany", r"tiffany"), ("Cartier", r"cartier"), ("Apple", r"\bairpods\b"), ("Jacquemus", r"jacquemus"),
           ("Bershka", r"bershka"), ("Zara", r"\bzara\b"), ("Mihara Yasuhiro", r"mihara"), ("Rick Owens", r"rick\s*owens"),
           ("Loro Piana", r"loro\s*piana"), ("Brunello Cucinelli", r"cucinelli"), ("Pinko", r"\bpinko\b"), ("Stussy", r"st[uü]ssy"), ("Tom Ford", r"tom\s*ford"), ("Goyard", r"goyard"), ("Ray-Ban", r"ray[\s-]*ban"),
           ("Nike", r"\bnjke\b"), ("Birkenstock", r"birkenstock"), ("Under Armour", r"under\s*armou?r"), ("JW Pei", r"\bjw\s*pei\b"),
           ("Palm Angels", r"palm\s*angels"), ("Patagonia", r"patagonia"), ("Arc'teryx", r"arc.?teryx")] + sn.BRANDS
EN_TYPE = {"loafers": "Лофери", "loafer": "Лофери", "boots": "Черевики", "boot": "Черевики", "slides": "Шльопанці", "slide": "Шльопанці",
           "sandals": "Сандалі", "bag": "Сумка", "tote": "Сумка", "handbag": "Сумка", "crossbody": "Сумка", "backpack": "Рюкзак",
           "wallet": "Гаманець", "belt": "Ремінь", "sneakers": "Кросівки", "mules": "Мюлі", "clutch": "Клатч", "case": "Чохол",
           "hoodie": "Худі", "t-shirt": "Футболка", "cap": "Кепка", "beanie": "Шапка", "slippers": "Тапочки"}
TYPE_WORDS.update({"коробка": "Коробка", "пильовик": "Пильовик", "лофери": "Лофери"})
WORDS.update({"срібло": "серебро", "золото": "золото", "через": "через", "плече": "плечо", "крос-боді": "кросс-боди",
              "кросс-боді": "кросс-боди", "багет": "багет", "вставками": "вставками", "шнурки": "шнурки", "двосторонній": "двусторонний",
              "мокасини": "мокасины", "документів": "документов", "документи": "документы", "оригінальна": None})


EN_COLOR = {"black": "чорний", "white": "білий", "grey": "сірий", "gray": "сірий", "beige": "бежевий", "brown": "коричневий",
            "red": "червоний", "blue": "синій", "navy": "темно-синій", "green": "зелений", "pink": "рожевий", "yellow": "жовтий",
            "purple": "фіолетовий", "orange": "помаранчевий", "milk": "молочний", "cream": "кремовий", "olive": "оливковий",
            "khaki": "хакі", "burgundy": "бордовий", "silver": "срібний", "gold": "золотий", "sand": "пісочний", "chocolate": "шоколадний",
            "camel": "карамельний", "lilac": "бузковий", "mint": "мʼятний", "ivory": "молочний"}


def adapt(color, form):
    """«чорний» → «чорна»/«чорні» за родом типу."""
    m = re.match(r"^(.*?)(ий|ій|а|я|і|е|є)$", color)
    if color in ("хакі", "беж") or not m or "-" in color and not color.endswith(("ий", "ій", "а", "і")):
        return color
    stem, end = m.groups()
    soft = stem.endswith("син") or end in ("ій", "я", "є")
    want = {"p": "і", "f": "я" if soft else "а", "m": "ій" if soft else "ий"}[form]
    return stem + want


def type_from_cat(cat, sizes, src):
    c = cat.lower()
    for w, t in (("гаман", "Гаманець"), ("ремін", "Ремінь"), ("ремен", "Ремінь"), ("рюкзак", "Рюкзак"), ("окуляр", "Окуляри"),
                 ("сумк", "Сумка"), ("чохл", "Чохол"), ("уггі", "Уггі"), ("ugg", "Уггі")):
        if w in c:
            return t
    if sizes and all(re.search(r"\d+\s*[xхX×]\s*\d+", z) for z in sizes):
        return "Сумка"
    nums = [x for s in sizes for x in re.findall(r"\b(3[3-9]|4[0-9])\b", s)]
    if nums:
        return "Кросівки"
    return None


def main():
    store = sys.argv[1]
    d = json.loads(Path(f"reports/ai_input_{store}.json").read_text(encoding="utf-8"))
    fields = {**json.loads(Path("reports/ai_fields.json").read_text(encoding="utf-8")),
              **json.loads(Path("reports/ai_fields_pending.json").read_text(encoding="utf-8"))}
    ok, left = [], []
    for it in d:
        if str(it["g"]) in fields:
            continue
        r = parse(it["src"], it.get("cat") or "", it.get("sizes") or [])
        (ok if r else left).append(f"{it['g']}|{r}" if r else f"{it['g']}|{it['src']}|{it.get('cur','')[:60]}|{(it.get('cat') or '')[:25]}|{' '.join((it.get('sizes') or [])[:4])}")
    Path(f"reports/ai_auto_{store}.txt").write_text("\n".join(ok) + "\n", encoding="utf-8")
    Path(f"reports/ai_left_{store}.txt").write_text("\n".join(left) + "\n", encoding="utf-8")
    print(f"розібрано {len(ok)}, лишилось {len(left)}")


if __name__ == "__main__":
    main()
