#!/usr/bin/env python3
"""Чернетка назв і описів плівки / алькантари / екошкіри / павербанків для VibeWear і Nana-moda.

Джерело — Vintex (назви вручну, описи з розділами). Факти (характеристики, переваги, де застосовують,
як наклеїти, сумісність) беремо з опису Vintex; вступ, заголовки і порядок розділів у кожного магазину
свої, щоб картки не були копіями. Розділи, що стосуються лише Vintex (відріжемо будь-яку довжину,
доставка «до обіду», «напишіть нам у чат») — не переносимо.
→ reports/vinil_drafts.json
"""
import html
import json
import re
from pathlib import Path

import vinil_names as vn

DROP = re.compile(r"інший розмір|другой размер|доставка|на що вистачить|на что хватит", re.I)
KEYS = {  # заголовок Vintex → ключ
    "chars": r"характеристик", "benefits": r"переваг|преимуществ", "where": r"де застосов|где примен",
    "howto": r"як наклеїти|как наклеить", "compat": r"сумісн|совместим",
}


def sections(h):
    h = h or ""
    out = {}
    for m in re.finditer(r"<h3>(.*?)</h3>\s*(<(ul|ol)>(.*?)</\3>|<p>(.*?)</p>)", h, re.S):
        head = html.unescape(m.group(1))
        if DROP.search(head):
            continue
        key = next((k for k, p in KEYS.items() if re.search(p, head, re.I)), None)
        if not key:
            continue
        items = [html.unescape(re.sub(r"<[^>]+>", "", x)).strip() for x in re.findall(r"<li>(.*?)</li>", m.group(4) or "", re.S)]
        out[key] = items
    return out


def ul(items, tag="ul"):
    return f"<{tag}>" + "".join(f"<li>{html.escape(i, quote=False)}</li>" for i in items) + f"</{tag}>" if items else ""


def cap(s):
    return s[:1].upper() + s[1:] if s else s


LEAD = {  # (kind, store, lang) → вступ; {name} {sz} {col} {pat} {th}
    ("film", "vibewear", "ua"): "Вінілова плівка {pat} на клейовій основі для тюнінгу салону й кузова авто, а також техніки та меблів. Розмір {sz}{col_s}.",
    ("film", "vibewear", "ru"): "Виниловая пленка {pat} на клеевой основе для тюнинга салона и кузова авто, а также техники и мебели. Размер {sz}{col_s}.",
    ("film", "nanamoda", "ua"): "Плівка {pat} розміром {sz}{col_s} — щоб змінити вигляд торпедо, порогів, дзеркал чи меблів без фарбування.",
    ("film", "nanamoda", "ru"): "Пленка {pat} размером {sz}{col_s} — чтобы изменить вид торпедо, порогов, зеркал или мебели без покраски.",
    ("alcantara", "vibewear", "ua"): "Тканина з мʼяким ворсом на клейовій основі для перетяжки салону авто: розмір {sz}{col_s}{th_s}.",
    ("alcantara", "vibewear", "ru"): "Ткань с мягким ворсом на клеевой основе для перетяжки салона авто: размер {sz}{col_s}{th_s}.",
    ("alcantara", "nanamoda", "ua"): "Алькантара{col_p} розміром {sz}: оновлює стелю, двері чи торпедо без майстерні — клейовий шар уже нанесений.",
    ("alcantara", "nanamoda", "ru"): "Алькантара{col_p} размером {sz}: обновляет потолок, двери или торпедо без мастерской — клеевой слой уже нанесен.",
    ("alcantara_foam", "vibewear", "ua"): "Тканина з мʼяким ворсом, дубльована поролоном, — для перетяжки стелі та обшивки салону. Розмір {sz}{col_s}.",
    ("alcantara_foam", "vibewear", "ru"): "Ткань с мягким ворсом, дублированная поролоном, — для перетяжки потолка и обшивки салона. Размер {sz}{col_s}.",
    ("alcantara_foam", "nanamoda", "ua"): "Алькантара на поролоні{col_p} розміром {sz} — для перетяжки стелі, стійок і дверних карт.",
    ("alcantara_foam", "nanamoda", "ru"): "Алькантара на поролоне{col_p} размером {sz} — для перетяжки потолка, стоек и дверных карт.",
    ("ecoleather", "vibewear", "ua"): "Штучна шкіра з клейовим шаром для швидкого ремонту й оновлення салону авто та меблів. Розмір {sz}{col_s}.",
    ("ecoleather", "vibewear", "ru"): "Искусственная кожа с клеевым слоем для быстрого ремонта и обновления салона авто и мебели. Размер {sz}{col_s}.",
    ("ecoleather", "nanamoda", "ua"): "Екошкіра на клейовій основі розміром {sz}{col_s} — закриває потертості й пошкодження на сидіннях, дверях і меблях.",
    ("ecoleather", "nanamoda", "ru"): "Экокожа на клеевой основе размером {sz}{col_s} — закрывает потертости и повреждения на сиденьях, дверях и мебели.",
    ("powerbank", "vibewear", "ua"): "{name} — портативний акумулятор, щоб телефон не сів у дорозі чи під час відключень світла.",
    ("powerbank", "vibewear", "ru"): "{name} — портативный аккумулятор, чтобы телефон не сел в дороге или во время отключений света.",
    ("powerbank", "nanamoda", "ua"): "Павербанк, який варто мати під рукою: {name}.",
    ("powerbank", "nanamoda", "ru"): "Павербанк, который стоит иметь под рукой: {name}.",
}
HEAD = {
    "vibewear": {"ua": {"chars": "Основні характеристики", "benefits": "Чому варто обрати", "where": "Для чого підходить",
                        "compat": "Сумісність", "howto": "Поради з наклеювання"},
                 "ru": {"chars": "Основные характеристики", "benefits": "Почему стоит выбрать", "where": "Для чего подходит",
                        "compat": "Совместимость", "howto": "Советы по наклейке"}},
    "nanamoda": {"ua": {"chars": "Параметри", "benefits": "Переваги", "where": "Де використати", "compat": "З якими телефонами працює",
                        "howto": "Як наклеїти"},
                 "ru": {"chars": "Параметры", "benefits": "Преимущества", "where": "Где использовать", "compat": "С какими телефонами работает",
                        "howto": "Как наклеить"}},
}
ORDER = {"vibewear": ["chars", "benefits", "where", "compat", "howto"], "nanamoda": ["benefits", "where", "compat", "chars"]}


def describe(store, lang, kind, name, a, sec):
    col = a["color"][0 if lang == "ua" else 1] if a["color"] else ""
    pat = (a["pattern"] or ("", ""))[0 if lang == "ua" else 1] or ("" if lang == "ua" else "")
    fin = (a["finish"] or ("", ""))[0 if lang == "ua" else 1]
    pat = " ".join(x for x in (pat, fin) if x) or ("однотонна" if lang == "ua" else "однотонная")
    sz = vn._sz(a)
    th = f"{a['thick']} мм" if a.get("thick") else ""
    th_s = (f", товщина {th}" if lang == "ua" else f", толщина {th}") if th else ""
    col_s = f", {col}" if col else ""
    col_p = f" {col}" if col else ""
    lead = LEAD[(kind, store, lang)].format(name=name, sz=sz, col_s=col_s, col_p=col_p, pat=pat, th_s=th_s)
    parts = [f"<p>{html.escape(lead, quote=False)}</p>"]
    for k in ORDER[store]:
        items = sec.get(k)
        if not items:
            continue
        h = HEAD[store][lang][k]
        if store == "nanamoda" and k == "where":
            parts.append(f"<h3>{h}</h3><p>{html.escape(cap(', '.join(items)), quote=False)}.</p>")
        else:
            parts.append(f"<h3>{h}</h3>" + ul(items, "ol" if k == "howto" else "ul"))
    return "".join(parts)


def pb_names(ua, ru):
    """Павербанки: беремо ручні назви Vintex, міняємо лише порядок слів під шаблон магазину."""
    def split(n, lang):
        n = re.sub(r"\s*—.*$", "", n or "")
        col = ""
        m = re.search(r",\s*([^,]+)$", n)
        if m and not re.search(r"\d|акумулятор|аккумулятор", m.group(1)):
            col, n = m.group(1).strip(), n[:m.start()]
        mag = bool(re.search(r"магніт|магнит", n, re.I))
        core = re.sub(r"(?i)^(магнітний|магнитный)?\s*павербанк\s*", "", n).strip()
        return core, col, mag
    c_ua, col_ua, mag = split(ua, "ua")
    c_ru, col_ru, _ = split(ru, "ru")
    t_ua, t_ru = ("Магнітний павербанк", "Магнитный павербанк") if mag else ("Павербанк", "Павербанк")
    j = lambda *p: re.sub(r"\s+", " ", " ".join(x for x in p if x)).strip()
    return {"vibewear": (j(t_ua, c_ua, col_ua, "— зовнішній акумулятор"), j(t_ru, c_ru, col_ru, "— внешний аккумулятор")),
            "nanamoda": (j(c_ua, "—", t_ua.lower(), col_ua), j(c_ru, "—", t_ru.lower(), col_ru)), "check": ""}


COL_RU = re.compile(r"^(золотист|серебрист|перламутр|черн|бел|бежев|сер|граф|коричн|красн|син|темно|светло|фиолет|оранж|зел|желт|розов|золот|серебр|бордов|кремов|молочн|бирюз|голуб)", re.I)


def is_color(w, lang):
    w = w.strip("«»(),").lower()
    if not w:
        return False
    if lang == "ua":
        import ai_compact as ac
        return all(p and _ua_col(p) for p in w.split("-"))
    return all(COL_RU.match(p) for p in w.split("-"))


def _ua_col(p):
    import ai_compact as ac
    return (p not in ac.WORDS and ac.tr_color_word(p)) or re.match(r"^(золотист|сріблист|сріблят|графітов|перламутров)", p)


PURPOSE = {  # kind → (VibeWear UA, VibeWear RU, Nana UA, Nana RU)
    "film": ("для салону та кузова авто", "для салона и кузова авто", "для авто, техніки й меблів", "для авто, техники и мебели"),
    "alcantara": ("для перетяжки салону авто", "для перетяжки салона авто", "для стелі, дверей і торпедо", "для потолка, дверей и торпедо"),
    "alcantara_foam": ("для перетяжки стелі авто", "для перетяжки потолка авто", "для стелі та обшивки салону", "для потолка и обшивки салона"),
    "ecoleather": ("для ремонту салону авто та меблів", "для ремонта салона авто и мебели", "для сидінь, дверей і меблів", "для сидений, дверей и мебели"),
}


def vinil_names_from_vintex(ua, ru, kind):
    """Назви VibeWear / Nana-moda з ручної назви Vintex: ті самі факти, інший порядок і закінчення."""
    def split(n, lang):
        n = re.sub(r"\s+—.*$", "", n or "").strip()
        n = re.sub(r"\s*\([^)]*,[^)]*\)", "", n)                    # (чорна, срібна, …) — кілька кольорів
        m = re.search(r"(\d{2,3})\s*[хx×*]\s*(\d{2,3})\s*см", n)
        size = f"{m.group(1)}×{m.group(2)} см" if m else ""
        head, tail = (n[:m.start()], n[m.end():]) if m else (n, "")
        extras = [e.strip() for e in re.split(r",\s+", tail.strip(" ,")) if e.strip()]
        head = head.strip(" ,")
        head = re.sub(r"\bсамоклейн(а|ий|і)\b", lambda x: {"а": "самоклеюча", "ий": "самоклеючий", "і": "самоклеючі"}[x.group(1)], head)
        toks = head.split()
        ci = [i for i, t in enumerate(toks) if i > 0 and is_color(t, lang)]
        if not ci:
            return head, "", size, extras, False
        a = b = ci[0]
        if b + 1 < len(toks) and re.match(r"графіт|графит", toks[b + 1]):
            b += 1
        if b + 1 < len(toks) and toks[b + 1].startswith("("):
            while b + 1 < len(toks) and not toks[b].endswith(")"):
                b += 1
        color = " ".join(toks[a:b + 1])
        core = " ".join(toks[:a] + toks[b + 1:])
        return core, color, size, extras, b > a
    out = {}
    for lang, n in (("ua", ua), ("ru", ru)):
        core, color, size, extras, multi = split(n, lang)
        p = PURPOSE.get(kind, PURPOSE["film"])
        vw_p, nm_p = (p[0], p[2]) if lang == "ua" else (p[1], p[3])
        j = lambda *x: re.sub(r"\s+", " ", " ".join(y for y in x if y)).strip()
        sk = "самоклеюча" if lang == "ua" else "самоклеящаяся"
        vw_core = core if re.search(r"самокле", core, re.I) or kind == "powerbank" else f"{sk.capitalize()} {core[:1].lower() + core[1:]}"
        out[("vibewear", lang)] = j(vw_core, color, size, vw_p) + (", " + ", ".join(extras) if extras else "")
        nm_core = j(color.capitalize(), core[:1].lower() + core[1:]) if color and not multi else j(core, color)
        out[("nanamoda", lang)] = j(nm_core, size, "—", nm_p + (", " + ", ".join(extras) if extras else ""))
    return {"vibewear": (out[("vibewear", "ua")], out[("vibewear", "ru")]),
            "nanamoda": (out[("nanamoda", "ua")], out[("nanamoda", "ru")]), "check": ""}


def main():
    vt = json.loads(Path("reports/vinil_export_vintex.json").read_text(encoding="utf-8"))
    out = []
    for x in vt:
        params = x["params"] if isinstance(x["params"], dict) else {}
        size = tuple(x["size"]) if x.get("size") else None
        src = re.sub(r"\s+—.*$", "", x["name_uk"] or "")          # без хвоста «— для салону авто»
        multi = re.search(r"\(([^)]*,[^)]*)\)", x["name_uk"] or "")
        if multi:   # одна картка — кілька кольорів на вибір: колір у назві не вказуємо
            src = re.sub(r"\s*\([^)]*\)", "", src)
            params = {k: v for k, v in params.items() if "цвет" not in k.lower()}
        names = vn.build(src, x["cat"], params, size)
        if vn.parse(src, x["cat"], params)["kind"] == "powerbank":
            names = pb_names(x["name_uk"], x["name_ru"])
        else:
            names = vinil_names_from_vintex(x["name_uk"], x["name_ru"], vn.parse(src, x["cat"], params)["kind"])
        if False:
            prem = "Premium" if re.search(r"premium", x["name_uk"] or "", re.I) else ""
            mk = "Laufen" if "Laufen" in (x["name_uk"] or "") else ""
            for st in ("vibewear", "nanamoda"):
                ua, ru = names[st]
                add = " ".join(w for w in (prem, mk) if w and w not in ua)
                if add:
                    names[st] = (f"{ua} {add}", f"{ru} {add}")
        a = vn.parse(src, x["cat"], params)
        if size:
            a["size"] = size
        if multi:
            a["color"] = None
        kind = a["kind"]
        sec_ua, sec_ru = sections(x["desc_uk"]), sections(x["desc_ru"])
        row = {"ext": x["ext"], "vintex_ua": x["name_uk"], "vintex_ru": x["name_ru"], "kind": kind, "check": names.get("check", "")}
        for st in ("vibewear", "nanamoda"):
            ua, ru = names[st]
            row[f"{st}_name_ua"], row[f"{st}_name_ru"] = ua, ru
            row[f"{st}_desc_ua"] = describe(st, "ua", kind, ua, a, sec_ua)
            row[f"{st}_desc_ru"] = describe(st, "ru", kind, ru, a, sec_ru)
        out.append(row)
    Path("reports/vinil_drafts.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(out))


if __name__ == "__main__":
    main()
