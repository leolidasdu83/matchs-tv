"""Lecture de chaque source. Une fonction lire_* analyse des données, une fonction collecter_* les télécharge."""
import gzip, html, io, json, os, re, time, urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from outils import MOIS, UTC, depuis_paris, iso, lire_iso, simplifier, telecharger, texte


def match(ident, comp, journee, dom, ext, debut, statut="prevu", heure=True, **plus):
    return {"id": ident, "competition": comp, "journee": journee, "domicile": dom, "exterieur": ext,
            "debut_utc": iso(debut), "heure_confirmee": heure, "statut": statut, **plus}


def _annee(mois, saison):
    return saison if mois >= 7 else saison + 1


# ---------- EuroLeague ----------
def lire_euroleague(donnees):
    res = []
    for g in donnees["data"]:
        report = re.search("postpon|cancel", str(g.get("gameStatus")), re.I)
        res.append(match(f"el-{g['identifier']}", "euroleague", f"Journée {g['round']}" if g["phaseType"]["code"] == "RS" else g["phaseType"]["name"],
                         g["local"]["club"]["name"], g["road"]["club"]["name"], lire_iso(g["utcDate"]),
                         "termine" if g["played"] else "reporte" if report else "prevu", bool(g["confirmedDate"] and g["confirmedHour"])))
    return res


def collecter_euroleague(ctx):
    b, _ = telecharger(f"https://api-live.euroleague.net/v2/competitions/E/seasons/E{ctx['saison']}/games")
    return lire_euroleague(json.loads(b))


# ---------- Top 14 ----------
def lire_lnr(page, saison):
    """Renvoie (matchs, slugs des journées de la saison)."""
    slugs = []
    d = html.unescape(page)
    i = d.find("<filters-fixtures")
    if i >= 0:
        o = json.JSONDecoder().raw_decode(d[d.find("='{", i) + 2:])[0]
        sid = next((str(s["id"]) for s in o["seasons"] if s["name"] == f"{saison}-{saison + 1}"), None)
        slugs = [w["slug"] for w in o["weeks"].get(sid, [])]
    titre = re.search(r'calendar-results__title [^>]*>\s*([^<]+?)\s*<', page)
    titre = html.unescape(titre.group(1)) if titre else None
    res = []
    for bloc in re.split(r'class="calendar-results__fixture-date', page)[1:]:
        m = re.match(r'[^>]*>\s*([^<]+?)\s*<', bloc)
        j = re.search(r"(\d{1,2})(?:er)? ([a-z]+)", simplifier(m.group(1))) if m else None
        if not j or j.group(2) not in MOIS:
            continue
        mois = MOIS.index(j.group(2)) + 1
        for l in re.split(r'class="match-calendar-line[ "]', bloc)[1:]:
            noms = [html.unescape(x).strip() for x in re.findall(r'class="club-line__name[^"]*"[^>]*>\s*([^<]+?)\s*<', l)]
            if len(noms) < 2:
                continue
            h = re.search(r'match-line__time">\s*(\d{1,2})h(\d{2})', l)
            score = re.search(r'class="match-line__score"[^>]*>\s*\d+ *- *\d+', l)
            ref = re.search(r"/feuille-de-match/[^/]+/[^/]+/(\d+)-", l)
            ident = f"t14-{ref.group(1)}" if ref else f"t14-{saison}-{simplifier(titre)}-{simplifier(noms[0])}".replace(" ", "")
            debut = depuis_paris(_annee(mois, saison), mois, int(j.group(1)), *((int(h.group(1)), int(h.group(2))) if h else (12, 0)))
            report = re.search(r">\s*(?:match )?report[ée]", l, re.I)
            res.append(match(ident, "top14", titre, noms[0], noms[1], debut,
                             "reporte" if report else "termine" if score else "prevu", bool(h),
                             annonces=[html.unescape(a) for a in re.findall(r'alt="([^"]+)"[^>]*class="match-line__broadcaster"', l)]))
    return res, slugs


def collecter_top14(ctx):
    base, s = "https://top14.lnr.fr/calendrier-et-resultats", ctx["saison"]
    page = texte(telecharger(base)[0])
    res, slugs = lire_lnr(page, s)
    actuel = re.search(r"<title>[^<]*journée (\d+)", html.unescape(page))
    i = slugs.index(f"j{actuel.group(1)}") if actuel and f"j{actuel.group(1)}" in slugs else None
    if i is None:  # phases finales : on relit toutes les dernières pages
        suite = [x for x in slugs if not re.fullmatch(r"j\d+", x)]
    else:
        suite = slugs[i + 1:i + 5]
    for slug in suite:
        if slug == "access-top-14":
            continue
        time.sleep(2)
        res += lire_lnr(texte(telecharger(f"{base}/{s}-{s + 1}/{slug}")[0]), s)[0]
    return list({m["id"]: m for m in res}.values())


# ---------- NBA ----------
def lire_nba(jeux):
    res = []
    for g in jeux:
        if not g.get("datetime"):
            d = datetime.fromisoformat(g["date"][:10]).replace(hour=17, tzinfo=UTC)
        else:
            d = lire_iso(g["datetime"])
        st = "reporte" if g.get("postponed") else "termine" if str(g.get("status", "")).startswith("Final") else "prevu"
        res.append(match(f"nba-{g['id']}", "nba", "Play-offs" if g.get("postseason") else "Saison régulière",
                         g["home_team"]["full_name"], g["visitor_team"]["full_name"], d, st, bool(g.get("datetime"))))
    return res


def collecter_nba(ctx):
    cle = os.environ.get("BALLDONTLIE_API_KEY", "").strip()
    if not cle:
        raise RuntimeError("clé balldontlie absente")
    jeux, curseur = [], None
    while True:
        q = {"start_date": (ctx["debut"] - timedelta(days=1)).date(), "end_date": ctx["fin"].date(), "per_page": 100}
        if curseur:
            q["cursor"] = curseur
        d = json.loads(telecharger("https://api.balldontlie.io/v1/games?" + urllib.parse.urlencode(q), {"Authorization": cle})[0])
        jeux += d["data"]
        curseur = (d.get("meta") or {}).get("next_cursor")
        if not curseur:
            return lire_nba(jeux)
        time.sleep(13)  # offre gratuite : 5 requêtes par minute


# ---------- Volley ----------
def lire_lnv(octets, comp, saison):
    res = []
    for m in ET.fromstring(octets).iter("Match"):
        v = lambda k: (m.findtext(k) or "").strip()
        try:
            j, mo, a = map(int, v("Date").split("-"))
        except ValueError:
            continue
        h = re.match(r"(\d{2}):(\d{2})", v("Heure"))
        sure = bool(h and h.group(0) != "00:00")
        n = re.search(r"\d+", v("Journee"))
        res.append(match(f"{comp}-{saison}-{v('CodeMatch')}", comp, f"Journée {int(n.group())}" if n else v("Journee"), v("EquipeDomicile"), v("EquipeExterieur"),
                         depuis_paris(a, mo, j, *((int(h.group(1)), int(h.group(2))) if sure else (12, 0))),
                         "termine" if v("Score") not in ("", "0-0") else "prevu", sure))
    return res


def collecter_volley_m(ctx):
    return lire_lnv(telecharger("https://www.lnv.fr/xml/calendrier-LAM.xml")[0], "volley_m", ctx["saison"])


def collecter_volley_f(ctx):
    return lire_lnv(telecharger("https://www.lnv.fr/xml/calendrier-LAF.xml")[0], "volley_f", ctx["saison"])


def lire_affiches(page, comp, saison, url):
    """Annonces LNV : « J14 : Sète - Cannes : jeudi 07 janvier (20h) »."""
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)))
    res = []
    for m in re.finditer(r"J(\d+)\s*:\s*([^:(]+?)\s+-\s+([^:(]+?)\s*:\s*\w+ (\d{1,2})(?:er)? (\w+)\s*\((\d{1,2})h(\d{2})?\)", t):
        mois = simplifier(m.group(5))
        if mois in MOIS:
            k = MOIS.index(mois) + 1
            res.append({"competition": comp, "journee": f"Journée {int(m.group(1))}", "equipes": [m.group(2).strip(), m.group(3).strip()],
                        "debut_utc": iso(depuis_paris(_annee(k, saison), k, int(m.group(4)), int(m.group(6)), int(m.group(7) or 0))), "source": url})
    return res


def collecter_affiches(ctx):
    liens, res = set(), []
    for p in ("actualites", "competitions/alterna-volstar", "competitions/saforelle-volstar"):
        liens |= set(re.findall(r'href="(actualites/[^"]*programmation-tv-(?:alterna|saforelle)[^"]*)"', texte(telecharger("https://www.lnv.fr/" + p)[0])))
        time.sleep(1)
    for l in sorted(liens):
        url = "https://www.lnv.fr/" + l
        res += lire_affiches(texte(telecharger(url)[0]), "volley_m" if "alterna" in l else "volley_f", ctx["saison"], url)
        time.sleep(1)
    if not res:
        raise RuntimeError("aucune annonce TV lisible sur lnv.fr")
    # Les anciennes annonces quittent la page : on les garde.
    tout = {(a["competition"], a["journee"]): a for a in (ctx["ancien"] or []) + res}
    return [a for a in tout.values() if lire_iso(a["debut_utc"]) > ctx["debut"] - timedelta(days=7)]


# ---------- Guide TV ----------
SPORT = {"nba": r"\bnba\b", "euroleague": r"\beuroligue\b|\beuroleague\b", "top14": r"\btop 14\b", "volley_m": r"\balterna volstar\b|\bspikeligue\b|\bligue a\b.*\bvolley|\bvolley.*\bligue a\b",
         "volley_f": r"\bsaforelle volstar\b|\bligue a\b.*\bvolley"}
EMISSION = r"\bavant match\b|\bdebrief\b|\bmagazine\b|\bbest of\b|\bresume\b(?! de la rencontre)|ca se passe sur|canal rugby club|\bodyssee\b|\bextra\b"


VERSION_GUIDE = 2  # à augmenter si lire_guide change, pour relire le guide même s'il n'a pas bougé


def lire_guide(flux, chaines):
    res, noms = [], {}
    motifs = {c: re.compile(v["motif"]) for c, v in chaines.items()}
    for _, e in ET.iterparse(flux):
        if e.tag == "channel":
            noms[e.get("id")] = e.findtext("display-name")
        elif e.tag == "programme":
            ch = e.get("channel")
            comps = [c for c, r in motifs.items() if r.search(ch)]
            if comps:
                titre = " / ".join(x.text or "" for x in e if x.tag in ("title", "sub-title"))
                desc = " ".join(x.text or "" for x in e if x.tag == "desc")
                s = simplifier(titre + " " + desc)
                deb, fin = (datetime.strptime(e.get(k), "%Y%m%d%H%M%S %z") for k in ("start", "stop"))
                if fin - deb >= timedelta(minutes=75) and not re.search(EMISSION, simplifier(titre)):
                    for c in comps:
                        if re.search(SPORT[c], simplifier(titre) if c in ("nba", "euroleague") else s):
                            res.append({"competition": c, "chaine": noms.get(ch, ch), "debut_utc": iso(deb), "fin_utc": iso(fin), "titre": titre, "description": desc[:400]})
            e.clear()
    return res


def collecter_guide(ctx):
    meta = ctx["meta"]
    e = {"If-Modified-Since": meta["modifie"]} if meta.get("modifie") and ctx["ancien"] and meta.get("version") == VERSION_GUIDE else {}
    b, h = telecharger("https://xmltvfr.fr/xmltv/xmltv_fr.xml.gz", e, 120)
    if b is None:
        return ctx["ancien"]
    if h.get("Last-Modified"):
        meta["modifie"] = h["Last-Modified"]
    res = lire_guide(gzip.open(io.BytesIO(b)) if b[:2] == b"\x1f\x8b" else io.BytesIO(b), ctx["chaines"])
    if not res:
        raise RuntimeError("guide TV vide")
    meta["version"] = VERSION_GUIDE
    return res


COLLECTEURS = {"top14": collecter_top14, "euroleague": collecter_euroleague, "nba": collecter_nba, "volley_m": collecter_volley_m,
               "volley_f": collecter_volley_f, "affiches_lnv": collecter_affiches, "guide_tv": collecter_guide}
