// Variables used by Scriptable.
// These must be at the very top of the file. Do not edit.
// icon-color: green; icon-glyph: tv;
// Matchs télé. Fichier fabriqué par widget/fabriquer.py : ne pas le modifier ici.
const L = (() => {
// Règles d'affichage, sans accès à la page : testées par tests/web.html.
const PARIS = "Europe/Paris", H = 3600e3, J = 24 * H;
const DUREE = 2.5 * H;

const fmtJour = new Intl.DateTimeFormat("en-CA", { timeZone: PARIS, year: "numeric", month: "2-digit", day: "2-digit" });
const fmtHeure = new Intl.DateTimeFormat("fr-FR", { timeZone: PARIS, hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const heure = (d) => fmtHeure.format(new Date(d));
const jourParis = (d) => fmtJour.format(new Date(d));
const plusJours = (jour, n) => new Date(Date.parse(jour + "T12:00:00Z") + n * J).toISOString().slice(0, 10);
const nom = (jour, o) => new Intl.DateTimeFormat("fr-FR", { timeZone: "UTC", ...o }).format(new Date(jour + "T12:00:00Z"));

/** Avant 6 h du matin, on est encore dans la soirée de la veille. */
function soiree(maintenant) {
  const j = jourParis(maintenant);
  return parseInt(heure(maintenant), 10) < 6 ? plusJours(j, -1) : j;
}

const DEFAUT = {
  competitions: ["top14", "euroleague", "nba", "volley_m"],
  abonnements: ["canal", "prime"],
  favoris: ["nba|San Antonio Spurs", "top14|Stade Toulousain", "volley_m|Toulouse"],
  rappels: true,
  filtre: null,
  mesAbonnements: false,
};

function lireReglages(texte) {
  let r = {};
  try { r = JSON.parse(texte) || {}; } catch { /* réglages illisibles : valeurs par défaut */ }
  const s = { ...DEFAUT };
  for (const k of Object.keys(DEFAUT)) if (k in r && (DEFAUT[k] === null || typeof r[k] === typeof DEFAUT[k] && Array.isArray(r[k]) === Array.isArray(DEFAUT[k]))) s[k] = r[k];
  return s;
}

function etat(m, maintenant) {
  if (m.statut === "reporte") return "reporte";
  if (!m.heure_confirmee) return m.statut === "termine" || m.jour < soiree(maintenant) ? "termine" : "prevu";
  const d = Date.parse(m.debut_utc);
  if (m.statut === "termine" || maintenant >= d + DUREE) return "termine";
  return maintenant >= d ? "en_cours" : "prevu";
}

const regardable = (d, r) => d.acces === "gratuit" || r.abonnements.includes(d.service);
const favori = (m, r) => [m.domicile, m.exterieur].some((e) => r.favoris.includes(`${m.competition}|${e}`));
const sansChaine = (m) => m.diffusions.every((d) => d.statut === "inconnue");

/** Chaîne mise en avant : une chaîne que l'on reçoit d'abord, puis l'ordre du fichier. */
function diffusionsTriees(m, r) {
  return [...m.diffusions].sort((a, b) => regardable(b, r) - regardable(a, r));
}

/** « beIN SPORTS (chaîne à confirmer) » -> nom court et précision. */
function decouper(d) {
  const p = /^(.*?)\s*\((.*)\)$/.exec(d.chaine);
  const precision = p ? p[2] : "";
  return { chaine: p ? p[1] : d.chaine, note: precision || (d.statut === "probable" ? "probable" : "") };
}

function texteHeure(m) {
  if (!m.heure_confirmee) return { heure: "—", note: "heure à confirmer" };
  if (!m.nuit) return { heure: heure(m.debut_utc), note: "" };
  const c = (j) => nom(j, { weekday: "short" });
  return { heure: heure(m.debut_utc), note: `nuit de ${c(m.jour)} à ${c(plusJours(m.jour, 1))}` };
}

function titreJour(jour, aujourdhui) {
  const date = nom(jour, { weekday: "long", day: "numeric", month: "long" });
  if (jour === aujourdhui) return ["Aujourd’hui", date];
  if (jour === plusJours(aujourdhui, 1)) return ["Demain", date];
  return [date.charAt(0).toUpperCase() + date.slice(1), ""];
}

function retenir(m, r) {
  return r.competitions.includes(m.competition) && (!r.filtre || m.competition === r.filtre)
    && (!r.mesAbonnements || m.diffusions.some((d) => d.statut !== "inconnue" && regardable(d, r)));
}

/** Aujourd'hui, demain, puis les 7 jours suivants ; et le prochain match au-delà. */
function programme(matchs, r, maintenant) {
  const auj = soiree(maintenant), fin = plusJours(auj, 8);
  const vus = matchs.filter((m) => retenir(m, r) && etat(m, maintenant) !== "termine" && m.jour >= auj);
  const jours = [];
  for (let j = auj; j <= fin; j = plusJours(j, 1)) {
    const du = vus.filter((m) => m.jour === j);
    if (!du.length && j > plusJours(auj, 1)) continue;
    const cache = (m) => sansChaine(m) && !favori(m, r);
    jours.push({ jour: j, matchs: du.filter((m) => !cache(m)), caches: du.filter(cache) });
  }
  return { aujourdhui: auj, jours, suivant: vus.find((m) => m.jour > fin && etat(m, maintenant) === "prevu") || null };
}

function fraicheur(donnees, maintenant) {
  const age = maintenant - Date.parse(donnees.genere_utc);
  const pannes = Object.entries(donnees.sources).filter(([, s]) => s.etat !== "ok" || maintenant - Date.parse(s.donnees_du) > J);
  return { ancien: age > J, pannes: pannes.map(([n, s]) => ({ nom: n, du: s.donnees_du })) };
}

function quand(d, maintenant) {
  const j = jourParis(d);
  return (j === jourParis(maintenant) ? "aujourd’hui" : nom(j, { weekday: "short", day: "numeric", month: "short" })) + " à " + heure(d);
}

/** Lignes du widget. Comme dans l'application, un match sans chaîne connue n'apparaît que s'il est favori. */
function planWidget(donnees, r, maintenant, format) {
  const auj = soiree(maintenant), demain = plusJours(auj, 1);
  const tous = donnees.matchs.filter((m) => retenir(m, r) && m.jour >= auj && ["prevu", "en_cours"].includes(etat(m, maintenant)));
  const connus = tous.filter((m) => !sansChaine(m) || favori(m, r)), ms = connus.length ? connus : tous;
  const court = (m, e) => donnees.noms_courts?.[m.competition]?.[e] || e;
  const ligne = (m) => {
    const d = diffusionsTriees(m, r)[0], h = texteHeure(m), c = decouper(d), enCours = etat(m, maintenant) === "en_cours";
    const jour = m.jour === auj ? "" : m.jour === demain ? "demain" : nom(m.jour, { weekday: "short", day: "numeric" });
    return { competition: m.competition, nomCompetition: donnees.competitions[m.competition], domicile: court(m, m.domicile), exterieur: court(m, m.exterieur), heure: h.heure,
      note: enCours ? "en cours" : h.note || jour, chaine: c.chaine, statut: d.statut, favori: favori(m, r) };
  };
  const f = fraicheur(donnees, maintenant);
  const vieux = f.ancien ? donnees.genere_utc : f.pannes.filter((p) => r.competitions.includes(p.nom) && p.du && maintenant - Date.parse(p.du) > J).map((p) => p.du).sort()[0];
  const plan = { alerte: vieux ? `Données du ${nom(jourParis(vieux), { day: "numeric", month: "short" })}` : "", sections: [] };
  const soir = ms.filter((m) => m.jour === auj), apres = ms.filter((m) => m.jour > auj);
  const section = (titre, liste, max, vide) => plan.sections.push({ titre, vide: liste.length ? "" : vide, lignes: liste.slice(0, max).map(ligne), reste: Math.max(0, liste.length - max) });
  if (format !== "grand") {
    const max = format === "petit" ? 1 : 4 - (!soir.length || plan.alerte ? 1 : 0);
    if (soir.length) section("", ms, max, "");
    else plan.sections.push({ titre: "", vide: "Aucun match ce soir", lignes: apres.slice(0, max).map(ligne), reste: 0 });
    plan.sections[0].reste = 0;
    return plan;
  }
  const dem = ms.filter((m) => m.jour === demain), place = 8;
  const pourSoir = Math.min(soir.length, Math.max(place - dem.length, 4));
  section("Ce soir", soir, pourSoir, "Aucun match ce soir");
  section("Demain", dem, place - Math.max(pourSoir, 1), "Aucun match demain");
  if (!soir.length && !dem.length) section("Prochain match", apres, 3, "Aucun match dans les 30 prochains jours");
  for (const s of plan.sections) for (const l of s.lignes) if (l.note === "demain") l.note = "";
  return plan;
}

return { DUREE, heure, jourParis, plusJours, soiree, DEFAUT, lireReglages, etat, regardable, favori, sansChaine, diffusionsTriees, decouper, texteHeure, titreJour, retenir, programme, fraicheur, quand, planWidget };
})();

// ---------- Affichage Scriptable ----------
const ADRESSE = "https://leolidasdu83.github.io/matchs-tv/";
const fichiers = FileManager.local();
const chemin = (n) => fichiers.joinPath(fichiers.documentsDirectory(), n);
const COPIE = chemin("matchs-tele-donnees.json"), REGLAGES = chemin("matchs-tele-reglages.json");
const lire = (c) => (fichiers.fileExists(c) ? fichiers.readString(c) : null);

const duo = (clair, sombre) => Color.dynamic(new Color(clair), new Color(sombre));
const FOND = duo("#ffffff", "#161b18"), ENCRE = duo("#141a17", "#eef2ef"), DOUX = duo("#5b655f", "#a0aba5"), ALERTE = duo("#a23b12", "#ff9d73");
const COULEURS = { top14: duo("#1d7a46", "#4fc283"), euroleague: duo("#c9540a", "#ff9145"), nba: duo("#2257c4", "#7da6ff"), volley_m: duo("#8a2fa8", "#d48bef"), volley_f: duo("#c02463", "#ff7fae") };

async function chargerDonnees() {
  try {
    const q = new Request(ADRESSE + "matches.json");
    q.timeoutInterval = 12;
    const t = await q.loadString(), d = JSON.parse(t);
    if (!Array.isArray(d.matchs)) throw new Error("format inattendu");
    fichiers.writeString(COPIE, t);
    return d;
  } catch (e) {
    const t = lire(COPIE);
    return t ? JSON.parse(t) : null;
  }
}

function ecrire(zone, texte, police, couleur, lignes = 1) {
  const t = zone.addText(texte);
  t.font = police; t.textColor = couleur; t.lineLimit = lignes; t.minimumScaleFactor = 0.7;
  return t;
}

function pastille(zone, l, taille) {
  const p = zone.addStack();
  p.cornerRadius = 6; p.setPadding(3, 6, 3, 6);
  if (l.statut === "inconnue") { ecrire(p, "À confirmer", Font.systemFont(taille - 1), DOUX); return; }
  if (l.statut === "confirmee") p.backgroundColor = ENCRE;
  else { p.borderWidth = 1; p.borderColor = DOUX; }
  ecrire(p, l.chaine, Font.boldSystemFont(taille), l.statut === "confirmee" ? FOND : ENCRE);
}
const precision = (l) => l.nomCompetition + (l.statut === "probable" ? " · probable" : "");

function ligneLarge(w, l) {
  const s = w.addStack();
  s.centerAlignContent(); s.spacing = 7;
  const barre = s.addStack();
  barre.size = new Size(3, 26); barre.cornerRadius = 1.5; barre.backgroundColor = COULEURS[l.competition] || DOUX;
  const g = s.addStack();
  g.layoutVertically(); g.size = new Size(62, 0);
  ecrire(g, l.heure, Font.boldSystemFont(14), ENCRE);
  if (l.note) ecrire(g, l.note.replace("nuit de ", "nuit ").replace(" à ", "-"), Font.systemFont(9), l.note === "en cours" ? ALERTE : DOUX);
  const c = s.addStack();
  c.layoutVertically();
  ecrire(c, `${l.domicile} – ${l.exterieur}`, l.favori ? Font.boldSystemFont(13) : Font.mediumSystemFont(13), ENCRE);
  ecrire(c, precision(l), Font.systemFont(9), COULEURS[l.competition] || DOUX);
  s.addSpacer();
  pastille(s, l, 11);
}

function petit(w, plan) {
  const s = plan.sections[0], l = s.lignes[0];
  if (s.vide) { ecrire(w, s.vide, Font.mediumSystemFont(11), DOUX); w.addSpacer(3); }
  if (!l) { ecrire(w, "Aucun match à venir avec tes filtres", Font.systemFont(13), ENCRE, 3); w.addSpacer(); return; }
  const h = w.addStack();
  h.centerAlignContent(); h.spacing = 6;
  ecrire(h, l.heure, Font.boldSystemFont(s.vide ? 22 : 26), ENCRE);
  if (l.note) ecrire(h, l.note, Font.mediumSystemFont(11), l.note === "en cours" ? ALERTE : DOUX, 2);
  w.addSpacer(3);
  for (const e of [l.domicile, l.exterieur]) ecrire(w, e, l.favori ? Font.boldSystemFont(15) : Font.semiboldSystemFont(15), ENCRE);
  ecrire(w, precision(l), Font.mediumSystemFont(10), COULEURS[l.competition] || DOUX);
  w.addSpacer();
  pastille(w, l, 13);
}

function construire(donnees, reglages, format, maintenant) {
  const w = new ListWidget();
  w.backgroundColor = FOND; w.setPadding(12, 13, 12, 13);
  w.url = ADRESSE + "#r=" + encodeURIComponent(JSON.stringify(reglages));
  w.refreshAfterDate = new Date(maintenant + 30 * 60e3);
  if (!donnees) { ecrire(w, "Pas encore de données. Vérifie ta connexion.", Font.systemFont(13), ENCRE, 4); return w; }
  const plan = L.planWidget(donnees, reglages, maintenant, format);
  if (plan.alerte) { ecrire(w, "⚠ " + plan.alerte, Font.mediumSystemFont(10), ALERTE); w.addSpacer(3); }
  if (format === "petit") { petit(w, plan); return w; }
  for (const s of plan.sections) {
    if (s.titre) {
      const t = w.addStack();
      t.bottomAlignContent(); t.spacing = 6;
      ecrire(t, s.titre, Font.boldSystemFont(14), ENCRE);
      if (s.reste) ecrire(t, `+ ${s.reste} autre${s.reste > 1 ? "s" : ""}`, Font.systemFont(10), DOUX);
      w.addSpacer(4);
    }
    if (s.vide) { ecrire(w, s.vide, Font.mediumSystemFont(12), DOUX); w.addSpacer(4); }
    for (const l of s.lignes) { ligneLarge(w, l); w.addSpacer(format === "grand" ? 5 : 4); }
    if (format === "grand") w.addSpacer(4);
  }
  w.addSpacer();
  return w;
}

async function message(titre, texte) {
  const a = new Alert();
  a.title = titre; a.message = texte; a.addAction("OK");
  await a.presentAlert();
}

async function menu() {
  const a = new Alert();
  a.title = "Matchs télé";
  a.message = "Dans l’application : Réglages, puis « Copier mes réglages ». Reviens ensuite ici.";
  for (const t of ["Coller mes réglages", "Aperçu petit", "Aperçu moyen", "Aperçu grand"]) a.addAction(t);
  a.addCancelAction("Fermer");
  const n = await a.presentSheet();
  if (n < 0) return;
  if (n === 0) {
    const t = Pasteboard.paste() || "";
    let bon = false;
    try { bon = Array.isArray(JSON.parse(t).competitions); } catch (e) { /* ce n'est pas un réglage */ }
    if (bon) fichiers.writeString(REGLAGES, t);
    await message(bon ? "Réglages enregistrés" : "Réglages introuvables", bon ? "Le widget les utilisera à sa prochaine mise à jour." : "Touche d’abord « Copier mes réglages » dans l’application.");
    return;
  }
  const format = ["petit", "moyen", "grand"][n - 1];
  const w = construire(await chargerDonnees(), L.lireReglages(lire(REGLAGES)), format, Date.now());
  await { petit: () => w.presentSmall(), moyen: () => w.presentMedium(), grand: () => w.presentLarge() }[format]();
}

if (config.runsInWidget) {
  const format = { small: "petit", medium: "moyen" }[config.widgetFamily] || "grand";
  Script.setWidget(construire(await chargerDonnees(), L.lireReglages(lire(REGLAGES)), format, Date.now()));
} else {
  await menu();
}
Script.complete();
