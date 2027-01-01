"""Temps (Paris/UTC), noms d'équipes et téléchargement."""
import re, unicodedata, urllib.request, gzip
from datetime import datetime, timedelta, timezone

UTC = timezone.utc
AGENT = "Mozilla/5.0 (compatible; personal-sports-schedule)"
MOIS = ["janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout", "septembre", "octobre", "novembre", "decembre"]


def _dernier_dimanche(annee, mois):
    """01:00 UTC le dernier dimanche du mois : instant du changement d'heure européen (mars et octobre)."""
    d = datetime(annee, mois, 31, 1, tzinfo=UTC)
    return d - timedelta(days=(d.weekday() + 1) % 7)


def decalage_paris(instant):
    i = instant.astimezone(UTC)
    ete = _dernier_dimanche(i.year, 3) <= i < _dernier_dimanche(i.year, 10)
    return timedelta(hours=2 if ete else 1)


def vers_paris(instant):
    return instant.astimezone(timezone(decalage_paris(instant)))


def depuis_paris(annee, mois, jour, heure=0, minute=0):
    naif = datetime(annee, mois, jour, heure, minute, tzinfo=UTC)
    for h in (2, 1):
        u = naif - timedelta(hours=h)
        if decalage_paris(u) == timedelta(hours=h):
            return u
    return naif - timedelta(hours=1)  # heure inexistante (passage à l'heure d'été)


def iso(d):
    return d.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def lire_iso(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(UTC)


def simplifier(s):
    s = (s or "").lower().replace("œ", "oe").replace("’", "'")
    s = "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


class Equipes:
    def __init__(self, config):
        self.alias = {c: {n: {simplifier(x) for x in [n, *a]} for n, a in e.items() if not c.startswith("_")} for c, e in config.items()}

    def officiel(self, comp, nom):
        s = simplifier(nom)
        for n, a in self.alias.get(comp, {}).items():
            if s in a:
                return n
        return None

    def dans_texte(self, comp, texte):
        """Équipes citées dans un texte. L'alias le plus long gagne (« Bordeaux-Bègles » avant « Bordeaux »)."""
        t, trouves = f" {simplifier(texte)} ", set()
        for a, n in sorted(((a, n) for n, l in self.alias.get(comp, {}).items() for a in l), key=lambda x: -len(x[0])):
            if f" {a} " in t:
                trouves.add(n)
                t = t.replace(f" {a} ", " | ")
        return trouves


def telecharger(url, entetes=None, delai=60):
    """Renvoie (octets, en-têtes), ou (None, en-têtes) si le serveur répond « pas modifié »."""
    r = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept-Encoding": "gzip", **(entetes or {})})
    try:
        with urllib.request.urlopen(r, timeout=delai) as f:
            b = f.read()
            return (gzip.decompress(b) if f.headers.get("Content-Encoding") == "gzip" else b), f.headers
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return None, e.headers
        raise


def texte(octets):
    try:
        return octets.decode("utf-8")
    except UnicodeDecodeError:
        return octets.decode("cp1252", "replace")
