// Couper la parole à Friday à la voix : pendant qu'elle parle, un petit programme écoute « Hey Friday »
// en retirant sa propre voix du micro. L'appel fait la même chose que le bouton. Rien n'est enregistré ni envoyé.
// Aucun code du chatbot n'est modifié.
const fs = require("fs");
const os = require("os");
const path = require("path");
const { spawn } = require("child_process");

const PARLE = ["answer", "external_answer"];
const LIBRE_MIN = 90; // Mo de mémoire libre : en dessous, seul le bouton la coupe
const attendre = (ms) => new Promise((f) => setTimeout(f, ms));

// « Hey Friday, stop » : elle se tait et retourne en veille, sans rien répondre.
const FINS = /^(?:(?:stop|arrete(?: toi)?|tais toi|chut|silence|c est bon|c est tout|ca suffit|ca va|laisse(?: tomber)?|au revoir|merci|ok|friday)(?: |$))+$/;
function finSeche(texte) {
  const t = texte.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, " ").trim();
  const reste = t.replace(/^(?:(?:hey|he|eh|et|ei|ai|a|ok) )?(?:friday|fride|fraide|freide|fridai|frida|fraidy|freddy|vendredi)(?: |$)/, "");
  return reste !== "" && FINS.test(reste);
}

// Où elle dit elle-même « Friday », en part de la phrase : à ce moment-là, elle ne doit pas se couper.
const noms = (texte) => [...texte.matchAll(/friday/gi)].map((m) => m.index / texte.length);

function memoireLibre() {
  try { return Number(fs.readFileSync("/proc/meminfo", "utf8").match(/MemAvailable:\s+(\d+)/)[1]) / 1024; } catch { return Infinity; }
}

function brancher(env) {
  const racine = path.dirname(require.main?.filename || path.join(process.cwd(), "dist", "index.js"));
  const { FlowStateMachine } = require(path.join(racine, "core", "chat-flow", "stateMachine"));
  const eveil = env.MOT_EVEIL_DOSSIER || path.join(os.homedir(), "mot-eveil");
  const python = env.COUPE_PYTHON || path.join(eveil, "venv", "bin", "python");
  let audio = null, web = null, arretSon = null;
  let veilleur = null; // le programme en cours
  let phrase = ""; // ce qu'elle est en train de dire
  let coupee = false; // la question en cours vient d'une interruption

  const accrocher = (ctx) => {
    audio = require(path.join(racine, "device", "audio"));
    web = require(path.join(racine, "device", "web-audio-bridge")).webAudioBridge;
    const { playAudioData, waitForPlaybackToStop } = audio;
    if (typeof playAudioData !== "function" || typeof waitForPlaybackToStop !== "function") throw new Error("cette version du chatbot n'est pas compatible");
    arretSon = waitForPlaybackToStop;
    audio.playAudioData = (params) => {
      if (veilleur && params?.filePath && params.duration > 0) veilleur.dire({ joue: params.filePath, t: Date.now(), nom: noms(phrase) });
      return playAudioData(params);
    };
    // Le chatbot attend déjà que le haut-parleur se taise avant d'ouvrir le micro : il attend aussi le nôtre.
    audio.waitForPlaybackToStop = () => {
      const son = waitForPlaybackToStop();
      const micro = veilleur?.ferme ? veilleur.libre : null; // seulement s'il est en train de le rendre
      return son || micro ? Promise.all([son, micro]).then(() => {}) : undefined;
    };
    const parole = ctx.streamResponser;
    const prevenir = parole?.sentencePlayCallback;
    if (parole) parole.sentencePlayCallback = (p) => { phrase = p?.sentence || ""; return prevenir?.(p); };
    const fin = ctx.shouldEndAutoListening;
    if (typeof fin === "function") ctx.shouldEndAutoListening = (texte) => (coupee && finSeche(texte)) || fin(texte);
  };

  const couper = (ctx, v) => {
    if (v !== veilleur || v.ferme || !PARLE.includes(ctx.currentFlowName)) return v.finir();
    // Comme un appui sur le bouton, puis comme « Hey Friday » : le programme garde le micro ouvert et passe la suite.
    veilleur = null;
    ctx.answerAbort?.abort();
    ctx.streamResponser.stop();
    Promise.resolve(arretSon()).then(() => v.dire({ tais: 1 }));
    coupee = true;
    ctx.startWakeSession();
    if (PARLE.includes(ctx.currentFlowName)) ctx.transitionTo("sleep"); // discussion désactivée entre-temps
  };

  const demarrer = (ctx) => {
    if ((veilleur && !veilleur.ferme) || web?.isAvailable?.() || !fs.existsSync(python)) return;
    if (memoireLibre() < LIBRE_MIN) return console.log("[coupe] mémoire trop juste : seul le bouton la coupe, cette fois");
    const p = spawn(python, ["-u", path.join(__dirname, "coupe.py")], { stdio: ["pipe", "pipe", "pipe"], env: { ...process.env, COUPE_SEUIL: env.COUPE_SEUIL || "", OMP_NUM_THREADS: "1", OPENBLAS_NUM_THREADS: "1" } });
    let rendu;
    const v = {
      ferme: false,
      libre: new Promise((f) => { rendu = f; }),
      dire: (m) => { if (!v.ferme && p.stdin.writable) p.stdin.write(`${JSON.stringify(m)}\n`); },
      finir: () => {
        if (v.ferme) return;
        v.ferme = true;
        p.stdin.end();
        // Il rend le micro en un dixième de seconde. S'il démarre encore, ou s'il est bloqué, on n'attend pas.
        if (!v.pret) { p.kill("SIGTERM"); rendu(); }
        setTimeout(() => { p.kill("SIGTERM"); }, 1000).unref();
        setTimeout(() => { p.kill("SIGKILL"); rendu(); }, 3000).unref();
        attendre(1200).then(rendu);
      },
    };
    p.stdin.on("error", () => {});
    let reste = "";
    p.stdout.on("data", (d) => {
      const lignes = (reste + d).split("\n");
      reste = lignes.pop();
      for (const l of lignes) {
        if (l === "PRET") v.pret = true;
        else if (l === "LIBRE") rendu();
        else {
          console.log(`[coupe] ${l}`);
          if (l.startsWith("COUPE")) couper(ctx, v);
        }
      }
    });
    p.stderr.on("data", (d) => console.error(`[coupe] ${String(d).trim().slice(-400)}`));
    p.once("error", (e) => { console.error(`[coupe] ${e.message}`); rendu(); });
    p.once("close", () => { v.ferme = true; rendu(); if (veilleur === v) veilleur = null; });
    veilleur = v;
  };

  const transition = FlowStateMachine.prototype.transitionTo;
  FlowStateMachine.prototype.transitionTo = function (etat) {
    const ctx = this.ctx;
    try {
      if (!audio) accrocher(ctx);
      if (PARLE.includes(etat)) { coupee = false; demarrer(ctx); }
      else {
        if (etat === "sleep") coupee = false;
        veilleur?.finir(); // avant que le chatbot ne demande le micro
      }
    } catch (e) { console.error(`[coupe] ${e.message}`); }
    return transition.call(this, etat);
  };
  console.log("[coupe] « Hey Friday » peut lui couper la parole");
}

module.exports = {
  name: "coupe",
  displayName: "Couper la parole à la voix",
  version: "1.0.0",
  type: "llm-tools",
  activate: (ctx) => {
    try { brancher(ctx.env); } catch (e) { console.error(`[coupe] ${e.message}`); }
    return { getTools: () => [] };
  },
  finSeche,
};
