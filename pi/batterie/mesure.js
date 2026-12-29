// Relevé de la batterie, une ligne par minute dans ~/friday-batterie/mesures.csv, et son bilan.
const fs = require("fs");
const net = require("net");
const path = require("path");

const lire = (f) => { try { return fs.readFileSync(f, "utf8").trim(); } catch { return undefined; } };
const uptime = () => Number(lire("/proc/uptime")?.split(" ")[0]);

// Le pilote PiSugar du noyau. Gratuit à lire, et il donne aussi la tension.
function noyau(racine = "/sys/class/power_supply") {
  let noms = [];
  try { noms = fs.readdirSync(racine); } catch { return null; }
  const pile = noms.find((n) => /^PiSugar/i.test(lire(path.join(racine, n, "model_name")) || ""));
  const pct = Number(pile && lire(path.join(racine, pile, "capacity")));
  if (!pile || !Number.isFinite(pct)) return null;
  const secteur = noms.map((n) => lire(path.join(racine, n, "online"))).find((v) => v !== undefined);
  return {
    pct,
    mv: Math.round(Number(lire(path.join(racine, pile, "voltage_now")) || 0) / 1000),
    branche: secteur !== undefined ? secteur !== "0" : lire(path.join(racine, pile, "status")) !== "Discharging",
  };
}

// Le service PiSugar, sur le Pi lui-même.
function service(cles, port = 8423) {
  return new Promise((fin) => {
    const recu = {};
    let reste = "";
    const s = net.connect(port, "127.0.0.1", () => s.write(cles.map((c) => `get ${c}\n`).join("")));
    const finir = () => { s.destroy(); fin(recu); };
    s.setTimeout(3000, finir);
    s.on("error", finir).on("close", finir).setEncoding("utf8");
    s.on("data", (d) => {
      const lignes = (reste + d).split("\n");
      reste = lignes.pop();
      for (const l of lignes) {
        const m = l.match(/^(\w+): *(.*)$/);
        if (m && cles.includes(m[1])) recu[m[1]] = m[2].trim();
      }
      if (cles.every((c) => c in recu)) finir();
    });
  });
}

async function batterie(racine, port) {
  const n = noyau(racine);
  if (n) return n;
  const r = await service(["battery", "battery_v", "battery_power_plugged"], port);
  const pct = parseFloat(r.battery);
  if (!Number.isFinite(pct) || !["true", "false"].includes(r.battery_power_plugged)) return null;
  return { pct: Math.round(pct * 10) / 10, mv: Math.round(parseFloat(r.battery_v) * 1000) || 0, branche: r.battery_power_plugged === "true" };
}

const TROU = 180; // au-delà, le Pi était éteint ou bloqué : on ne compte pas
const REPOS = 600; // la jauge retombe vite juste après le débranchement

function bilan(texte) {
  const groupes = new Map();
  let avant = null, depuis = null, derniere = null;
  for (const ligne of texte.split("\n")) {
    const c = ligne.split(";");
    if (c.length !== 9) continue;
    const [quand, demarrage, up, pct, mv, branche, mode, reglages, actif] = c;
    const r = { quand: +quand, demarrage, up: +up, pct: +pct, mv: +mv, branche: branche === "1", mode, reglages, actif: +actif };
    if (![r.quand, r.up, r.pct].every(Number.isFinite)) continue;
    if (r.branche) { avant = null; depuis = null; derniere = derniere && { ...derniere, finie: true }; continue; }
    // Rechargée pendant qu'elle était éteinte : c'est une nouvelle décharge.
    if (avant && avant.demarrage !== r.demarrage && r.pct > avant.pct + 3) { avant = null; derniere.finie = true; }
    if (!derniere || derniere.finie) { derniere = { debut: r, secondes: 0, actif: 0 }; depuis = 0; }
    const s = avant && avant.demarrage === r.demarrage ? r.up - avant.up : 0;
    if (s > 0 && s <= TROU) {
      derniere.secondes += s;
      derniere.actif += r.actif;
      if (depuis >= REPOS) {
        const cle = `${r.mode};${r.reglages}`;
        const g = groupes.get(cle) || { mode: r.mode, reglages: r.reglages, secondes: 0, points: 0, actif: 0 };
        g.secondes += s; g.points += avant.pct - r.pct; g.actif += r.actif;
        groupes.set(cle, g);
      }
      depuis += s;
    }
    derniere.fin = r;
    avant = r;
  }
  return { derniere, groupes: [...groupes.values()] };
}

const temps = (s) => `${Math.floor(s / 3600)} h ${String(Math.floor((s % 3600) / 60)).padStart(2, "0")}`;

function decrire({ derniere, groupes }) {
  if (!derniere) return "Aucune mesure sur batterie pour l'instant. Débranche Friday et laisse-la vivre quelques heures.";
  const l = [`${derniere.finie ? "Dernière décharge" : "Décharge en cours"} : de ${derniere.debut.pct} % à ${derniere.fin.pct} % en ${temps(derniere.secondes)} d'allumage, dont ${temps(derniere.actif)} de discussion.`];
  if (groupes.length) l.push("", "Par réglage, depuis le début des mesures :");
  for (const g of groupes) {
    l.push(`  ${g.mode === "nuit" ? "Mode nuit" : "Jour     "} [${g.reglages}] : ${temps(g.secondes)}, ${Math.round(g.points * 10) / 10} points perdus`);
    if (g.secondes < 3600 || g.points < 5) { l.push("            trop court pour estimer (il faut 1 h et 5 points)"); continue; }
    const parHeure = g.points / (g.secondes / 3600);
    l.push(`            ${parHeure.toFixed(1)} points par heure, soit environ ${temps((100 / parHeure) * 3600)} pour une charge complète`);
  }
  l.push("", "La jauge n'est pas régulière : compare des décharges sur la même plage, par exemple de 90 à 30 %.");
  return l.join("\n");
}

// Ce qui est réglé en ce moment, pour comparer avant et après.
function reglages(chatbot, env = process.env) {
  let ecran = "?";
  try { ecran = JSON.parse(lire(path.join(chatbot, "python", "friday_ecran.json"))).eteindre_apres_s || "toujours"; } catch { /* écran d'origine */ }
  let hdmi = "non";
  try { if (fs.readdirSync("/sys/class/drm").some((n) => /HDMI/.test(n))) hdmi = "oui"; } catch { /* pas de HDMI */ }
  return `écran ${ecran === "toujours" || ecran === "?" ? "toujours allumé" : `éteint après ${ecran} s`}, HDMI ${hdmi}, mot d'éveil ${env.WAKE_WORD_ENABLED === "true" ? "oui" : "non"}`;
}

// Enregistre une ligne par période. mode() donne jour ou nuit, actif() les secondes de discussion.
function enregistrer(dossier, { mode, actif, texteReglages, periode = 60000, racine }) {
  const fichier = path.join(dossier, "mesures.csv");
  fs.mkdirSync(dossier, { recursive: true, mode: 0o700 });
  try { // garde environ un mois
    if (fs.statSync(fichier).size > 6e6) fs.writeFileSync(fichier, fs.readFileSync(fichier, "utf8").slice(-4e6).replace(/^[^\n]*\n/, ""));
  } catch { /* premier lancement */ }
  const demarrage = (lire("/proc/sys/kernel/random/boot_id") || "?").slice(0, 8);
  let signale = false;
  const relever = async () => {
    const b = await batterie(racine);
    const s = actif();
    if (!b) {
      if (!signale) console.error("[batterie] batterie illisible");
      signale = true;
      return;
    }
    signale = false;
    const ligne = [Math.round(Date.now() / 1000), demarrage, Math.round(uptime()), b.pct, b.mv, b.branche ? 1 : 0, mode(), texteReglages, Math.round(s)].join(";");
    fs.appendFile(fichier, `${ligne}\n`, (e) => { if (e) console.error(`[batterie] ${e.message}`); });
  };
  setInterval(() => relever().catch((e) => console.error(`[batterie] ${e.message}`)), periode);
}

module.exports = { batterie, service, bilan, decrire, reglages, enregistrer, temps };
