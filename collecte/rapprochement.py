"""Associe les matchs aux chaînes. Ne déduit rien de sûr sans preuve."""
import re
from datetime import timedelta
from outils import lire_iso, simplifier, vers_paris

AVANT, APRES = timedelta(minutes=30), timedelta(minutes=20)
# beIN ouvre ses créneaux NBA environ 10 minutes après l'heure officielle, jamais longtemps avant.
AVANT_NON_NOMME = {"nba": timedelta(minutes=10)}
# Textes passe-partout du guide : les équipes qui y sont citées ne sont que des exemples.
PASSE_PARTOUT = re.compile(r"^(diffusion d un match|retransmission d un match|a suivre|suivez les rencontres)\b")


def diffusion(chaine, service, statut, source, services):
    return {"chaine": chaine, "service": service, "statut": statut, "acces": services[service]["acces"] if service else None, "source": source}


def _service(chaine):
    c = simplifier(chaine)
    return "canal" if c.startswith("canal") else "bein" if c.startswith("bein") else "gratuit"


def _chaine_lnr(nom):
    return re.sub(r"canal \+", "Canal+", nom, flags=re.I)


def creneaux(m, guide, matchs, equipes):
    """Créneaux du guide à l'heure du match : (sûrs, possibles). L'heure officielle élimine les rediffusions."""
    debut, duo = lire_iso(m["debut_utc"]), {m["domicile"], m["exterieur"]}
    surs, possibles = [], []
    if not m["heure_confirmee"]:
        return surs, possibles
    for g in guide:
        d = lire_iso(g["debut_utc"])
        if g["competition"] != m["competition"] or not debut - AVANT <= d <= debut + APRES:
            continue
        txt = g["titre"] + ("" if PASSE_PARTOUT.match(simplifier(g["description"])) else " " + g["description"])
        j, n = re.search(r"\b(\d+) ?(?:e|eme|ere|er) journee", simplifier(txt)), re.search(r"Journée (\d+)", m["journee"] or "")
        if j and n and j.group(1) != n.group(1):
            continue
        cites = equipes.dans_texte(m["competition"], txt)
        if duo <= cites:
            surs.append(g)
        elif not cites - duo and "multiplex" not in simplifier(txt):
            avant = AVANT_NON_NOMME.get(m["competition"], AVANT)
            if d < debut - avant:
                continue
            autres = [x for x in matchs if x is not m and x["competition"] == m["competition"] and x["statut"] == "prevu"
                      and not x.get("exclusif_ailleurs") and lire_iso(x["debut_utc"]) - avant <= d <= lire_iso(x["debut_utc"]) + APRES]
            if not autres:
                possibles.append(g)
    return surs, possibles


def diffuser(m, matchs, guide, affiches, prime, regles, equipes):
    c, r, sv = m["competition"], regles["competitions"][m["competition"]], regles["services"]
    D = lambda *a: diffusion(*a, sv)
    duo = {m["domicile"], m["exterieur"]}
    surs, poss = creneaux(m, guide, matchs, equipes)
    res = []

    if c == "top14":
        annonces = m.get("annonces") or []
        live = sorted({g["chaine"] for g in surs if "Live" in g["chaine"]})
        multi = len([x for x in matchs if x["competition"] == c and x["debut_utc"] == m["debut_utc"]]) >= 3
        for a in annonces:
            a = _chaine_lnr(a)
            if a == "Canal+ Live" and live:
                res += [D(x, "canal", "confirmee", "LNR + guide TV") for x in live[:1]]
            elif a == "Canal+" and multi and len(annonces) > 1:
                res.append(D("Canal+ (multiplex)", "canal", "confirmee", "LNR"))
            else:
                res.append(D(a, _service(a), "confirmee", "LNR"))
        res.sort(key=lambda x: "multiplex" in x["chaine"])
        if not res:
            res = [D(g["chaine"], _service(g["chaine"]), "confirmee", "guide TV") for g in surs]
        if not res:
            res = [D(r["par_defaut"]["chaine"], r["par_defaut"]["service"], "probable", "règle")]
        f = r.get("finale_en_plus")
        if f and simplifier(m["journee"]) == "finale" and not any(x["chaine"] == f["chaine"] for x in res):
            res.append(D(f["chaine"], f["service"], f["statut"], "règle"))

    elif c in ("euroleague", "nba"):
        p = next((p for p in prime if c == "nba" and p["duo"] == duo and p["date"] == str(vers_paris(lire_iso(m["debut_utc"])).date())), None)
        if p:
            res.append(D("Prime Video", "gratuit" if p.get("gratuit") else "prime", p["statut"], p["source"]))
        if not (p and p.get("exclusif")):
            res += [D(g["chaine"], "bein", "confirmee", "guide TV") for g in surs]
            if not surs:
                res += [D(g["chaine"], "bein", "probable", "guide TV, match non nommé") for g in poss]
            if not surs and not poss and duo & set(r.get("equipes_bein", [])):
                res.append(D("beIN SPORTS (chaîne à confirmer)", "bein", "probable", "règle"))
        if r.get("toujours"):
            res.append(D(r["toujours"]["chaine"], r["toujours"]["service"], "probable", "règle"))

    else:
        a = next((a for a in affiches if a["competition"] == c and a["journee"] == m["journee"]), None)
        af = r["affiche"]
        est_affiche = a and {equipes.officiel(c, x) for x in a["equipes"]} == duo
        if surs or (est_affiche and poss):
            g = surs or poss
            res = [D(x["chaine"], af["service"], "confirmee", "LNV + guide TV" if est_affiche else "guide TV") for x in g]
        elif est_affiche:
            res = [D(af["chaine"], af["service"], "confirmee" if af["exacte"] else "probable", a["source"])]
        else:
            # Sans annonce pour la journée, ce match peut encore devenir l'affiche télévisée.
            res = [D(r["ligue"]["chaine"] + ("" if a else " (à confirmer)"), r["ligue"]["service"], "probable", "règle")]

    vus, uniques = set(), []
    for x in res:
        if x["chaine"] not in vus:
            vus.add(x["chaine"])
            uniques.append(x)
    return uniques or [D("Diffusion à confirmer", None, "inconnue", None)]


def jour_affichage(m, regles):
    """Jour de la soirée : un match NBA à 01:30 appartient à la soirée de la veille."""
    p = vers_paris(lire_iso(m["debut_utc"]))
    nuit = p.hour < regles["competitions"][m["competition"]].get("soiree_precedente_avant_heure", 0) and m["heure_confirmee"]
    return str((p - timedelta(days=1)).date() if nuit else p.date()), nuit
