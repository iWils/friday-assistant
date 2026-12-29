// Quand le VPS ne répond pas : Kroko, un petit modèle, écoute sur le Pi. Il n'est chargé qu'à ce moment-là,
// et rend la mémoire dès que le VPS revient, ou après 10 minutes sans question.
const fs = require("fs");
const net = require("net");
const path = require("path");
const { spawn } = require("child_process");
const { appeler } = require("./transcrire");

const LIBRE_MIN = Number(process.env.ECOUTE_LIBRE_MIN) || 130; // Mo libres pour le charger
const PLANCHER = Number(process.env.ECOUTE_PLANCHER) || 35; // Mo : en dessous, on l'arrête avant que le Pi ne fige
const CHARGEMENT = 120000;
const REPONSE = 30000;
const REPOS = 600000;
const REVOIR_VPS = Number(process.env.ECOUTE_REVOIR) || 30000;

let pasAvant = 0; // après un arrêt faute de mémoire, on attend 10 minutes
let kroko; // { p, pret, charge, encours, demandes, dernier, minuteries }

const libre = () => {
  try { return Number(fs.readFileSync("/proc/meminfo", "utf8").match(/^MemAvailable:\s+(\d+)/m)[1]) / 1024; } catch { return 0; }
};

// Sans Internet, Claude ne répondrait pas non plus : inutile de charger Kroko.
function internet(adresse) {
  const { hostname, port } = new URL(adresse || "https://api.anthropic.com");
  return new Promise((ok) => {
    const s = net.connect({ host: hostname, port: Number(port) || 443 });
    const fin = (r) => { s.destroy(); ok(r); };
    s.setTimeout(4000, () => fin(false));
    s.once("connect", () => fin(true));
    s.once("error", () => fin(false));
  });
}

function arreter(raison) {
  if (!kroko) return;
  const k = kroko;
  kroko = undefined;
  k.minuteries.forEach(clearInterval);
  k.p.kill("SIGKILL");
  k.echec(new Error(raison));
  console.log(`[ecoute] kroko arrêté : ${raison}`);
}

function demarrer(lanceur) {
  const p = spawn(lanceur, [], { stdio: ["pipe", "pipe", "pipe"] });
  const debut = Date.now();
  const k = { p, demandes: [], encours: 0, dernier: Date.now() };
  k.pret = new Promise((ok, non) => { k.ouvert = ok; k.refus = non; });
  k.pret.catch(() => {});
  k.echec = (e) => { k.refus(e); for (const d of k.demandes.splice(0)) d.non(e); };
  let plainte = "";
  let tampon = "";
  p.stdin.on("error", () => {});
  p.stderr.on("data", (d) => { plainte = (plainte + d).slice(-300); });
  p.stdout.on("data", (d) => {
    const lignes = (tampon += d).split("\n");
    tampon = lignes.pop();
    for (const l of lignes) {
      if (l === "pret") {
        console.log(`[ecoute] kroko chargé en ${((Date.now() - debut) / 1000).toFixed(0)} s`);
        k.ouvert();
      } else k.demandes.shift()?.ok(JSON.parse(l));
    }
  });
  const perdu = (e) => {
    if (kroko === k) arreter(e);
  };
  p.once("error", (e) => perdu(e.message));
  p.once("close", () => perdu(plainte.trim().split("\n").pop() || "il s'est fermé"));
  const silence = Buffer.alloc(44 + 16000); // une demi-seconde
  silence.write("RIFF", 0); silence.writeUInt32LE(36 + 16000, 4); silence.write("WAVEfmt ", 8);
  silence.writeUInt32LE(16, 16); silence.writeUInt16LE(1, 20); silence.writeUInt16LE(1, 22);
  silence.writeUInt32LE(16000, 24); silence.writeUInt32LE(32000, 28); silence.writeUInt16LE(2, 32); silence.writeUInt16LE(16, 34);
  silence.write("data", 36); silence.writeUInt32LE(16000, 40);
  k.minuteries = [
    setInterval(() => {
      const m = libre();
      if (m < PLANCHER) {
        pasAvant = Date.now() + REPOS;
        perdu(`plus que ${m.toFixed(0)} Mo libres`);
      } else if (Date.now() - k.dernier > REPOS && !k.encours) perdu("plus de question");
    }, 1000),
    setInterval(() => {
      appeler(silence).then(() => { if (!k.encours) perdu("le VPS répond de nouveau"); }, () => {});
    }, REVOIR_VPS),
  ];
  k.minuteries.forEach((m) => m.unref());
  return k;
}

const auPlus = (promesse, delai, sens) => {
  let t;
  return Promise.race([promesse, new Promise((_, non) => { t = setTimeout(() => non(new Error(sens)), delai); })]).finally(() => clearTimeout(t));
};

const pret = () => Boolean(kroko?.charge);

// Rend le texte. prevenir() est appelé s'il faut attendre le chargement.
async function ecouter(son, { lanceur, claude, prevenir }) {
  if (!fs.existsSync(lanceur)) throw new Error("kroko n'est pas installé");
  if (!kroko) {
    if (Date.now() < pasAvant) throw new Error("arrêté il y a peu, faute de mémoire");
    if (!(await internet(claude))) throw new Error("pas d'Internet");
    if (libre() < LIBRE_MIN) throw new Error(`pas assez de mémoire pour kroko (${libre().toFixed(0)} Mo libres)`);
  }
  kroko ??= demarrer(lanceur);
  const k = kroko;
  k.encours++;
  try {
    if (!k.charge) {
      const attente = prevenir();
      try {
        await auPlus(k.pret, CHARGEMENT, "chargement trop long");
        k.charge = true;
      } finally {
        await attente; // l'annonce est finie avant de répondre
      }
    }
    return await demander(k, son);
  } catch (e) {
    if (kroko === k) arreter(e.message);
    throw e;
  } finally {
    k.encours--;
    k.dernier = Date.now();
  }
}

async function demander(k, son) {
  const debut = Date.now();
  const rep = new Promise((ok, non) => k.demandes.push({ ok, non }));
  const taille = Buffer.alloc(4);
  taille.writeUInt32LE(son.length);
  k.p.stdin.write(taille);
  k.p.stdin.write(son);
  const { texte } = await auPlus(rep, REPONSE, "pas de réponse à temps");
  console.log(`[ecoute] kroko : ${((Date.now() - debut) / 1000).toFixed(1)} s`);
  return texte;
}

module.exports = { ecouter, pret };
