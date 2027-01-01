import io, json, shutil, sys, tempfile, unittest, contextlib
from datetime import datetime, timedelta
from pathlib import Path
R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R / "collecte"))
import collecte, sources
from outils import UTC, Equipes, depuis_paris, iso, lire_iso, vers_paris

REGLES = collecte.lire(R / "config/regles.json")
EQ = Equipes(collecte.lire(R / "config/equipes.json"))
PRIME = collecte.lire(R / "config/prime_video.json")["matchs"]
T0 = datetime(2027, 1, 1, 12, tzinfo=UTC)


def m(comp, dom, ext, debut, journee="Journée 21", **k):
    return sources.match(k.pop("id", f"{comp}-{dom}-{debut}"), comp, journee, dom, ext, lire_iso(debut), **k)


def g(comp, chaine, debut, titre, desc="", duree=120):
    d = lire_iso(debut)
    return {"competition": comp, "chaine": chaine, "debut_utc": iso(d), "fin_utc": iso(d + timedelta(minutes=duree)), "titre": titre, "description": desc}


def publier(matchs, guide=(), affiches=(), prime=(), t=T0):
    cal = {}
    for x in matchs:
        cal.setdefault(x["competition"], ([], iso(t)))[0].append(x)
    return collecte.assembler(cal, list(guide), list(affiches), list(prime), REGLES, EQ, t)


def chaines(x):
    return [(d["chaine"], d["statut"]) for d in x["diffusions"]]


class Heures(unittest.TestCase):
    def test_hiver_et_ete(self):
        self.assertEqual(vers_paris(lire_iso("2027-01-07T19:00:00Z")).hour, 20)
        self.assertEqual(vers_paris(lire_iso("2027-04-16T18:30:00Z")).hour, 20)

    def test_changement_mars(self):  # dimanche 28 mars 2027 : 02:00 -> 03:00
        self.assertEqual(vers_paris(lire_iso("2027-03-28T00:59:00Z")).strftime("%H:%M"), "01:59")
        self.assertEqual(vers_paris(lire_iso("2027-03-28T01:00:00Z")).strftime("%H:%M"), "03:00")

    def test_changement_octobre(self):  # dimanche 31 octobre 2027 : 03:00 -> 02:00
        self.assertEqual(vers_paris(lire_iso("2027-10-31T00:59:00Z")).strftime("%H:%M"), "02:59")
        self.assertEqual(vers_paris(lire_iso("2027-10-31T01:00:00Z")).strftime("%H:%M"), "02:00")

    def test_paris_vers_utc(self):
        for a in ((2027, 1, 7, 20, 0), (2027, 3, 27, 21, 5), (2027, 3, 28, 21, 5), (2027, 6, 26, 21, 0), (2027, 10, 31, 15, 0)):
            self.assertEqual(vers_paris(depuis_paris(*a)).timetuple()[:5], a)

    def test_nba_apres_minuit(self):
        r, _ = publier([m("nba", "San Antonio Spurs", "Memphis Grizzlies", "2027-01-09T00:30:00Z"), m("nba", "Charlotte Hornets", "Cleveland Cavaliers", "2027-01-02T18:00:00Z"),
                        m("nba", "Denver Nuggets", "Detroit Pistons", "2027-01-03T22:30:00Z")])
        self.assertEqual([(x["jour"], x["nuit"]) for x in r], [("2027-01-02", False), ("2027-01-03", False), ("2027-01-08", True)])


class Noms(unittest.TestCase):
    def test_alias(self):
        for c, a, n in [("volley_m", "T.V.B.", "Tours"), ("volley_m", "Spacer's Toulouse", "Toulouse"), ("volley_m", "Spacer’s Toulouse", "Toulouse"), ("top14", "RC Toulonnais", "RC Toulon"),
                        ("euroleague", "Crvena Zvezda Meridianbet Belgrade", "Étoile Rouge"), ("volley_f", "VNVB", "Vandœuvre-Nancy"), ("nba", "Nouvelle-Orléans", "New Orleans Pelicans")]:
            self.assertEqual(EQ.officiel(c, a), n)

    def test_alias_sans_doublon(self):
        for c, e in EQ.alias.items():
            tous = [a for s in e.values() for a in s]
            self.assertEqual(len(tous), len(set(tous)), c)

    def test_anciens_noms_du_volley(self):
        x = '<tv><channel id="beINSPORTS3.fr"><display-name>beIN SPORTS 3</display-name></channel>' + "".join(
            f'<programme start="20270107200000 +0100" stop="20270107223000 +0100" channel="beINSPORTS3.fr"><title>Volley-ball : {t}</title></programme>' for t in ("Marmara SpikeLigue", "Ligue A masculine", "Alterna VOLSTAR", "Ligue des champions")) + "</tv>"
        self.assertEqual(len([c for c in sources.lire_guide(io.BytesIO(x.encode()), REGLES["chaines_guide"]) if c["competition"] == "volley_m"]), 3)

    def test_equipe_inconnue_signalee(self):
        self.assertIn("équipe inconnue", publier([m("top14", "RC Nouveau", "Pau", "2027-01-02T20:00:00Z")])[1][0])


class Diffusions(unittest.TestCase):
    def test_rediffusion_exclue(self):
        r, _ = publier([m("euroleague", "Real Madrid", "Olympiacos Piraeus", "2027-01-07T19:45:00Z"), m("euroleague", "Zalgiris Kaunas", "Paris Basketball", "2027-01-07T18:00:00Z")],
                       [g("euroleague", "beIN SPORTS 1", "2027-01-07T19:45:00Z", "Euroligue masculine / 20e journée : Paris Basketball / Etoile Rouge Belgrade"),
                        g("euroleague", "beIN SPORTS 3", "2027-01-08T22:00:00Z", "Euroligue / Zalgiris Kaunas / Paris Basketball. 21e journée")])
        self.assertEqual(chaines(r[0])[0], ("beIN SPORTS (chaîne à confirmer)", "probable"))
        self.assertEqual(chaines(r[1]), [("EuroLeague TV", "probable")])

    def test_rediffusion_meme_heure_autre_journee(self):
        r, _ = publier([m("euroleague", "Paris Basketball", "Partizan", "2027-01-07T19:45:00Z")], [g("euroleague", "beIN SPORTS 1", "2027-01-07T19:45:00Z", "Euroligue / 20e journée : Paris Basketball / Partizan Belgrade")])
        self.assertNotIn("beIN SPORTS 1", [c for c, _ in chaines(r[0])])

    def test_petit_ecart_horaire(self):
        r, _ = publier([m("euroleague", "Crvena Zvezda", "LDLC ASVEL Villeurbanne", "2027-01-08T19:00:00Z")], [g("euroleague", "beIN SPORTS MAX 4", "2027-01-08T18:50:00Z", "Euroligue / Etoile Rouge Belgrade / ASVEL Lyon-Villeurbanne. 21e journée.")])
        self.assertEqual(chaines(r[0])[0], ("beIN SPORTS MAX 4", "confirmee"))

    def test_nba(self):
        r, _ = publier([m("nba", "Indiana Pacers", "Chicago Bulls", "2027-01-05T00:00:00Z"), m("nba", "Philadelphia 76ers", "Atlanta Hawks", "2027-01-05T00:00:00Z"),
                        m("nba", "Washington Wizards", "San Antonio Spurs", "2027-01-01T22:00:00Z")],
                       [g("nba", "beIN SPORTS 1", "2027-01-05T00:10:00Z", "Basket-ball : NBA - Indiana Pacers / Chicago Bulls"), g("nba", "beIN SPORTS 1", "2027-01-01T22:10:00Z", "Basket-ball : NBA", "Diffusion d'un match de NBA")])
        par = {x["domicile"]: chaines(x) for x in r}
        self.assertEqual(par["Indiana Pacers"], [("beIN SPORTS 1", "confirmee")])
        self.assertEqual(par["Philadelphia 76ers"], [("Diffusion à confirmer", "inconnue")])
        self.assertEqual(par["Washington Wizards"], [("beIN SPORTS 1", "probable")])

    def test_texte_passe_partout(self):
        # Cas réel du 1er janvier 2027 : le texte générique cite des équipes qui ne jouent pas.
        d = "Diffusion d'un match de NBA (National Basketball Association). Los Angeles Lakers, Chicago Bulls, Boston Celtics..."
        r, _ = publier([m("nba", "Washington Wizards", "San Antonio Spurs", "2027-01-01T22:00:00Z"), m("nba", "Denver Nuggets", "Detroit Pistons", "2027-01-03T22:00:00Z"), m("nba", "Milwaukee Bucks", "Charlotte Hornets", "2027-01-03T22:30:00Z")],
                       [g("nba", "beIN SPORTS 1", "2027-01-01T22:10:00Z", "Basket-ball : NBA", d), g("nba", "beIN SPORTS 3", "2027-01-03T22:10:00Z", "Basket-ball : NBA", d)])
        self.assertEqual([chaines(x)[0] for x in r], [("beIN SPORTS 1", "probable"), ("beIN SPORTS 3", "probable"), ("Diffusion à confirmer", "inconnue")])

    def test_autre_affiche_dans_le_titre(self):
        d = "Diffusion d'un match de NBA"
        r, _ = publier([m("nba", "Utah Jazz", "Miami Heat", "2027-01-06T23:00:00Z")], [g("nba", "beIN SPORTS 1", "2027-01-06T23:00:00Z", "NBA / Los Angeles Lakers / Houston Rockets", d)])
        self.assertEqual(chaines(r[0]), [("Diffusion à confirmer", "inconnue")])

    def test_ncaa_exclue(self):
        x = '<tv><programme start="20270106204500 +0100" stop="20270106223000 +0100" channel="beINSPORTS3.fr"><title>Basket-ball : NCAA</title><desc>Antichambre de la NBA</desc></programme></tv>'
        self.assertEqual(sources.lire_guide(io.BytesIO(x.encode()), REGLES["chaines_guide"]), [])

    def test_programme_non_nomme_ambigu(self):
        r, _ = publier([m("nba", "Houston Rockets", "Dallas Mavericks", "2027-01-02T01:30:00Z"), m("nba", "Utah Jazz", "Boston Celtics", "2027-01-02T01:30:00Z")], [g("nba", "beIN SPORTS 1", "2027-01-02T01:40:00Z", "Basket-ball : NBA")])
        self.assertTrue(all(chaines(x) == [("Diffusion à confirmer", "inconnue")] for x in r))

    def test_prime_video(self):
        r, _ = publier([m("nba", "San Antonio Spurs", "New Orleans Pelicans", "2027-01-14T19:00:00Z")], [g("nba", "beIN SPORTS 1", "2027-01-14T19:00:00Z", "NBA")], prime=PRIME)
        self.assertEqual(chaines(r[0]), [("Prime Video", "probable")])

    def test_multiplex(self):
        b = [("Union Bordeaux-Bègles", "USA Perpignan", ["Canal +", "Canal + Live"]), ("ASM Clermont", "RC Vannes", ["Canal +", "Canal + Live"]), ("LOU Rugby", "Racing 92", ["Canal +", "Canal + Sport"])]
        r, _ = publier([m("top14", d, e, "2027-01-02T15:35:00Z", annonces=a) for d, e, a in b],
                       [g("top14", "Canal+ Live 4", "2027-01-02T15:30:00Z", "Bordeaux-Bègles / Perpignan / Top 14"), g("top14", "Canal+", "2027-01-02T15:27:00Z", "Rugby : Top 14", "multiplex : Bordeaux-Bègles / Perpignan, Clermont / Vannes")])
        par = {x["domicile"]: [c for c, _ in chaines(x)] for x in r}
        self.assertEqual(par, {"Union Bordeaux-Bègles": ["Canal+ Live 4", "Canal+ (multiplex)"], "ASM Clermont": ["Canal+ Live", "Canal+ (multiplex)"], "LOU Rugby": ["Canal+ Sport", "Canal+ (multiplex)"]})

    def test_top14_sans_annonce_et_finale(self):
        r, _ = publier([m("top14", "Pau", "Lyon", "2027-01-30T20:00:00Z"), m("top14", "Toulouse", "Toulon", "2027-01-20T19:00:00Z", "Finale")])
        self.assertEqual(chaines(r[1]), [("Canal+ (chaîne à confirmer)", "probable")])
        self.assertIn(("France 2", "probable"), chaines(r[0]))

    def test_volley(self):
        t = "<p>J14 : Sète - Cannes : jeudi 07 janvier (20h)</p><p>J15 : Spacer's Toulouse - Chaumont : mardi 12 janvier (20h30)</p>"
        a = sources.lire_affiches(t, "volley_m", 2026, "lnv")
        self.assertEqual([x["debut_utc"] for x in a], ["2027-01-07T19:00:00Z", "2027-01-12T19:30:00Z"])
        r, al = publier([m("volley_m", "Sète", "AS Cannes", "2027-01-07T19:00:00Z", "Journée 14"), m("volley_m", "Nice", "T.V.B.", "2027-01-08T18:30:00Z", "Journée 14"),
                         m("volley_m", "Toulouse", "CVB 52", "2027-01-12T19:00:00Z", "Journée 15"), m("volley_m", "Nice", "TLM", "2027-01-20T19:00:00Z", "Journée 99")],
                        [g("volley_m", "beIN SPORTS 3", "2027-01-07T19:00:00Z", "Volley-ball : Alterna VOLSTAR")], a)
        self.assertEqual([chaines(x)[0] for x in r], [("beIN SPORTS 3", "confirmee"), ("LNV TV", "probable"), ("beIN SPORTS (chaîne à confirmer)", "probable"), ("LNV TV (à confirmer)", "probable")])
        self.assertTrue(any("horaire différent" in x for x in al))


class Statuts(unittest.TestCase):
    def test_reporte(self):
        j = {"id": 1, "date": "2027-01-05", "datetime": "2027-01-06T00:00:00.000Z", "status": "x", "postponed": True, "home_team": {"full_name": "Utah Jazz"}, "visitor_team": {"full_name": "Miami Heat"}}
        self.assertEqual(sources.lire_nba([j])[0]["statut"], "reporte")
        e = {"identifier": "E1", "round": 1, "phaseType": {"code": "RS"}, "local": {"club": {"name": "Real Madrid"}}, "road": {"club": {"name": "Dubai"}}, "utcDate": "2027-01-05T19:00:00Z",
             "played": False, "confirmedDate": False, "confirmedHour": False, "gameStatus": "Postponed"}
        x = sources.lire_euroleague({"data": [e]})[0]
        self.assertEqual((x["statut"], x["heure_confirmee"]), ("reporte", False))
        self.assertEqual(publier([x], t=datetime(2027, 1, 6, 12, tzinfo=UTC))[0][0]["statut"], "reporte")

    def test_termine_apres_trois_heures(self):
        self.assertEqual(publier([m("top14", "Pau", "Lyon", "2027-01-01T08:00:00Z")])[0][0]["statut"], "termine")


class Widget(unittest.TestCase):
    def test_script_a_jour(self):
        sys.path.insert(0, str(R / "widget"))
        import fabriquer
        self.assertEqual((R / "docs/widget.js").read_text("utf-8"), fabriquer.fabriquer(), "lancer : python widget/fabriquer.py")


class Pannes(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        shutil.copytree(R / "config", self.d / "config")
        self.addCleanup(shutil.rmtree, self.d)

    def lancer(self, t, **remplace):
        ok = {n: (lambda c: []) for n in sources.COLLECTEURS}
        ok["top14"] = lambda c: [m("top14", "Pau", "Lyon", "2027-01-05T20:00:00Z", id="t14-1", annonces=["Canal +"])]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = collecte.principal(self.d, {**ok, **remplace}, t)
        return code, json.loads((self.d / "docs/matches.json").read_text("utf-8"))

    def test_source_en_panne(self):
        def panne(c): raise OSError("site coupé")
        self.lancer(T0)
        code, j = self.lancer(T0 + timedelta(hours=6), top14=panne)
        self.assertEqual((code, j["sources"]["top14"]["etat"], j["sources"]["top14"]["donnees_du"]), (0, "panne", iso(T0)))
        self.assertEqual([(x["id"], x["maj_utc"]) for x in j["matchs"]], [("t14-1", iso(T0))])

    def test_reponse_vide_ne_remplace_pas(self):
        self.lancer(T0)
        self.assertEqual(len(self.lancer(T0, top14=lambda c: [])[1]["matchs"]), 1)

    def test_rappel_calendrier(self):
        x = self.lancer(T0)[1]["matchs"][0]
        f = self.d / "docs" / x["rappel"]
        t = f.read_bytes().decode()
        for l in ("DTSTART:20270105T200000Z", "TRIGGER:-PT30M", "LOCATION:Canal+", "SUMMARY:Section Paloise - LOU Rugby"):
            self.assertIn(l, t)
        self.assertTrue(all(len(l.encode()) <= 75 for l in t.split("\r\n")))
        self.lancer(T0 + timedelta(days=5))
        self.assertFalse(f.exists())

    def test_champs(self):
        x = self.lancer(T0)[1]["matchs"][0]
        self.assertEqual(self.lancer(T0)[1]["noms_courts"]["top14"]["Stade Toulousain"], "Toulouse")
        for k in ("id", "competition", "journee", "domicile", "exterieur", "debut_utc", "statut", "diffusions", "maj_utc"):
            self.assertIn(k, x)
        self.assertEqual(set(x["diffusions"][0]), {"chaine", "service", "statut", "acces", "source"})


if __name__ == "__main__":
    unittest.main()
