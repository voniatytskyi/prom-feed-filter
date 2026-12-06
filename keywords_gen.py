#!/usr/bin/env python3
"""Пошукові запити для VibeWear і Nana-moda з наших SEO-назв (журнал optimized_<store>.json).

Назва VibeWear (шаблон «Тип стать Бренд Модель колір особливості») розбирається на частини,
з них складаються фрази так, як шукають покупці. UA і RU окремо; для магазинів різні набори:
VibeWear — «тип + бренд + модель», Nana-moda — «модель + стать/сезон/колір».
Ніяких «оригінал», «репліка», «копія», «в стилі».
"""
import json
import re
from pathlib import Path

import seo_names as sn
import ai_compact as ac

MAX_PHRASES = 12
MAX_CHARS = 255

TYPES_UA = sorted({t for t in ac.TYPES} | {t[1] for t in sn.TYPES}, key=len, reverse=True)
TYPE_RU = {**{k: v[0] for k, v in ac.TYPES.items()}, **{t[1]: t[2] for t in sn.TYPES}}
GENDERS = {"чоловічі": "мужские", "жіночі": "женские", "унісекс": "унисекс", "чоловіча": "мужская", "жіноча": "женская",
           "чоловічий": "мужской", "жіночий": "женский"}
BRANDS = sorted({b for b, _ in sn.BRANDS} | {"Yves Saint Laurent", "Saint Laurent", "Michael Kors", "Calvin Klein",
                 "Tommy Hilfiger", "Marc Jacobs", "Polo Ralph Lauren", "Pinko", "Birkenstock", "Under Armour", "Patagonia",
                 "Palm Angels", "Essentials", "Jacquemus", "Goyard", "JW Pei", "Bvlgari", "Cartier", "Balmain", "Loro Piana", "Moon Boot", "Merrell"}, key=len, reverse=True)
BRAND_CYR = {  # як покупці пишуть бренд кирилицею: (ua, ru)
    "Nike": ("найк", "найк"), "New Balance": ("нью беланс", "нью баланс"), "Adidas": ("адідас", "адидас"),
    "Air Jordan": ("джордан", "джордан"), "Jordan": ("джордан", "джордан"), "Asics": ("асікс", "асикс"),
    "Puma": ("пума", "пума"), "Salomon": ("саломон", "саломон"), "UGG": ("угі", "угги"), "Vans": ("ванс", "ванс"),
    "Converse": ("конверс", "конверс"), "Reebok": ("рібок", "рибок"), "The North Face": ("норт фейс", "норт фейс"),
    "Timberland": ("тімберленд", "тимберленд"), "Dr. Martens": ("мартінси", "мартинсы"), "Lacoste": ("лакост", "лакост"),
    "Balenciaga": ("баленсіага", "баленсиага"), "Louis Vuitton": ("луі віттон", "луи виттон"), "Dior": ("діор", "диор"),
    "Prada": ("прада", "прада"), "Chanel": ("шанель", "шанель"), "Miu Miu": ("міу міу", "миу миу"), "Coach": ("коуч", "коуч"),
    "Guess": ("гесс", "гесс"), "Michael Kors": ("майкл корс", "майкл корс"), "Yeezy": ("ізі", "изи"),
    "Golden Goose": ("голден гус", "голден гус"), "Off-White": ("офф вайт", "офф вайт"), "Hoka": ("хока", "хока"),
    "Onitsuka Tiger": ("онітсука", "онитсука"), "Moon Boot": ("мун бут", "мун бут"), "Stone Island": ("стон айленд", "стон айленд"),
    "Calvin Klein": ("кельвін кляйн", "кельвин кляйн"), "Tommy Hilfiger": ("томмі хілфігер", "томми хилфигер"),
    "Yves Saint Laurent": ("сен лоран", "сен лоран"), "Saint Laurent": ("сен лоран", "сен лоран"), "Celine": ("селін", "селин"),
    "Dolce & Gabbana": ("дольче габбана", "дольче габбана"), "Maison Margiela": ("маржела", "маржела"),
}
ALIASES = [  # модельні скорочення, які шукають
    (r"\bair force 1\b", "af1"), (r"\bair force 1\b", "air force"), (r"\bair max plus\b", "tn"), (r"\byeezy boost 350\b", "yeezy 350"),
    (r"\bnew balance\b", "nb"), (r"\bair jordan 1\b", "jordan 1"), (r"\bair jordan 4\b", "jordan 4"), (r"\bdunk low\b", "dunk"),
    (r"\bgore-tex\b", "gore tex"),
]
EN_COLOR = {"black", "white", "grey", "gray", "beige", "brown", "red", "blue", "navy", "green", "pink", "yellow", "purple",
            "orange", "milk", "cream", "olive", "khaki", "burgundy", "silver", "gold", "sand", "full", "triple", "light", "dark"}
SEASON_UA_RU = {"зимові": "зимние"}
BANNED = re.compile(r"оригін|оригин|репл|копі|копи|в стил|люкс|lux|premium|1:1", re.I)


def parse(ua, ru):
    """Розбирає назву VibeWear на частини. Повертає None, якщо шаблон не впізнано."""
    t = next((x for x in TYPES_UA if ua.startswith(x + " ") or ua == x), None)
    if not t:
        return None
    rest_ua = ua[len(t):].split()
    rest_ru = ru.split()[len(t.split()):]
    g = rest_ua[0] if rest_ua and rest_ua[0] in GENDERS else ""
    if g:
        rest_ua, rest_ru = rest_ua[1:], rest_ru[1:]
    s_ua, s_ru = " ".join(rest_ua), " ".join(rest_ru)
    brand = next((b for b in BRANDS if s_ua.startswith(b + " ") or s_ua == b), "")
    # модель — латиниця/цифри до першого слова кирилицею
    m = re.match(r"^([^а-яіїєґё]*?)(?:\s+(?=[а-яіїєґё])|$)", s_ua, re.I)
    head = m.group(1).strip() if m else s_ua
    model = head[len(brand):].strip() if brand else head
    tail_ua = s_ua[len(head):].strip()
    tail_ru = s_ru[len(head):].strip() if s_ru.startswith(head) else re.sub(r"^[^а-яё]*", "", s_ru)
    season = "зимові" in tail_ua.split()
    def is_col(w):
        return all(x and x not in ac.WORDS and ac.tr_color_word(x) for x in w.split("-"))
    color_ua = next((w for w in tail_ua.split() if is_col(w)), "")
    color_ru = ac.tr_phrase(color_ua, "") if color_ua else ""
    feats_ua = [f for f in ("з хутром", "водонепроникні", "термо", "замшеві", "шкіряні", "на платформі", "високі") if f in tail_ua]
    feats_ru = [f for f in ("с мехом", "водонепроницаемые", "термо", "замшевые", "кожаные", "на платформе", "высокие") if f in tail_ru]
    return {"type": t, "type_ru": TYPE_RU.get(t, ""), "gender": g, "gender_ru": GENDERS.get(g, ""), "brand": brand,
            "model": model, "color": color_ua, "color_ru": color_ru, "season": season, "feats": feats_ua, "feats_ru": feats_ru}


def short_model(model):
    """Модель без кольорів англійською: «9060 Rain Cloud Grey» → «9060 Rain Cloud»."""
    w = model.split()
    while len(w) > 1 and w[-1].lower() in EN_COLOR:
        w.pop()
    return " ".join(w)


def core(model):
    """Ядро моделі, яке шукають: «530 White Twilight Haze» → «530», «SB Dunk Lobster» → «SB Dunk»."""
    w = short_model(model).split()
    for i, x in enumerate(w[:3]):
        if re.search(r"\d", x):
            return " ".join(w[:i + 1])
    n = 3 if len(w) > 2 and w[1].lower() in ("of", "for", "the", "in", "with", "on", "x", "de", "&") else 2
    return " ".join(w[:n])


def phrases(p, store, lang):
    t = (p["type"] if lang == "ua" else p["type_ru"]).lower()
    g = p["gender"] if lang == "ua" else p["gender_ru"]
    col = p["color"] if lang == "ua" else p["color_ru"]
    win = (("зимові" if lang == "ua" else "зимние") if p["season"] else "")
    feats = p["feats"] if lang == "ua" else p["feats_ru"]
    b = p["brand"].lower()
    m = short_model(p["model"]).lower()
    c = core(p["model"]).lower()
    bm = f"{b} {m}".strip()
    bc = f"{b} {c}".strip()
    cyr = BRAND_CYR.get(p["brand"], ("", ""))[0 if lang == "ua" else 1]
    al = [a for pat, a in ALIASES if re.search(pat, bm)]
    out = []
    if not b:
        return ""
    if store == "vibewear":   # «тип + бренд + модель»
        out += [f"{t} {bc}", bc, f"{t} {bm}" if len(m.split()) <= 4 else "", f"{t} {b} {g}", f"{t} {bc} {col}",
                f"{win} {t} {b} {c}", f"{t} {cyr} {c}" if cyr else "", f"{t} {cyr}" if cyr else "", f"{t} {b}"]
        out += [f"{t} {b} {f}" for f in feats] + [f"{t} {a}" for a in al]
    else:                     # Nana-moda: «модель + стать / сезон / колір»
        out += [f"{bc} {g}", f"{bc} {col}", bm if len(m.split()) <= 4 else "", f"{g} {t} {bc}", f"{win} {g} {t} {b}",
                f"{cyr} {c}" if cyr else "", f"{cyr} {t} {g}" if cyr else "", f"{t} {b} {col}"]
        out += [f"{bc} {f}" for f in feats] + [f"{a} {g}" for a in al]
    res, seen = [], set()
    for x in out:
        x = re.sub(r"\s+", " ", x).strip()
        if len(x.split()) < 2 or BANNED.search(x) or x in seen:
            continue
        seen.add(x)
        if len(", ".join(res + [x])) > MAX_CHARS or len(res) >= MAX_PHRASES:
            break
        res.append(x)
    return ", ".join(res)


def models(store):
    j = json.loads(Path(f"optimized_{store}.json").read_text(encoding="utf-8"))["items"]
    seen, out = set(), []
    for ext, v in j.items():
        k = (v.get("model"), v.get("name_uk"))
        if k in seen or not v.get("name_uk"):
            continue
        seen.add(k)
        out.append({"ext": ext, **v})
    return out


if __name__ == "__main__":
    import random
    import sys
    random.seed(int(sys.argv[1]) if len(sys.argv) > 1 else 3)
    vw = models("vibewear")
    nm = {(v["model"]): v for v in models("nanamoda")}
    for v in random.sample(vw, 12):
        p = parse(v["name_uk"], v["name_ru"])
        print(v["name_uk"]); print("  ", p)
        if p:
            print("  VW UA:", phrases(p, "vibewear", "ua")); print("  VW RU:", phrases(p, "vibewear", "ru"))
            print("  NM UA:", phrases(p, "nana", "ua"))
