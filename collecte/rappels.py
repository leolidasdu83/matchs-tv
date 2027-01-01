"""Un petit fichier calendrier par match à venir, avec une alerte 30 minutes avant (docs/rappels/)."""
from datetime import timedelta
from outils import iso, lire_iso


def _texte(s):
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", " ")


def _plier(ligne):
    """Le format limite une ligne à 75 octets ; la suite commence par une espace."""
    res, n = "", 0
    for c in ligne:
        k = len(c.encode())
        if n + k > 73:
            res, n = res + "\r\n ", 1
        res, n = res + c, n + k
    return res


def calendrier(m, competition):
    h = lambda d: iso(d).replace("-", "").replace(":", "")
    debut, chaines = lire_iso(m["debut_utc"]), ", ".join(d["chaine"] + (" (probable)" if d["statut"] == "probable" and "confirmer" not in d["chaine"] else "") for d in m["diffusions"])
    titre = f"{m['domicile']} - {m['exterieur']}"
    l = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//matchs-tv//FR", "BEGIN:VEVENT", f"UID:{m['id']}@matchs-tv", f"DTSTAMP:{h(debut)}",
         f"DTSTART:{h(debut)}", f"DTEND:{h(debut + timedelta(hours=2))}", f"SUMMARY:{_texte(titre)}", f"LOCATION:{_texte(chaines)}", f"DESCRIPTION:{_texte(competition + ' - ' + chaines)}",
         "BEGIN:VALARM", "ACTION:DISPLAY", "TRIGGER:-PT30M", f"DESCRIPTION:{_texte(titre)}", "END:VALARM", "END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(map(_plier, l)) + "\r\n"


def publier(matchs, competitions, dossier, maintenant):
    """Ajoute m["rappel"] aux matchs concernés et supprime les fichiers devenus inutiles."""
    dossier.mkdir(parents=True, exist_ok=True)
    gardes = set()
    for m in matchs:
        if m["statut"] == "prevu" and m["heure_confirmee"] and lire_iso(m["debut_utc"]) > maintenant:
            nom = f"{m['id']}.ics"
            (dossier / nom).write_bytes(calendrier(m, competitions[m["competition"]]).encode())
            m["rappel"] = f"rappels/{nom}"
            gardes.add(nom)
    for f in dossier.glob("*.ics"):
        if f.name not in gardes:
            f.unlink()
