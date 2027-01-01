import * as L from "./logique.js";

const $ = (id) => document.getElementById(id);
const CLE = "matchs-tele-reglages";
const SOURCES = { guide_tv: "guide TV", affiches_lnv: "annonces TV du volley" };
let donnees = null, horsLigne = false, r = L.lireReglages(localStorage.getItem(CLE));
const ouverts = new Set();
let scriptWidget = "";
if (location.hash.startsWith("#r=")) { // ouverture depuis le widget : mêmes filtres que lui
  try { r = L.lireReglages(decodeURIComponent(location.hash.slice(3))); localStorage.setItem(CLE, JSON.stringify(r)); } catch { /* lien abîmé */ }
  history.replaceState(null, "", location.pathname);
}

function el(balise, attributs = {}, ...enfants) {
  const e = document.createElement(balise);
  for (const [k, v] of Object.entries(attributs)) {
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v === true) e.setAttribute(k, "");
    else if (v !== false && v != null) e.setAttribute(k, v);
  }
  e.append(...enfants.filter((x) => x != null && x !== "" && x !== false));
  return e;
}
const nomComp = (c) => donnees.competitions[c] || c;
const enregistrer = () => { try { localStorage.setItem(CLE, JSON.stringify(r)); } catch { /* stockage plein ou bloqué */ } afficher(); };

function chaine(d, principale) {
  const { chaine, note } = L.decouper(d);
  return el("span", { class: `chaine ${d.statut}${principale ? " principale" : ""}` }, el("b", {}, chaine.replace(/ (MAX \d+|Live \d+|\d+)$/, (s) => "\u00a0" + s.trim().replace(" ", "\u00a0")).replace("SPORTS\u00a0MAX", "SPORTS MAX")), note && (principale || note !== "probable") && el("small", {}, note));
}

function ligne(m, maintenant) {
  const etat = L.etat(m, maintenant), h = L.texteHeure(m), ds = L.diffusionsTriees(m, r), fav = L.favori(m, r);
  const equipe = (e) => el("span", { class: r.favoris.includes(`${m.competition}|${e}`) ? "equipe fav" : "equipe" }, e);
  const detail = el("div", { class: "detail" },
    el("p", {}, [m.journee, m.nuit || !m.heure_confirmee ? h.note + (m.nuit ? `, ${h.heure}` : "") : ""].filter(Boolean).join(" · ")),
    el("ul", {}, ...ds.map((d) => el("li", {}, chaine(d), el("span", { class: "origine" },
      [{ confirmee: "confirmée", probable: "probable", inconnue: "" }[d.statut], d.acces, source(d.source)].filter(Boolean).join(" · "))))),
    el("p", { class: "origine" }, `Vérifié ${L.quand(m.maj_utc, maintenant)}`),
    r.rappels && etat === "prevu" && m.rappel && el("a", { class: "bouton", href: m.rappel, target: "_blank", rel: "noopener" }, "Me le rappeler 30 min avant"));
  return el("details", { class: `match ${etat}${fav ? " favori" : ""}`, "data-c": m.competition, open: ouverts.has(m.id),
    ontoggle: (e) => e.currentTarget.open ? ouverts.add(m.id) : ouverts.delete(m.id) },
    el("summary", {},
      el("span", { class: "heure" }, el("time", { datetime: m.debut_utc }, h.heure), h.note && el("small", {}, h.note)),
      el("span", { class: "affiche" }, equipe(m.domicile), equipe(m.exterieur),
        el("small", { class: "comp" }, nomComp(m.competition), { en_cours: el("em", {}, "En cours"), reporte: el("em", {}, "Reporté") }[etat])),
      el("span", { class: "droite" }, chaine(ds[0], true), ds.length > 1 && el("small", { class: "plus" }, `+ ${ds.length - 1} autre${ds.length > 2 ? "s" : ""}`))),
    detail);
}

function source(s) {
  if (!s) return "";
  return /^https?:/.test(s) ? "source : " + new URL(s).hostname.replace("www.", "") : s === "règle" ? "d’après les droits TV" : "source : " + s;
}

function filtres() {
  const puce = (texte, actif, action, c) => el("button", { type: "button", "aria-pressed": String(!!actif), "data-c": c, onclick: action }, texte);
  $("filtres").replaceChildren(
    puce("Mes abonnements", r.mesAbonnements, () => { r.mesAbonnements = !r.mesAbonnements; enregistrer(); }),
    ...(r.competitions.length > 1 ? Object.keys(donnees.competitions).filter((c) => r.competitions.includes(c)).map((c) =>
      puce(nomComp(c), r.filtre === c, () => { r.filtre = r.filtre === c ? null : c; enregistrer(); }, c)) : []));
}

function afficher() {
  const t = Date.now();
  if (!donnees) {
    $("liste").replaceChildren(el("p", { class: "vide" }, "Impossible de charger les matchs. Vérifie ta connexion, puis rouvre l’application."));
    return;
  }
  if (r.filtre && !r.competitions.includes(r.filtre)) r.filtre = null;
  const f = L.fraicheur(donnees, t), maj = $("maj");
  maj.className = f.ancien || horsLigne ? "alerte" : "";
  maj.replaceChildren(`${horsLigne ? "Hors ligne. " : ""}${f.ancien ? "Données de plus de 24 h : " : "Mis à jour "}${L.quand(donnees.genere_utc, t)}`,
    ...f.pannes.map((p) => el("span", { class: "panne" }, `${donnees.competitions[p.nom] || SOURCES[p.nom] || p.nom} : ${p.du ? "pas de nouvelles données depuis " + L.quand(p.du, t) : "indisponible"}`)));
  filtres();
  const p = L.programme(donnees.matchs, r, t);
  const bloc = (j) => {
    const [titre, date] = L.titreJour(j.jour, p.aujourdhui), cle = "caches-" + j.jour, n = j.caches.length;
    return el("section", {}, el("h2", {}, titre, date && el("small", {}, date)),
      ...j.matchs.map((m) => ligne(m, t)),
      n > 0 && el("details", { class: "caches", open: ouverts.has(cle), ontoggle: (e) => { if (e.target === e.currentTarget) e.currentTarget.open ? ouverts.add(cle) : ouverts.delete(cle); } },
        el("summary", {}, `${n} ${j.matchs.length ? "autre" + (n > 1 ? "s" : "") + " " : ""}match${n > 1 ? "s" : ""} sans chaîne connue`), ...j.caches.map((m) => ligne(m, t))),
      !j.matchs.length && !n && el("p", { class: "vide" }, j.jour === p.aujourdhui ? "Aucun match ce soir" : "Aucun match"));
  };
  const rien = p.jours.every((j) => !j.matchs.length && !j.caches.length);
  $("liste").replaceChildren(...p.jours.map(bloc),
    ...(rien && p.suivant ? [el("section", {}, el("h2", {}, "Prochain match", el("small", {}, L.titreJour(p.suivant.jour, p.aujourdhui)[0])), ligne(p.suivant, t))] : []),
    ...(rien && !p.suivant ? [el("p", { class: "vide" }, "Aucun match dans les 30 prochains jours avec ces filtres.")] : []));
}

async function copier(bouton, texte) {
  const avant = bouton.textContent;
  try { await navigator.clipboard.writeText(texte); bouton.textContent = "Copié ✓"; } catch { bouton.textContent = "Copie impossible"; }
  setTimeout(() => { bouton.textContent = avant; }, 2000);
}

function reglages() {
  const btnScript = el("button", { type: "button", disabled: !scriptWidget, onclick: (e) => copier(e.currentTarget, scriptWidget) }, "1. Copier le script");
  if (!scriptWidget) fetch("widget.js").then((x) => (x.ok ? x.text() : "")).then((t) => { scriptWidget = t; btnScript.disabled = !t; }).catch(() => {});
  const bascule = (liste, v) => { r[liste] = r[liste].includes(v) ? r[liste].filter((x) => x !== v) : [...r[liste], v]; enregistrer(); };
  const caseACocher = (texte, coche, action, c) => el("label", { "data-c": c }, el("span", {}, texte), el("input", { type: "checkbox", checked: coche, onchange: action }));
  const equipes = {};
  for (const m of donnees.matchs) for (const e of [m.domicile, m.exterieur]) (equipes[m.competition] ||= new Set()).add(e);
  $("contenu-reglages").replaceChildren(
    el("fieldset", {}, el("legend", {}, "Compétitions"), ...Object.keys(donnees.competitions).map((c) => caseACocher(nomComp(c), r.competitions.includes(c), () => bascule("competitions", c), c))),
    el("fieldset", {}, el("legend", {}, "Mes abonnements"), ...Object.entries(donnees.services).filter(([s]) => s !== "gratuit").map(([s, v]) => caseACocher(v.nom, r.abonnements.includes(s), () => bascule("abonnements", s))),
      el("p", { class: "origine" }, "Les chaînes gratuites sont toujours incluses.")),
    el("fieldset", {}, el("legend", {}, "Rappels"), caseACocher("Proposer un rappel 30 min avant", r.rappels, () => { r.rappels = !r.rappels; enregistrer(); }),
      el("p", { class: "origine" }, "Touche un match, puis « Me le rappeler » : l’iPhone l’ajoute à ton calendrier avec une alerte.")),
    el("fieldset", {}, el("legend", {}, "Widget"), el("div", { class: "boutons" }, btnScript, el("button", { type: "button", onclick: (e) => copier(e.currentTarget, JSON.stringify(r)) }, "2. Copier mes réglages")),
      el("p", { class: "origine" }, "À coller dans l’application Scriptable. Recopie tes réglages après chaque changement.")),
    el("fieldset", {}, el("legend", {}, "Équipes favorites"), ...Object.keys(donnees.competitions).filter((c) => equipes[c]).map((c) => el("details", { class: "equipes" },
      el("summary", {}, nomComp(c)), ...[...equipes[c]].sort((a, b) => a.localeCompare(b, "fr")).map((e) => caseACocher(e, r.favoris.includes(`${c}|${e}`), () => bascule("favoris", `${c}|${e}`)))))));
  $("reglages").showModal();
}

async function charger() {
  try {
    const rep = await fetch("matches.json", { cache: "no-cache" });
    if (!rep.ok) throw new Error(rep.status);
    donnees = await rep.json();
    horsLigne = rep.headers.get("X-Hors-Ligne") === "1";
  } catch { horsLigne = true; }
  afficher();
}

$("ouvrir-reglages").addEventListener("click", () => donnees && reglages());
document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && charger());
addEventListener("online", charger);
setInterval(() => donnees && !$("reglages").open && afficher(), 60e3);
if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js");
charger();
