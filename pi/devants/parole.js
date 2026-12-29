// Fait parler Friday d'elle-même, une seule fois, quand elle est au repos. Comme les minuteurs, on se
// sert de l'état « external_answer » du chatbot, sans modifier son code.
const fs = require("fs");
const os = require("os");
const path = require("path");
const { spawn } = require("child_process");

const CALME_MS = 4000;
const SONNERIE_MS = 90000; // un minuteur sonne jusqu'à trois fois : on le laisse finir
const attendre = (ms) => new Promise((f) => setTimeout(f, ms));

let flux = null; // la conversation en cours du chatbot
let depuis = 0; // dernier changement d'état

function brancher() {
  const racine = path.dirname(require.main?.filename || path.join(process.cwd(), "dist", "index.js"));
  const { FlowStateMachine } = require(path.join(racine, "core", "chat-flow", "stateMachine"));
  const origine = FlowStateMachine.prototype.transitionTo;
  FlowStateMachine.prototype.transitionTo = function (etat) {
    flux = this.ctx;
    depuis = Date.now();
    return origine.call(this, etat);
  };
  return require(path.join(racine, "device", "audio-device")).alsaOutputDevice;
}

// Un minuteur sonne, ou va sonner ? Sa liste est réécrite à l'instant où il sonne. Sans cette
// attente, un rappel et le point du matin réglés à la même heure se parleraient l'un sur l'autre.
function minuteur(fichier = path.join(process.env.MINUTEURS_DOSSIER || path.join(os.homedir(), "friday-minuteurs"), "minuteurs.json")) {
  try {
    if (Math.abs(Date.now() - fs.statSync(fichier).mtimeMs) < SONNERIE_MS) return true;
    return JSON.parse(fs.readFileSync(fichier, "utf8")).some((e) => e.echeance < Date.now() + 5000);
  } catch {
    return false; // pas de minuteurs
  }
}

// Au repos depuis quelques secondes : ni question, ni réponse, ni minuteur, ni musique.
async function calme(limite) {
  while (!(flux && ["sleep", "image"].includes(flux.currentFlowName) && Date.now() - depuis >= CALME_MS && !minuteur())) {
    if (Date.now() > limite) return false;
    await attendre(500);
  }
  return true;
}

const signal = (sortie, gain) => new Promise((fin) => {
  const p = spawn("sox", ["-q", "-n", "-r", "48000", "-c", "2", "-t", "alsa", sortie, "synth", "1", "pluck", "C5", "pluck", "G5", "delay", "0", "0.15", "remix", "-", "-", "gain", "-n", String(gain)], { stdio: "ignore" });
  const garde = setTimeout(() => p.kill("SIGKILL"), 5000);
  const conclure = () => { clearTimeout(garde); fin(); };
  p.on("error", conclure); // sans signal, elle parle quand même
  p.on("exit", conclure);
});

// phrase() est relue au dernier moment ; vide, elle annule. Rend true si Friday a parlé.
async function dire(phrase, { sortie, gain, emoji, patience = 30 * 60000 }) {
  const limite = Date.now() + patience;
  if (!(await calme(limite)) || !phrase()) return false;
  const avant = depuis;
  await signal(sortie, gain);
  if (depuis !== avant && !(await calme(limite))) return false; // L'utilisateur a parlé pendant le signal : il passe d'abord
  const texte = phrase();
  if (!texte) return false;
  flux.pendingExternalReply = texte.replace(/(\p{L})-(?=\p{L})/gu, "$1 "); // le chatbot lit un trait d'union comme une virgule
  flux.pendingExternalEmoji = emoji;
  flux.transitionTo("external_answer");
  const fin = Date.now() + 120000;
  while (flux.currentFlowName === "external_answer") {
    if (Date.now() > fin) { // voix bloquée : on rend la main
      flux.streamResponser.stop();
      flux.transitionTo("sleep");
    }
    await attendre(200);
  }
  return true;
}

module.exports = { brancher, dire };
