#!/usr/bin/env python3
"""SEO-назви для товарів фіду vinil-aksesuar (плівки, алькантара, екошкіра, павербанки).

Розбираємо назву постачальника на ознаки (тип, фактура, покриття, колір, розмір, виробник),
розмір беремо з характеристик (ширина × довжина рулону) — у назвах постачальник іноді помиляється.
З ознак складаємо назву за шаблоном магазину. Три магазини мають різний порядок і формулювання,
щоб картки однакових товарів не конкурували між собою в пошуку Prom.
"""
import re

RULES_VERSION = "vinil-v1"

# фактура / вид плівки: (шаблон у назві, UA, RU)
PATTERNS = [
    (r"кован\w*\s+ломан\w*\s+карбон|кован\w*\s+ломов\w*\s+карбон", "під кований ломаний карбон", "под кованый ломаный карбон"),
    (r"кован\w*\s+карбон", "під кований карбон", "под кованый карбон"),
    (r"бджолин\w*\s+сот|пчелин\w*\s+сот", "карбон «Бджолині соти»", "карбон «Пчелиные соты»"),
    (r"шкір\w*\s+крокодил|кож\w*\s+крокодил", "під шкіру крокодила", "под кожу крокодила"),
    (r"під\s+шкіру|под\s+кожу", "під шкіру", "под кожу"),
    (r"шліфован\w*\s+алюмін|шлифован\w*\s+алюмин", "шліфований алюміній", "шлифованный алюминий"),
    (r"під\s+дерево|под\s+дерево", "під дерево", "под дерево"),
    (r"алмазн\w*\s+крихт|алмазн\w*\s+крошк", "алмазна крихта з мікроканалами", "алмазная крошка с микроканалами"),
    (r"камуфляж", "під камуфляж", "под камуфляж"),
    (r"сталь\s+дамаск", "Сталь Дамаску", "Сталь Дамаска"),
    (r"\b(\d)d\b.*карбон|карбон\w*.*\b(\d)d\b", "карбон {d}D", "карбон {d}D"),
    (r"карбон", "під карбон", "под карбон"),
]
FINISH = [  # (шаблон, UA, RU)
    (r"хамелеон", "глянець хамелеон", "глянец хамелеон"),
    (r"ультра\s+глян", "ультраглянець", "ультраглянец"),
    (r"супер\s+глян", "супер глянець", "супер глянец"),
    (r"глян", "глянець", "глянец"),
    (r"мат", "матова", "матовая"),
]
COLORS = [  # (шаблон, UA жін. рід, RU жін. рід)
    (r"сір\w*\s+графіт|сер\w*\s+графит", "сірий графіт", "серый графит"),
    (r"слонов\w*\s+кіст", "бежева (слонова кістка)", "бежевая (слоновая кость)"),
    (r"темно-?сін|темно-?син", "темно-синя", "темно-синяя"),
    (r"темно-?сір|темно-?сер", "темно-сіра", "темно-серая"),
    (r"світло-?сір|светло-?сер", "світло-сіра", "светло-серая"),
    (r"білосніж|белоснеж", "білосніжна", "белоснежная"),
    (r"срібн|сріблят|серебр", "срібляста", "серебристая"),
    (r"оранж|помаранч", "помаранчева", "оранжевая"),
    (r"чорн|черн", "чорна", "черная"),
    (r"біл|бел", "біла", "белая"),
    (r"бежев", "бежева", "бежевая"),
    (r"коричн", "коричнева", "коричневая"),
    (r"сір|сер", "сіра", "серая"),
    (r"червон|красн", "червона", "красная"),
    (r"золот", "золотиста", "золотистая"),
    (r"фіолет|фиолет", "фіолетова", "фиолетовая"),
    (r"зелен|зелён", "зелена", "зеленая"),
    (r"син", "синя", "синяя"),
]
MASC_UA = {"чорна": "чорний", "біла": "білий", "сіра": "сірий", "бежева": "бежевий", "коричнева": "коричневий",
           "срібляста": "сріблястий", "помаранчева": "помаранчевий", "червона": "червоний", "синя": "синій"}
MASC_RU = {"черная": "черный", "белая": "белый", "серая": "серый", "бежевая": "бежевый", "коричневая": "коричневый",
           "серебристая": "серебристый", "оранжевая": "оранжевый", "красная": "красный", "синяя": "синий"}
MAKERS = [(r"[cс]ong\s*s?h?ang|consan", "CONGSHANG"), (r"laofen", "Laofen"), (r"\b3[mм]\b", "3M")]


def _f(pat, s):
    return re.search(pat, s, re.I)


def _param(params, *names):
    for n in names:
        for k, v in params.items():
            if k.lower() == n.lower() and v:
                return v
    return None


def size_cm(name, params=None):
    """(ширина, довжина) у см з назви постачальника."""
    m = re.search(r"(\d{2,3})\s*[xх×*]\s*(\d{2,3})", name, re.I)
    return (int(m.group(1)), int(m.group(2))) if m else None


def param_width_cm(params):
    """Ширина рулону з характеристик, якщо вона правдоподібна (30/50/100 см), інакше None."""
    w = _param(params, "Ширина рулона")
    try:
        if w:
            w = float(w.replace(",", "."))
        else:
            w = _param(params, "Ширина")
            w = float(w.replace(",", ".")) * 100 if w else None
    except ValueError:
        return None
    return int(round(w)) if w and int(round(w)) in (30, 50, 100) else None


def parse(name, cat, params):
    s = re.sub(r"\s+", " ", name.replace("ᐅ", " ")).strip()
    a = {"src": s, "kind": None, "pattern": None, "finish": None, "color": None, "size": size_cm(s, params),
         "maker": next((m for p, m in MAKERS if _f(p, s)), None), "premium": bool(_f(r"premium", s)),
         "thick": (re.search(r"(\d[.,]\d)\s*мм", s) or [None, None])[1], "pu": bool(_f(r"поліуретан|полиуретан", s))}
    for p, ua, ru in COLORS:
        if _f(p, s):
            a["color"] = (ua, ru); break
    if a["color"] is None:
        c = (_param(params, "Цвет", "Цвет корпуса") or "").lower()
        a["color"] = next(((ua, ru) for p, ua, ru in COLORS if _f(p, c)), None)
    if _f(r"повербанк|power\s*bank|акумулятор|аккумулятор", s) or "мобільн" in cat.lower():
        a["kind"] = "powerbank"
        return a
    if _f(r"алькантар", s):
        a["kind"] = "alcantara_foam" if _f(r"поролон", s) else "alcantara"
    elif _f(r"кожзам|екошкір|экокож", s):
        a["kind"] = "ecoleather"
    else:
        a["kind"] = "film"
        for p, ua, ru in PATTERNS:
            m = _f(p, s)
            if m:
                d = next((g for g in m.groups() if g), "") if m.groups() else ""
                a["pattern"] = (ua.format(d=d), ru.format(d=d))
                break
        if a["pattern"] is None and _f(r"глян|мат", s):
            a["pattern"] = ("", "")                 # однотонна: «чорна матова», «чорний глянець»
    for p, ua, ru in FINISH:
        if _f(p, s):
            a["finish"] = (ua, ru); break
    return a


def _join(*parts):
    return re.sub(r"\s+", " ", " ".join(p for p in parts if p)).strip(" ,")


def _sz(a):
    return f"{a['size'][0]}×{a['size'][1]} см" if a["size"] else ""


def powerbank(src):
    s = re.sub(r"ᐅ|\(|\)", " ", src)
    s = re.sub(r"(?i)power\s*bank(?=\s+[A-Za-z])", " ", s)          # «Power Bank Xiaomi …» — зайве; «Mi Power Bank 3» лишаємо
    s = re.sub(r"(?i)портативн\w*|зовнішн\w*|внешн\w*|магнітн\w*|магнитн\w*|акк?умулятор|повербанк|"
               r"безпровідн\w*|бездротов\w*|з\s+бездротовою\s+зарядкою|з\b|super fast charging|li\s*fepo4", " ", s)
    s = re.sub(r"(?i)\bmah\b|\bman\b", "mAh", s)
    s = re.sub(r"(?i)(\d+)\s*mAh", r"\1 mAh", s)
    s = re.sub(r"(?i)(\d+)\s*w\b", r"\1W", s)
    s = re.sub(r"(?i)\b(white|dark gray|оранжевий|сірий|сріблястий)\b", "", s)
    s = re.sub(r"[,]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    m = re.search(r"\bV-Power\b", s)                              # бренд — на початок
    if m and not s.startswith("V-Power"):
        s = "V-Power " + re.sub(r"\s*V-Power\s*", " ", s).strip()
    return s


def build(name, cat, params, size=None):
    """→ {"vintex": (ua, ru), "vibewear": (ua, ru), "nanamoda": (ua, ru), "check": str}
    size — виправлений розмір (ширина, довжина), якщо назва постачальника помилкова."""
    a = parse(name, cat, params)
    if size:
        a["size"] = size
    sz, mk = _sz(a), a["maker"] or ""
    col_ua, col_ru = a["color"] or ("", "")
    fin_ua, fin_ru = a["finish"] or ("", "")
    check = ""
    if a["kind"] == "powerbank":
        core = powerbank(a["src"])
        mag = bool(_f(r"magsafe|магніт|магнит", a["src"]))
        t_ua = "Магнітний павербанк" if mag else "Павербанк"
        t_ru = "Магнитный павербанк" if mag else "Павербанк"
        col_ua_m, col_ru_m = MASC_UA.get(col_ua, ""), MASC_RU.get(col_ru, "")
        wl_ua = " з бездротовою зарядкою MagSafe" if mag else ""
        wl_ru = " с беспроводной зарядкой MagSafe" if mag else ""
        core = re.sub(r"(?i)magsafe|V-Power", lambda m: m.group(0), core)
        core = re.sub(r"(?i)\s*magsafe\s*", " ", core).strip()
        return {
            "vintex": (_join(t_ua, core, col_ua_m) + wl_ua, _join(t_ru, core, col_ru_m) + wl_ru),
            "vibewear": (_join(t_ua, core, col_ua_m, "— зовнішній акумулятор" + wl_ua),
                         _join(t_ru, core, col_ru_m, "— внешний аккумулятор" + wl_ru)),
            "nanamoda": (_join(core, "— павербанк", col_ua_m, wl_ua.strip()), _join(core, "— павербанк", col_ru_m, wl_ru.strip())),
            "check": check}
    if a["kind"] in ("alcantara", "alcantara_foam"):
        foam = a["kind"] == "alcantara_foam"
        base_ua = "Алькантара на поролоні" if foam else "Алькантара самоклеюча"
        base_ru = "Алькантара на поролоне" if foam else "Алькантара самоклеящаяся"
        prem = "Premium" if a["premium"] else ""
        th = f"{a['thick']} мм" if a["thick"] else ""
        mk_th = _join(mk, th)
        return {
            "vintex": (_join(base_ua, prem, "для салону авто", col_ua, sz, mk_th),
                       _join(base_ru, prem, "для салона авто", col_ru, sz, mk_th)),
            "vibewear": (_join("Тканина", "алькантара на поролоні" if foam else "алькантара самоклеюча", col_ua, sz, "для перетяжки салону авто", prem),
                         _join("Ткань", "алькантара на поролоне" if foam else "алькантара самоклеящаяся", col_ru, sz, "для перетяжки салона авто", prem)),
            "nanamoda": (_join("Алькантара", col_ua, sz, "—", "на поролоні" if foam else "самоклеюча", "для авто, меблів", mk),
                         _join("Алькантара", col_ru, sz, "—", "на поролоне" if foam else "самоклеящаяся", "для авто, мебели", mk)),
            "check": check if col_ua and sz else "немає кольору або розміру"}
    if a["kind"] == "ecoleather":
        return {
            "vintex": (_join("Екошкіра самоклеюча", col_ua, sz, "для авто, меблів, одягу", mk),
                       _join("Экокожа самоклеящаяся", col_ru, sz, "для авто, мебели, одежды", mk)),
            "vibewear": (_join("Самоклеюча екошкіра (кожзам)", col_ua, sz, "для ремонту салону авто та меблів", mk),
                         _join("Самоклеящаяся экокожа (кожзам)", col_ru, sz, "для ремонта салона авто и мебели", mk)),
            "nanamoda": (_join("Кожзам самоклеючий", MASC_UA.get(col_ua, col_ua), sz, "—", "екошкіра для меблів і авто", mk),
                         _join("Кожзам самоклеящийся", MASC_RU.get(col_ru, col_ru), sz, "—", "экокожа для мебели и авто", mk)),
            "check": check if sz else "немає розміру"}
    # плівки
    pat_ua, pat_ru = a["pattern"] or ("", "")
    if a["pattern"] is None:
        check = "не визначено фактуру плівки"
    vid_ua = "Поліуретанова плівка" if a["pu"] else "Вінілова плівка"
    vid_ru = "Полиуретановая пленка" if a["pu"] else "Виниловая пленка"
    if "дерево" in pat_ua or "камуфляж" in pat_ua or "шкіру" in pat_ua:
        tail_ua, tail_ru = "самоклеюча", "самоклеящаяся"
    else:
        tail_ua, tail_ru = "самоклеюча", "самоклеящаяся"
    if pat_ua.startswith("карбон") or pat_ua.startswith("Сталь") or pat_ua.startswith("алмазна") or pat_ua.startswith("шліф"):
        pat_v_ua, pat_v_ru = pat_ua, pat_ru
    else:
        pat_v_ua, pat_v_ru = pat_ua, pat_ru
    return {
        "vintex": (_join(vid_ua, pat_ua, tail_ua, fin_ua, col_ua, sz, mk),
                   _join(vid_ru, pat_ru, tail_ru, fin_ru, col_ru, sz, mk)),
        "vibewear": (_join("Самоклеюча плівка", pat_v_ua, fin_ua, col_ua, "для авто", sz),
                     _join("Самоклеящаяся пленка", pat_v_ru, fin_ru, col_ru, "для авто", sz)),
        "nanamoda": (_join("Плівка", pat_ua, col_ua, sz, "—", fin_ua, "для оклеювання авто та інтер'єру"),
                     _join("Пленка", pat_ru, col_ru, sz, "—", fin_ru, "для оклейки авто и интерьера")),
        "check": check}
