// Compose le point du matin sur le Pi, sans appeler Claude : date, météo, rappels, serveurs.
const fs = require("fs");
const os = require("os");
const path = require("path");
const { liste, raison } = require("./veille");

const CIEL = {
  0: "ciel dégagé", 1: "ciel plutôt dégagé", 2: "quelques nuages", 3: "ciel couvert", 45: "brouillard", 48: "brouillard givrant",
  51: "bruine légère", 53: "bruine", 55: "bruine dense", 56: "bruine verglaçante", 57: "bruine verglaçante", 61: "pluie faible", 63: "pluie",
  65: "forte pluie", 66: "pluie verglaçante", 67: "pluie verglaçante", 71: "neige faible", 73: "neige", 75: "forte neige", 77: "neige en grains",
  80: "averses faibles", 81: "averses", 82: "violentes averses", 85: "averses de neige", 86: "fortes averses de neige", 95: "orage", 96: "orage avec grêle", 97: "fort orage", 99: "fort orage avec grêle",
};
const TOUT_VA_BIEN = [
  "Côté serveurs, tout répond. C'en est presque suspect.",
  "Tes serveurs répondent tous. Profites-en, ça ne prévient jamais.",
  "Côté serveurs, rien à signaler. Je vérifie quand même, on se connaît.",
  "Tous tes serveurs sont debout, et avant toi pour certains.",
  "Tes serveurs vont bien. Aucun ne s'est plaint, en tout cas.",
];

const heureDite = (d) => `${d.getHours()} h${d.getMinutes() ? ` ${String(d.getMinutes()).padStart(2, "0")}` : ""}`;
const nombre = (n) => `${Math.round(n) < 0 ? "moins " : ""}${Math.abs(Math.round(n))}`;
const degres = (n) => `${nombre(n)} degré${Math.abs(Math.round(n)) > 1 ? "s" : ""}`;

function lieu(fichier = path.join(__dirname, "..", "infos-direct", ".env")) {
  try {
    const env = Object.fromEntries([...fs.readFileSync(fichier, "utf8").matchAll(/^(\w+)="?(.*?)"?$/gm)].map(([, k, v]) => [k, v]));
    if (env.INFOS_LATITUDE && env.INFOS_LONGITUDE) return { nom: env.INFOS_VILLE, latitude: env.INFOS_LATITUDE, longitude: env.INFOS_LONGITUDE };
  } catch { /* infos-direct n'est pas installé */ }
  return { nom: "Paris", latitude: "48.85341", longitude: "2.3488" };
}

async function chercherMeteo(ou) {
  const u = new URL("https://api.open-meteo.com/v1/forecast");
  u.search = new URLSearchParams({
    latitude: ou.latitude, longitude: ou.longitude, timezone: "auto", timeformat: "unixtime", forecast_days: "1",
    current: "temperature_2m,weather_code",
    hourly: "precipitation_probability,precipitation",
    daily: "weather_code,temperature_2m_min,temperature_2m_max,wind_gusts_10m_max",
  });
  for (let essai = 0; ; essai++) {
    try {
      const r = await fetch(u, { signal: AbortSignal.timeout(8000) });
      if (!r.ok) throw new Error(`Open-Meteo a répondu ${r.status}`);
      return await r.json();
    } catch (e) {
      if (essai === 1) throw e;
      await new Promise((f) => setTimeout(f, 3000));
    }
  }
}

function direMeteo({ current: c, hourly: h, daily: d }, ou, maintenant) {
  const phrases = [`${ou.nom ? `À ${ou.nom}, il` : "Il"} fait ${degres(c.temperature_2m)}, ${CIEL[c.weather_code] || "temps incertain"}.`];
  const [min, max] = [d.temperature_2m_min[0], d.temperature_2m_max[0]];
  phrases.push(Math.round(min) === Math.round(max) ? "Ça ne bougera pas de la journée." : `Aujourd'hui, entre ${nombre(min)} et ${degres(max)}.`);
  const code = d.weather_code[0];
  const gros = [48, 56, 57, 66, 67, 71, 73, 75, 77, 85, 86, 95, 96, 97, 99].includes(code) && code !== c.weather_code;
  if (gros) phrases.push(`Attention, ${CIEL[code]} dans la journée.`);
  // Les heures restantes de la journée, celle en cours comprise. Une averse peu probable compte aussi.
  const heures = h.time.map((x, i) => ({ debut: x * 1000, mm: h.precipitation[i] || 0, risque: h.precipitation_probability[i] || 0 }))
    .filter((x) => x.debut + 3600000 > maintenant);
  const mouille = (x) => x.mm >= 0.1 || x.risque >= 50;
  if (c.weather_code >= 51) { // il tombe déjà quelque chose, le ciel vient de le dire
    const sec = heures.findIndex((x, i) => x.debut > maintenant && heures.slice(i, i + 2).every((y) => !mouille(y)));
    const suite = sec < 0 ? null : heures.slice(sec).find(mouille);
    if (sec < 0) phrases.push("Prends de quoi te couvrir, ça peut durer le reste de la journée.");
    else phrases.push(`Ça devrait se calmer ${heures[sec].debut - maintenant < 1800000 ? "bientôt" : `vers ${heureDite(new Date(heures[sec].debut))}`}${suite ? `, avant un retour possible vers ${heureDite(new Date(suite.debut))}` : ""}.`);
  } else {
    const sure = heures.find((x) => x.mm >= 0.1 && x.risque >= 50);
    const peutEtre = heures.find(mouille);
    const x = sure || peutEtre;
    if (x) phrases.push(x.debut <= maintenant ? "Des gouttes sont possibles d'un moment à l'autre." : `Pluie ${sure ? "probable" : "possible"} vers ${heureDite(new Date(x.debut))}.`);
    else if (!gros) phrases.push("Pas de pluie en vue.");
  }
  if (d.wind_gusts_10m_max[0] >= 60) phrases.push(`Des rafales jusqu'à ${Math.round(d.wind_gusts_10m_max[0])} kilomètres-heure.`);
  return phrases.join(" ");
}

// Les rappels de 07-minuteurs.sh pour le reste de la journée.
function rappels(maintenant, fichier = path.join(os.homedir(), "friday-minuteurs", "minuteurs.json")) {
  let lus;
  try {
    lus = JSON.parse(fs.readFileSync(fichier, "utf8"));
  } catch {
    return null;
  }
  const soir = new Date(maintenant).setHours(24, 0, 0, 0);
  return lus.filter((e) => e.type === "rappel" && e.echeance > maintenant && e.echeance < soir).sort((a, b) => a.echeance - b.echeance);
}

function direRappels(l) {
  if (!l) return "";
  if (!l.length) return "Aucun rappel aujourd'hui.";
  const un = (e) => `à ${heureDite(new Date(e.echeance))}, ${e.texte.replace(/[.!?]*$/, "")}`;
  return `${l.length === 1 ? "Un rappel" : `${l.length} rappels`} aujourd'hui : ${l.slice(0, 6).map(un).join(" ; ")}${l.length > 6 ? " ; et d'autres plus tard" : ""}.`;
}

function direServeurs(r, maintenant) {
  if (!r) return "";
  const pannes = r.filter((s) => !s.ok && s.sur);
  const doute = r.filter((s) => !s.ok && !s.sur);
  const notes = r.filter((s) => s.ok && s.notes?.length).map((s) => `${s.nom}, ${s.notes.join(", ")}`);
  const p = [];
  if (pannes.length === 1) p.push(`Côté serveurs, ${pannes[0].nom} ne répond pas${raison(pannes[0].detail)}.`);
  else if (pannes.length && pannes.length === r.length) p.push(`Côté serveurs, aucun de tes ${r.length} services ne répond.`);
  else if (pannes.length) p.push(`Côté serveurs, ${pannes.length} services sur ${r.length} ne répondent pas : ${liste(pannes.map((s) => s.nom))}.`);
  if (doute.length) p.push(doute.length === r.length ? "Je n'arrive pas à joindre la maison d'ici, donc rien à dire sur tes serveurs." : `Je n'ai pas pu vérifier ${liste(doute.map((s) => s.nom))}, le réseau ne va pas jusque-là.`);
  if (!p.length) p.push(TOUT_VA_BIEN[Math.floor(maintenant / 86400000) % TOUT_VA_BIEN.length]);
  if (notes.length) p.push(`À noter : ${notes.join(" ; ")}.`);
  return p.join(" ");
}

// Rend le texte, et les résultats des serveurs pour que la veille les retienne.
async function composer(veille, { salut, pause, essais, fichierRappels } = {}) {
  const ou = lieu();
  const [meteo, serveurs] = await Promise.all([
    chercherMeteo(ou).then((m) => direMeteo(m, ou, Date.now())).catch((e) => { console.error(`[devants] météo : ${e.message}`); return "La météo ne répond pas pour l'instant."; }),
    veille.bilan(pause, essais).catch((e) => { console.error(`[devants] serveurs : ${e.message}`); return null; }),
  ]);
  const d = new Date();
  const date = d.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" });
  return {
    serveurs,
    texte: [salut, `Nous sommes ${date}, il est ${heureDite(d)}.`, meteo, direRappels(rappels(+d, fichierRappels)), direServeurs(serveurs, +d)].filter(Boolean).join(" "),
  };
}

module.exports = { composer, direMeteo, direRappels, direServeurs, rappels, lieu };
