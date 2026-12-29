"""Met un texte français en toutes lettres : Supertonic lit mal les chiffres, les unités et les sigles."""
import re

from num2words import num2words

MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
UNITES = [  # (écriture, singulier, pluriel, féminin)
    (r"km/h", "kilomètre heure", "kilomètres heure", False),
    (r"°\s*C|℃", "degré", "degrés", False),
    (r"°", "degré", "degrés", False),
    (r"%", "pour cent", "pour cent", False),
    (r"€|euros?|EUR", "euro", "euros", False),
    (r"\$", "dollar", "dollars", False),
    (r"Gio|Go", "giga", "gigas", False),
    (r"Mio|Mo", "méga", "mégas", False),
    (r"Kio|ko|Ko", "kilo octet", "kilo octets", False),
    (r"To", "téra", "téras", False),
    (r"kWh", "kilowattheure", "kilowattheures", False),
    (r"kW", "kilowatt", "kilowatts", False),
    (r"W", "watt", "watts", False),
    (r"km", "kilomètre", "kilomètres", False),
    (r"cm", "centimètre", "centimètres", False),
    (r"mm", "millimètre", "millimètres", False),
    (r"m²", "mètre carré", "mètres carrés", False),
    (r"kg", "kilo", "kilos", False),
    (r"ms", "milliseconde", "millisecondes", True),
    (r"min", "minute", "minutes", True),
    (r"m", "mètre", "mètres", False),
    (r"g", "gramme", "grammes", False),
    (r"s", "seconde", "secondes", True),
]
# Noms féminins courants après un nombre finissant par « un ».
FEMININS = r"heures?|minutes?|secondes?|millisecondes?|personnes?|fois|années?|semaines?|journées?|lampes?|alertes?|pannes?|erreurs?|étapes?|choses?|pages?|tâches?|voitures?|pièces?|cuillères?|tasses?"
LETTRES = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", (
    "a bé cé dé e effe gé ache i ji ka elle emme enne o pé ku erre esse té u vé doublevé ixe i-grec zède").split()))
SIGLES = {"RAM": "rame", "NAS": "nasse", "LAN": "lane", "Wi-Fi": "wifi", "n8n": "enne huit enne", "OK": "okay"}
# Sarah détache « dix-huit | heures ». Écrits d'un bloc, ces mots font entendre la liaison.
LIAISONS = [
    ("vingt et une", "vin té uneure"), ("dix huit", "dizuiteure"), ("dix neuf", "dizneuveure"), ("dissette", "dissetteure"),
    ("deux", "deuzeure"), ("trois", "troizeure"), ("quatre", "quatreure"), ("cinq", "cinqueure"), ("six", "sizeure"),
    ("sept", "setteure"), ("huit", "huiteure"), ("neuf", "neuveure"), ("dix", "di zeure"), ("onze", "onzeure"),
    ("douze", "douzeure"), ("treize", "treizeure"), ("quatorze", "quatorzeure"), ("quinze", "quinzeure"), ("seize", "sèzeure"),
    ("vingt", "vinteure"),
]
NOMBRE = r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?"


def entier(n, feminin=False):
    mots = num2words(int(n), lang="fr")
    # La voix avale « dix-sept » et les traits d'union : écrits ainsi, ils sont bien prononcés.
    mots = mots.replace("dix-sept", "dissette").replace("-", " ")
    return re.sub(r"\bun$", "une", mots) if feminin else mots


def nombre(brut, feminin=False):
    brut = re.sub(r"[ \u00a0\u202f]", "", brut).replace(".", ",")
    ent, _, dec = brut.partition(",")
    if not dec:
        return entier(ent, feminin) if len(ent) <= 15 else " ".join(entier(c) for c in ent)
    zeros = len(dec) - len(dec.lstrip("0"))
    suite = ["zéro"] * min(zeros, len(dec)) + ([entier(dec)] if dec.strip("0") else [])
    return f"{entier(ent)} virgule {' '.join(suite)}"


def heure(m):
    h, mn = int(m[1]), int(m[2] or 0)
    if h > 24 or mn > 59:
        return m[0]
    if h == 0:
        return f"minui {entier(mn, True)}" if mn else "minuit"  # sans t, sinon la voix dit « mini »
    return f"{entier(h, True)} heure{'s' if h > 1 else ''}" + (f" {entier(mn, True)}" if mn else "")


def date(m):
    j, mois = int(m[1]), int(m[2])
    if not (1 <= j <= 31 and 1 <= mois <= 12):
        return m[0]
    return f"{'premier' if j == 1 else entier(j)} {MOIS[mois - 1]}" + (f" {entier(m[3])}" if m[3] else "")


def lisible(t):
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"https?://(?:www\.)?([^\s/,;!?]+)[^\s,;!?]*?(?=[.,;!?]*(?:\s|$))", r"\1", t)
    t = re.sub(r"[*_`#~|<>{}\[\]\\]+", " ", t)
    t = re.sub(r"[\U0001F000-\U0001FAFF\u2190-\u21FF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D]", " ", t)
    t = t.replace("’", "'").replace("…", "...").replace("−", "-")
    for avant, apres in SIGLES.items():
        t = re.sub(rf"(?<!\w){re.escape(avant)}(?!\w)", apres, t)
    t = re.sub(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{4}))?\b(?!/)", date, t)
    t = re.sub(r"(?<=\d)(\s?[hH](?:\s?\d{2})?)\s?[-–]\s?(?=\d{1,2}\s?[hH]\b|\d{1,2}[hH]\d)", r"\1 à ", t)
    t = re.sub(r"\b(\d{1,2})\s?[hH](?:\s?(\d{2})(?:\s?(?:min|mn|m)\b)?)?(?!\w)", heure, t)
    t = re.sub(r"\b([01]?\d|2[0-4]):([0-5]\d)(?::[0-5]\d)?\b(?!:)", heure, t)
    # Adresses IP et versions : point par point.
    t = re.sub(r"\b\d+(?:\.\d+){2,}\b", lambda m: " point ".join(entier(x) for x in m[0].split(".")), t)
    t = re.sub(r"\b1(er|ère|re)\b", lambda m: "premier" if m[1] == "er" else "première", t)
    t = re.sub(r"\b(\d+)(?:e|ème)\b", lambda m: num2words(int(m[1]), lang="fr", to="ordinal"), t)
    t = re.sub(rf"(?<![\w-])-(?=\d)", "moins ", t)
    t = re.sub(r"(?<=\d)\s?[-–]\s?(?=\d)", " à ", t)
    for ecrit, un, plusieurs, fem in UNITES:
        def avec_unite(m, un=un, plusieurs=plusieurs, fem=fem):
            v = float(re.sub(r"[^\d,.]", "", m[1]).replace(",", "."))
            return f"{nombre(m[1], fem)} {plusieurs if v >= 2 else un}"
        t = re.sub(rf"(?<![\w.,])({NOMBRE})\s?(?:{ecrit})(?!\w)", avec_unite, t)
    t = re.sub(rf"(?<![\w.,])({NOMBRE})(?=\s+(?:{FEMININS})\b)", lambda m: nombre(m[1], True), t)
    t = re.sub(NOMBRE, lambda m: f" {nombre(m[0])} ", t)
    t = t.replace("%", " pour cent ").replace("&", " et ").replace("+", " plus ").replace("=", " égale ")
    # Sigles épelés : API, VPS, SSH...
    t = re.sub(r"\b[A-Z]{2,5}\b", lambda m: " ".join(LETTRES[c] for c in m[0]) if not re.search(r"[AEIOUY]", m[0][1:]) or m[0] in EPELES else m[0].capitalize(), t)
    t = re.sub(r"\s+", " ", t)
    for avant, apres in LIAISONS:
        t = re.sub(rf"\b{avant} heures?\b", apres, t, flags=re.I)
    # Même défaut pour « vingt | et un » : on attache le t.
    t = re.sub(r"\bvingt et (?=une?\b)", "vin té ", t, flags=re.I)
    t = re.sub(r"\b(trent|quarant|cinquant|soixant)e et (?=une?\b|onze)", r"\1é ", t, flags=re.I)
    t = re.sub(r"\s+([,.])", r"\1", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


EPELES = {"API", "CPU", "GPU", "IA", "USB", "URL", "IP", "PIN", "TTS", "OVH", "SMS"}
