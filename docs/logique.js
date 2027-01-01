// Règles d'affichage, sans accès à la page : testées par tests/web.html.
const PARIS = "Europe/Paris", H = 3600e3, J = 24 * H;
export const DUREE = 2.5 * H;

const fmtJour = new Intl.DateTimeFormat("en-CA", { timeZone: PARIS, year: "numeric", month: "2-digit", day: "2-digit" });
const fmtHeure = new Intl.DateTimeFormat("fr-FR", { timeZone: PARIS, hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
export const heure = (d) => fmtHeure.format(new Date(d));
export const jourParis = (d) => fmtJour.format(new Date(d));
export const plusJours = (jour, n) => new Date(Date.parse(jour + "T12:00:00Z") + n * J).toISOString().slice(0, 10);
const nom = (jour, o) => new Intl.DateTimeFormat("fr-FR", { timeZone: "UTC", ...o }).format(new Date(jour + "T12:00:00Z"));

/** Avant 6 h du matin, on est encore dans la soirée de la veille. */
export function soiree(maintenant) {
  const j = jourParis(maintenant);
  return parseInt(heure(maintenant), 10) < 6 ? plusJours(j, -1) : j;
}

export const DEFAUT = {
  competitions: ["top14", "euroleague", "nba", "volley_m"],
  abonnements: ["canal", "prime"],
  favoris: ["nba|San Antonio Spurs", "top14|Stade Toulousain", "volley_m|Toulouse"],
  rappels: true,
  filtre: null,
  mesAbonnements: false,
};

export function lireReglages(texte) {
  let r = {};
  try { r = JSON.parse(texte) || {}; } catch { /* réglages illisibles : valeurs par défaut */ }
  const s = { ...DEFAUT };
  for (const k of Object.keys(DEFAUT)) if (k in r && (DEFAUT[k] === null || typeof r[k] === typeof DEFAUT[k] && Array.isArray(r[k]) === Array.isArray(DEFAUT[k]))) s[k] = r[k];
  return s;
}

export function etat(m, maintenant) {
  if (m.statut === "reporte") return "reporte";
  if (!m.heure_confirmee) return m.statut === "termine" || m.jour < soiree(maintenant) ? "termine" : "prevu";
  const d = Date.parse(m.debut_utc);
  if (m.statut === "termine" || maintenant >= d + DUREE) return "termine";
  return maintenant >= d ? "en_cours" : "prevu";
}

export const regardable = (d, r) => d.acces === "gratuit" || r.abonnements.includes(d.service);
export const favori = (m, r) => [m.domicile, m.exterieur].some((e) => r.favoris.includes(`${m.competition}|${e}`));
export const sansChaine = (m) => m.diffusions.every((d) => d.statut === "inconnue");

/** Chaîne mise en avant : une chaîne que l'on reçoit d'abord, puis l'ordre du fichier. */
export function diffusionsTriees(m, r) {
  return [...m.diffusions].sort((a, b) => regardable(b, r) - regardable(a, r));
}

/** « beIN SPORTS (chaîne à confirmer) » -> nom court et précision. */
export function decouper(d) {
  const p = /^(.*?)\s*\((.*)\)$/.exec(d.chaine);
  const precision = p ? p[2] : "";
  return { chaine: p ? p[1] : d.chaine, note: precision || (d.statut === "probable" ? "probable" : "") };
}

export function texteHeure(m) {
  if (!m.heure_confirmee) return { heure: "—", note: "heure à confirmer" };
  if (!m.nuit) return { heure: heure(m.debut_utc), note: "" };
  const c = (j) => nom(j, { weekday: "short" });
  return { heure: heure(m.debut_utc), note: `nuit de ${c(m.jour)} à ${c(plusJours(m.jour, 1))}` };
}

export function titreJour(jour, aujourdhui) {
  const date = nom(jour, { weekday: "long", day: "numeric", month: "long" });
  if (jour === aujourdhui) return ["Aujourd’hui", date];
  if (jour === plusJours(aujourdhui, 1)) return ["Demain", date];
  return [date.charAt(0).toUpperCase() + date.slice(1), ""];
}

export function retenir(m, r) {
  return r.competitions.includes(m.competition) && (!r.filtre || m.competition === r.filtre)
    && (!r.mesAbonnements || m.diffusions.some((d) => d.statut !== "inconnue" && regardable(d, r)));
}

/** Aujourd'hui, demain, puis les 7 jours suivants ; et le prochain match au-delà. */
export function programme(matchs, r, maintenant) {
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

export function fraicheur(donnees, maintenant) {
  const age = maintenant - Date.parse(donnees.genere_utc);
  const pannes = Object.entries(donnees.sources).filter(([, s]) => s.etat !== "ok" || maintenant - Date.parse(s.donnees_du) > J);
  return { ancien: age > J, pannes: pannes.map(([n, s]) => ({ nom: n, du: s.donnees_du })) };
}

export function quand(d, maintenant) {
  const j = jourParis(d);
  return (j === jourParis(maintenant) ? "aujourd’hui" : nom(j, { weekday: "short", day: "numeric", month: "short" })) + " à " + heure(d);
}

/** Lignes du widget. Comme dans l'application, un match sans chaîne connue n'apparaît que s'il est favori. */
export function planWidget(donnees, r, maintenant, format) {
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
