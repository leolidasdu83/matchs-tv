"""Collecte toutes les sources et écrit docs/matches.json. Usage : python collecte/collecte.py"""
import json, sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from outils import UTC, Equipes, iso, lire_iso, vers_paris
import rappels
from rapprochement import diffuser, jour_affichage
from sources import COLLECTEURS

RACINE = Path(__file__).resolve().parent.parent


def lire(p, defaut=None):
    return json.loads(p.read_text("utf-8")) if p.exists() else defaut


def ecrire(p, o):
    p.parent.mkdir(parents=True, exist_ok=True)
    t = p.with_suffix(".tmp")
    t.write_text(json.dumps(o, ensure_ascii=False, indent=1), "utf-8", newline="\n")
    t.replace(p)


def actualiser(nom, collecteur, ctx, dossier, maintenant):
    """Données fraîches, ou dernières données valides si la source est en panne. Renvoie (données, état)."""
    cache = lire(dossier / f"{nom}.json", {"donnees": None, "maj": None, "meta": {}})
    meta = dict(cache.get("meta") or {})
    try:
        d = collecteur({**ctx, "ancien": cache["donnees"], "meta": meta})
        if not d and cache["donnees"]:
            raise RuntimeError("réponse vide")
        ecrire(dossier / f"{nom}.json", {"maj": iso(maintenant), "meta": meta, "donnees": d})
        return d, {"etat": "ok", "donnees_du": iso(maintenant)}
    except Exception as e:  # une source en panne ne doit jamais bloquer les autres
        print(f"[PANNE] {nom} : {type(e).__name__} {e}", file=sys.stderr)
        return cache["donnees"] or [], {"etat": "panne", "donnees_du": cache["maj"], "erreur": f"{type(e).__name__} {e}"[:200]}


def assembler(calendriers, guide, affiches, prime, regles, equipes, maintenant):
    debut, fin = maintenant - timedelta(days=regles["jours_passes"]), maintenant + timedelta(days=regles["jours_futurs"])
    alertes, tous = [], []
    prime = [{**p, "duo": {equipes.officiel("nba", e) for e in p["equipes"]}} for p in prime]
    for comp, (matchs, maj) in calendriers.items():
        for m in matchs:
            if not debut <= lire_iso(m["debut_utc"]) <= fin:
                continue
            m = dict(m, maj_utc=maj)
            for k in ("domicile", "exterieur"):
                n = equipes.officiel(comp, m[k])
                if not n:
                    alertes.append(f"{comp} : équipe inconnue « {m[k]} »")
                m[k] = n or m[k]
            if m["statut"] == "prevu" and m["heure_confirmee"] and lire_iso(m["debut_utc"]) + timedelta(hours=3) < maintenant:
                m["statut"] = "termine"
            tous.append(m)
    for m in tous:
        j = str(vers_paris(lire_iso(m["debut_utc"])).date())
        m["exclusif_ailleurs"] = m["competition"] == "nba" and any(p.get("exclusif") and p["duo"] == {m["domicile"], m["exterieur"]} and p["date"] == j for p in prime)
    for m in tous:
        m["diffusions"] = diffuser(m, tous, guide, affiches, prime, regles, equipes)
        m["jour"], m["nuit"] = jour_affichage(m, regles)
    for a in affiches:
        duo = {equipes.officiel(a["competition"], x) for x in a["equipes"]}
        x = next((m for m in tous if m["competition"] == a["competition"] and m["journee"] == a["journee"] and {m["domicile"], m["exterieur"]} == duo), None)
        if x and x["debut_utc"] != a["debut_utc"]:
            alertes.append(f"horaire différent entre calendrier et annonce LNV : {x['domicile']} - {x['exterieur']} ({x['debut_utc']} / {a['debut_utc']})")
    for m in tous:
        m.pop("annonces", None), m.pop("exclusif_ailleurs", None)
    return sorted(tous, key=lambda m: (m["debut_utc"], m["id"])), sorted(set(alertes))


def principal(racine=RACINE, collecteurs=COLLECTEURS, maintenant=None):
    maintenant = maintenant or datetime.now(UTC)
    regles, equipes = lire(racine / "config/regles.json"), Equipes(lire(racine / "config/equipes.json"))
    ctx = {"saison": regles["saison_debut"], "chaines": regles["chaines_guide"],
           "debut": maintenant - timedelta(days=regles["jours_passes"]), "fin": maintenant + timedelta(days=regles["jours_futurs"])}
    donnees, etats = {}, {}
    # Sites différents en parallèle ; les requêtes vers lnv.fr restent l'une après l'autre.
    lnv = [n for n in collecteurs if n in ("volley_m", "volley_f", "affiches_lnv")]
    groupes = [lnv] + [[n] for n in collecteurs if n not in lnv]
    with ThreadPoolExecutor(5) as pool:
        for lot in pool.map(lambda g: [(n, *actualiser(n, collecteurs[n], ctx, racine / "data", maintenant)) for n in g], groupes):
            for n, d, e in lot:
                donnees[n], etats[n] = d, e
    etats = {n: etats[n] for n in collecteurs}
    cal = {c: (donnees[c], etats[c]["donnees_du"]) for c in regles["competitions"]}
    matchs, alertes = assembler(cal, donnees["guide_tv"], donnees["affiches_lnv"], lire(racine / "config/prime_video.json")["matchs"], regles, equipes, maintenant)
    noms = {c: r["nom"] for c, r in regles["competitions"].items()}
    rappels.publier(matchs, noms, racine / "docs/rappels", maintenant)
    # Nom court pour le widget : le premier alias de config/equipes.json.
    alias = lire(racine / "config/equipes.json")
    courts = {c: {n: a[0] for n, a in alias[c].items() if a} for c in ("top14", "nba")}
    ecrire(racine / "docs/matches.json", {
        "version": 1, "genere_utc": iso(maintenant), "sources": etats, "alertes": alertes,
        "competitions": noms, "noms_courts": courts, "services": regles["services"], "matchs": matchs})
    for a in alertes:
        print("[ALERTE]", a)
    print(f"{len(matchs)} matchs publiés ; en panne : {[n for n, e in etats.items() if e['etat'] != 'ok'] or 'aucune'}")
    return 1 if all(e["etat"] != "ok" for e in etats.values()) else 0


if __name__ == "__main__":
    sys.exit(principal())
