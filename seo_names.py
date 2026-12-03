#!/usr/bin/env python3
"""
Генератор SEO-назв для карток взуття/сумок/одягу (VibeWear, Nana-moda).

Вхід на модель: назва постачальника, категорія постачальника, список розмірів, опис (матеріали).
Вихід: назва UA і RU для кожного магазину + позначка, якщо назву треба перевірити вручну.

Правила версії 1:
  [Тип] [стать] [Бренд] [Модель] [Колір англ.] [колір укр.] [властивості] [сезон]
  - тип і бренд визначаються з назви, а якщо їх там немає — з категорії постачальника;
  - стать — за діапазоном розмірів (36–40 жіночі, 40–46 чоловічі, ширше — унісекс) або за W/Women;
  - прибираються емодзі, «|», «•», лічильники «(4)», «premium», «LUX», «ND», розмір у кінці;
  - Gore-Tex/GTX → «водонепроникні», хутро/Fur → «з хутром», Termo → «термо» + сезон «зимові».
"""
import re

RULES_VERSION = "names-v6"

BRANDS = [
    ("New Balance", r"new\s*balance|\bnb\b"), ("Air Jordan", r"(nike\s+)?air\s+jordan"), ("Nike", r"\bnike\b"),
    ("Jordan", r"\bjordan\b"),
    ("Adidas", r"\badidas\b"), ("Asics", r"\basics\b"), ("Puma", r"\bpuma\b"), ("Salomon", r"\bsalomon\b|\bsolomon\b"),
    ("UGG", r"\bugg\b"), ("Vans", r"\bvans\b"), ("Converse", r"\bconverse\b"), ("Reebok", r"\breebok\b"),
    ("The North Face", r"(the\s+)?north\s*face|(the\s+)?nort\s*face|\btnf\b"), ("On", r"\bon\s*running\b|\bonrunning\b|\bon\s+cloud"),
    ("Hoka", r"\bhoka\b"), ("Columbia", r"\bcolumbia\b"), ("Merrell", r"\bmerrell\b"),
    ("Timberland", r"\btimberland\b"), ("Dr. Martens", r"dr\.?\s*martens"), ("Lacoste", r"\blacoste\b"),
    ("Balenciaga", r"\bbalenciaga\b"), ("Raf Simons", r"raf\s*simons"), ("Coach", r"\bcoach\b"),
    ("Guess", r"\bguess\b"), ("Champion", r"\bchamp(ion)?\b"), ("Saucony", r"\bsaucony\b"),
    ("Mizuno", r"\bmizuno\b"), ("Golden Goose", r"golden\s*goose"), ("Maison Margiela", r"margiela"),
    ("Louis Vuitton", r"louis\s*vuitton"), ("Dior", r"\bdior\b"), ("Prada", r"\bprada\b"),
    ("Chanel", r"\bchanel\b|\bchnl\b"), ("Miu Miu", r"miu\s*miu"), ("Off-White", r"off[\s-]*white"),
    ("Yeezy", r"\byeezy\b"), ("Onitsuka Tiger", r"onitsuka"),
    ("Moon Boot", r"moon\s*boot"), ("Premiata", r"\bpremiata\b"), ("DC Shoes", r"\bdc\b(\s*shoes)?"),
    ("Arc'teryx", r"arc'?\s*teryx"), ("Lanvin", r"\blanvin\b"), ("Celine", r"\bceline\b"),
    ("Bottega Veneta", r"bottega(\s*veneta)?"), ("Dolce & Gabbana", r"dolce\s*&?\s*gabbana|\bd&g\b"),
    ("Osiris", r"\bosiris\b"), ("Kappa", r"\bkappa\b"), ("Stone Island", r"stone\s*island"), ("BAPE", r"\bbape\b"),
    ("Ecco", r"\becco\b"), ("Salvatore Ferragamo", r"ferragamo"), ("Valentino", r"\bvalentino\b"),
    ("Alexander McQueen", r"mc\s*queen"), ("Rick Owens", r"rick\s*owens"), ("Versace", r"\bversace\b"),
    ("Burberry", r"\bburberry\b"), ("Givenchy", r"\bgivenchy\b"), ("Fendi", r"\bfendi\b"), ("Loewe", r"\bloewe\b"),
    ("Alo", r"\balo\b"), ("Kenzo", r"\bkenzo\b"), ("Diesel", r"\bdiesel\b"), ("Fila", r"\bfila\b"),
]
# Моделі, за якими впізнається бренд, коли його немає в назві
MODEL_BRAND = [
    (r"\bair\s*max\b|\btn\b|\bdunk\b|\bair\s*force\b|\bvomero\b|\bv5\s*rnr\b|\bacg\b|\bp-?6000\b|\bshox\b|\bzoom\b|\brivah\b|\bv2k\b|\binitiator\b|\bvaporfly\b|\bcortez\b|\bhuarache\b|\bm2k\b|\bstructure\s*2\d\b|\bpegasus\b", "Nike"),
    (r"\bsamba\b|\bgazelle\b|\bspezial\b|\bcampus\b|\bforum\b|\bterrex\b|\bozweego\b", "Adidas"),
    (r"\b(9060|530|574|725|990|2002r|1906r?|327|550|740|1000)\b", "New Balance"),
    (r"\bjadon\b|\b1460\b", "Dr. Martens"), (r"\btasman\b|\bneumel\b|\blowmel\b", "UGG"),
    (r"\bgel[-\s]", "Asics"), (r"\bcloud\w*", "On"),
]

TYPES = [  # (регулярка по назві+категорії, тип UA, тип RU, рід множини)
    (r"сумк|сумоч|\bbag\b|клатч|крос+-?боді|tote|vanity|\bpouch\b|косметичк|\bclutch\b|\bhandbag\b", "Сумка", "Сумка", "f"),
    (r"світшот|свитшот|sweatshirt", "Світшот", "Свитшот", "m"),
    (r"худі|hoodie", "Худі", "Худи", "n"),
    (r"костюм", "Костюм спортивний", "Костюм спортивный", "m"),
    (r"\bugg\b|угг|уггі|tasman|neumel|lowmel|ultra\s*mini", "Уггі", "Угги", "p"),
    (r"слайд|slide|шльоп|шлеп|сланц", "Шльопанці", "Шлепанцы", "p"),
    (r"босон|сандал", "Босоніжки", "Босоножки", "p"),
    (r"черевик|ботин|boot|jadon|1460|timberland|martens", "Черевики", "Ботинки", "p"),
    (r"лофер", "Лофери", "Лоферы", "p"),
    (r"\bvans\b.*(old\s*skool|sk8)|\bconverse\b|\bкеди\b", "Кеди", "Кеды", "p"),
    # не взуття: колір і стать лишаються в назві моделі (рід "x" — без статі)
    (r"гаман|кошел|wallet", "Гаманець", "Кошелек", "m"),
    (r"ремін|ремен|\bbelt\b", "Ремінь", "Ремень", "m"),
    (r"окуляр|\bочки\b|sunglass|glasses|snow\s*mask", "Окуляри", "Очки", "x"),
    (r"рюкзак|backpack", "Рюкзак", "Рюкзак", "m"),
    (r"жилет|безрукав", "Жилет", "Жилет", "m"),
    (r"вітрівк|вітровк|ветровк|windbreaker", "Вітровка", "Ветровка", "f"),
    (r"куртк|пуховик|\bjacket\b|\bpuffer\b", "Куртка", "Куртка", "f"),
    (r"штани|брюки|\bpants\b|джогер", "Штани", "Штаны", "x"),
    (r"футболк|t-?shirt|\btee\b", "Футболка", "Футболка", "f"),
    (r"шорти|шорты|\bshorts\b", "Шорти", "Шорты", "x"),
    (r"шапк|\bbeanie\b", "Шапка", "Шапка", "f"),
]
# Категорії/слова, які точно не взуття: якщо тип не визначено — тип «Кросівки» НЕ підставляємо
NOT_SHOES = r"одяг|одежд|аксесуар|аксессуар|білизн|шкарпет|носк|трус|комплект|шнурк|парфум|годинник|кепк"
DEFAULT_TYPE = ("Кросівки", "Кроссовки", "p")

COLORS = [  # англ. слово → (укр. мн., рос. мн.); перевіряються в порядку появи в назві
    ("dark grey", "темно-сірі", "темно-серые"), ("light grey", "світло-сірі", "светло-серые"),
    ("black", "чорні", "черные"), ("white", "білі", "белые"), ("grey", "сірі", "серые"), ("gray", "сірі", "серые"),
    ("beige", "бежеві", "бежевые"), ("brown", "коричневі", "коричневые"), ("chestnut", "руді", "рыжие"),
    ("green", "зелені", "зеленые"), ("khaki", "хакі", "хаки"), ("olive", "оливкові", "оливковые"),
    ("blue", "сині", "синие"), ("navy", "темно-сині", "темно-синие"), ("pink", "рожеві", "розовые"),
    ("red", "червоні", "красные"), ("burgundy", "бордові", "бордовые"), ("yellow", "жовті", "желтые"),
    ("orange", "помаранчеві", "оранжевые"), ("purple", "фіолетові", "фиолетовые"), ("silver", "сріблясті", "серебристые"),
    ("taupe", "сіро-коричневі", "серо-коричневые"), ("cocoa", "коричневі", "коричневые"), ("cream", "кремові", "кремовые"),
]
STEM = {"чорні": ("чорно", "черно"), "білі": ("біло", "бело"), "сірі": ("сіро", "серо"), "бежеві": ("бежево", "бежево"),
        "коричневі": ("коричнево", "коричнево"), "зелені": ("зелено", "зелено"), "сині": ("синьо", "сине"),
        "рожеві": ("рожево", "розово"), "червоні": ("червоно", "красно"), "жовті": ("жовто", "желто"),
        "темно-сірі": ("темно-сіро", "темно-серо"), "руді": ("рудо", "рыже")}
UA_ADJ_SINGULAR = {"f": {"чорні": "чорна", "білі": "біла", "сірі": "сіра", "коричневі": "коричнева", "бежеві": "бежева",
                         "рожеві": "рожева", "червоні": "червона", "зелені": "зелена", "сині": "синя", "шоколадні": "шоколадна"},
                   "m": {"чорні": "чорний", "білі": "білий", "сірі": "сірий", "сині": "синій", "голубі": "блакитний"}}

JUNK = [r"[\U0001F300-\U0001FAFF☀-➿⭐️ㅤ⠀\u2007\xa0]", r"[\"'«»‘’“”`]", r"\([^)]*[а-яіїєґё][^)]*\)", r"\bзима\b|\bзимові\b|\bзимние\b", r"\s[|•]\s?|\s?[|•]\s|[|•]",
        r"\(\d{1,2}\)", r"\bpremium\b", r"\blux\b", r"\bnd\b", r"\(?змійк\w*\)?", r"\(?змейк\w*\)?",
        r"\bє\b|\bесть\b|\bе\b$", r"\bwomen'?s?\b|\bmen'?s?\b", r"(?<=\s)[wm](?=\s)|^w\s", r"\bnew\b(?=\s+(gtx|gore))", r"\b(?:з|с)\s+(?:хутр\w*|мех\w*)|\(?\bхутр\w*\)?|\(?\bмех(?:ом)?\b\)?", r"\btermo\b|\bтермо\b"]


def _has(pat, s):
    return re.search(pat, s, re.I) is not None


def gender(sizes, text):
    if _has(r"\bw\b|women|жіноч|женск", text):
        return "жіночі", "женские"
    if _has(r"\bm\b|\bmen\b|чоловіч|мужск", text):
        return "чоловічі", "мужские"
    nums = [float(x.replace(",", ".")) for s in sizes for x in re.findall(r"\d{2}(?:[.,]5)?", s)]
    nums = [n for n in nums if 33 <= n <= 50]
    if not nums:
        return "", ""
    lo, hi = min(nums), max(nums)
    if hi <= 40.5:
        return "жіночі", "женские"
    if lo >= 40:
        return "чоловічі", "мужские"
    return "унісекс", "унисекс"


HOMO = str.maketrans("АВЕКМНОРСТХаеорсхуіІЅѕјЈԁ", "ABEKMHOPCTXaeopcxyiISsjJd")


def fix_scripts(s):
    """Кириличні літери-двійники в латинських словах → латиниця («Аdidas» → «Adidas», «Тermo» → «Termo»);
    кириличне «х» між словами — «x» колаборації."""
    s = re.sub(r"\S+", lambda m: m.group(0).translate(HOMO)
               if re.search(r"[A-Za-z]", m.group(0)) and re.search(r"[А-Яа-яІіЇїЄєҐґЁё]", m.group(0)) else m.group(0), s)
    return re.sub(r"(?<=\S)\s+[хХ]\s+(?=\S)", " x ", s)


def clean_model(name, brand):
    name = fix_scripts(name)
    m = re.match(r"^\W*\d{3,5}\s+(.*)$", name)              # внутрішній код постачальника: «3204 UGG Lowmel»,
    if m:                                                       # але не «9060 Dark Brown» і не «0297 Alexander McQueen»
        for _, pat in BRANDS:
            mb = re.match(rf"\W*(?:{pat})\W*(.*)$", m.group(1), re.I)
            if mb:
                if re.search(r"[A-Za-z0-9]", mb.group(1) or ""):
                    name = m.group(1)
                break
    name = re.sub(r"\s*,\s*", " ", name)
    s = re.sub(r"(?<=\w)['’](?=\w)", "", name)        # Sydney's → Sydneys, не «Sydney s»
    for j in JUNK:
        s = re.sub(j, " ", s, flags=re.I)
    s = re.sub(r"\b(сумка|сумочка|світшот|свитшот|кросівки|кроссовки|уггі|угги|гаманець|кошелек|ремінь|ремень|окуляри|очки)\b", " ", s, flags=re.I)
    s = re.sub(r"\s+\d{2}\s*[-/]\s*\d{2}\s*$", "", s)                         # діапазон розмірів «36-38»
    s = re.sub(r"\s+\d{2}(?:[.,]5)?(\s+\d{2}(?:[.,]5)?)?\s*$", "", s)         # розмір у кінці
    s = re.sub(r"\s*/\s*", " ", s)
    for b, pat in BRANDS:
        if b == brand:   # разом з «x» колаборації: «SB Dunk x Louis Vuitton» → «SB Dunk»
            s = re.sub(rf"(?:\s[x×]\s*)?(?:{pat})(?:\s*[x×](?=\s))?", " ", s, flags=re.I)
    s = re.sub(r"[()\[\]+]", " ", s)                       # латинські дужки, «+» — прибираємо символи, слова лишаємо
    s = re.sub(r"\s[-–—]\s", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" -–,.")
    s = re.sub(r"^[x×]\s+|\s+[x×]$", "", s, flags=re.I)        # «x» без пари після видалення бренду
    s = re.sub(r"\s[x×](\s[x×])+\s", " x ", s, flags=re.I)
    # ВЕЛИКІ ЛІТЕРИ → звичайні (крім коротких кодів на кшталт GTX, ACG, SB)
    if s.isupper() and len(s) > 6:
        s = " ".join(w if len(w) <= 3 or re.search(r"\d", w) else w.capitalize() for w in s.split())
    # маленькі англійські слова → з великої (tasman chestnut → Tasman Chestnut)
    s = " ".join(w[:1].upper() + w[1:] if re.fullmatch(r"[a-z][a-z'-]+", w) and w not in ("x", "in", "of", "and") else w
                 for w in s.split())
    s = re.sub(r"\bкросс-боді\b|\bкросс-боди\b", "крос-боді", s, flags=re.I)
    s = re.sub(r"\bGtx\b", "GTX", s)
    s = re.sub(r"\bgore?[\s-]*tex\b", "Gore-Tex", s, flags=re.I)
    return s


def build(name, cat, sizes, desc):
    name = fix_scripts(name)
    text = f"{name} {cat}"
    brand = next((b for b, pat in BRANDS if _has(pat, name)), "")
    if not brand:
        brand = next((b for pat, b in MODEL_BRAND if _has(pat, name)), "") or \
                next((b for b, pat in BRANDS if _has(pat, cat)), "") or \
                next((b for pat, b in MODEL_BRAND if _has(pat, cat)), "")
    shoe_sizes = any(33 <= float(x.replace(",", ".")) <= 50 for sz in sizes for x in re.findall(r"\b\d{2}(?:[.,]5)?\b", sz))
    shoe_words = _has(r"взутт|обув|кросів|кроссов|sneaker|\bкеди\b|runner", text)
    t_ua, t_ru, form = next(((u, r, f) for pat, u, r, f in TYPES if _has(pat, text)),
                            DEFAULT_TYPE if (shoe_sizes or shoe_words) and not _has(NOT_SHOES, text) else ("", "", "x"))
    g_ua, g_ru = gender(sizes, name) if form == "p" else ("", "")
    model = clean_model(name, brand)
    feats_ua, feats_ru, winter = [], [], False
    if form == "p" and _has(r"gore?[\s-]*tex|\bgtx\b|waterproof", name + " " + desc):
        feats_ua.append("водонепроникні"); feats_ru.append("водонепроницаемые")
    if form == "p" and _has(r"хутр|\bмех|\bfur\b", name + " " + cat):
        feats_ua.append("з хутром"); feats_ru.append("с мехом"); winter = True
    if form == "p" and _has(r"\btermo\b|\bтермо\b|thermo", name + " " + cat):
        feats_ua.append("термо"); feats_ru.append("термо"); winter = True
    if _has(r"зим|winter|❄", cat + " " + name):
        winter = True
    found = sorted(((m.start(), u, r) for en, u, r in COLORS for m in [re.search(rf"\b{en}\b", name, re.I)] if m))
    seen, cols = set(), []
    for pos, u, r in found:
        if u not in seen and not any(u in x[0] for x in cols):
            seen.add(u); cols.append((u, r))
    if len(cols) >= 2 and cols[0][0] in STEM:
        col = (f"{STEM[cols[0][0]][0]}-{cols[1][0]}", f"{STEM[cols[0][0]][1]}-{cols[1][1]}")
    elif cols:
        col = cols[0]
    else:
        col = ("", "")
    if form in ("f", "m") and col[0]:
        col = (UA_ADJ_SINGULAR[form].get(col[0], col[0]), col[1])
    season_ua, season_ru = ("зимові", "зимние") if winter and form == "p" else ("", "")

    if form != "p":  # сумки/одяг: колір лишається в назві моделі
        col = ("", "")
    ua = " ".join(x for x in [t_ua, g_ua, brand, model, col[0], *feats_ua, season_ua] if x)
    ru = " ".join(x for x in [t_ru, g_ru, brand, model, col[1], *feats_ru, season_ru] if x)
    # Назва Nana-moda: інший порядок, щоб магазини не конкурували однаковими назвами
    head = " ".join(x for x in [brand, model] if x)
    tail_ua = " ".join(x for x in [season_ua, g_ua, t_ua.lower(), *feats_ua, col[0]] if x)
    tail_ru = " ".join(x for x in [season_ru, g_ru, t_ru.lower(), *feats_ru, col[1]] if x)
    nm_ua, nm_ru = f"{head} — {tail_ua}", f"{head} — {tail_ru}"

    weak = len(model) < 6 or not brand or not t_ua or not re.search(r"[A-Za-zА-Яа-яІіЇїЄє]{3}", model)
    return {"vibewear_ua": dedupe(ua), "vibewear_ru": dedupe(ru), "nana_ua": dedupe(nm_ua), "nana_ru": dedupe(nm_ru),
            "check": "перевірити вручну: замало даних у назві постачальника" if weak else ""}


def dedupe(s):
    out, seen = [], set()
    for w in s.split():
        k = w.lower()
        if k in seen and len(k) > 3:
            continue
        seen.add(k)
        out.append(w)
    return re.sub(r"\s+", " ", " ".join(out)).strip(" —")
