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
