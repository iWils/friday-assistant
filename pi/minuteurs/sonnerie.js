// Fait sonner et parler Friday d'elle-même. Le chatbot sait déjà dire un message venu de l'extérieur
// (état « external_answer », prévu pour les messageries) : on s'en sert, sans modifier son code.
const path = require("path");
const { spawn } = require("child_process");

const FOIS = 3;
const PATIENCE_MS = 10000; // en écoute sans bouton, on laisse finir une phrase avant de couper

let flux = null; // la conversation en cours du chatbot
let passages = 0; // change quand l'utilisateur parle ou appuie : il a entendu

function brancher() {
  const racine = path.dirname(require.main?.filename || path.join(process.cwd(), "dist", "index.js"));
  const { FlowStateMachine } = require(path.join(racine, "core", "chat-flow", "stateMachine"));
  const origine = FlowStateMachine.prototype.transitionTo;
  FlowStateMachine.prototype.transitionTo = function (etat) {
    flux = this.ctx;
    if (etat === "listening" || etat === "asr" || (etat === "wake_listening" && this.ctx.wakeChimePending)) passages++;
    return origine.call(this, etat);
  };
  const { alsaOutputDevice } = require(path.join(racine, "device", "audio-device"));
  return alsaOutputDevice;
}

const attendre = (ms) => new Promise((f) => setTimeout(f, ms));
const LIBRES = ["sleep", "music", "image"];

// Attend un moment où parler ne coupe pas l'utilisateur ni une réponse.
async function placeLibre() {
  let ecoute = 0;
  for (;;) {
    if (flux) {
      if (LIBRES.includes(flux.currentFlowName)) return;
      ecoute = flux.currentFlowName === "wake_listening" ? ecoute + 500 : 0;
      if (ecoute >= PATIENCE_MS) return;
    }
    await attendre(500);
  }
}

const cloche = (sortie, gain) => new Promise((fin) => {
  const p = spawn("sox", ["-q", "-n", "-r", "48000", "-c", "2", "-t", "alsa", sortie, "synth", "1.4", "pluck", "E5", "pluck", "A5", "delay", "0", "0.25", "remix", "-", "-", "repeat", "1", "gain", "-n", String(gain)], { stdio: "ignore" });
  const garde = setTimeout(() => p.kill("SIGKILL"), 6000);
  const conclure = (code) => { clearTimeout(garde); fin(code === 0); };
  p.on("error", (e) => { console.error(`[minuteurs] cloche : ${e.message}`); conclure(1); });
  p.on("exit", conclure);
});

// phrase() est relue à chaque annonce, et nouveau() dit si un autre minuteur est arrivé entre-temps.
async function sonner(phrase, nouveau, { sortie, gain, pause }) {
  await placeLibre();
  let debut = passages;
  for (let i = 0; i < FOIS; i++) {
    if (i) {
      for (let t = 0; t < pause && passages === debut; t += 1000) {
        await attendre(Math.min(1000, pause));
        if (nouveau()) { i = 0; break; }
      }
      if (passages !== debut && !nouveau()) return;
      await placeLibre();
      if (i === 0) debut = passages;
    }
    if (passages !== debut) return;
    // Micro fermé et musique coupée pendant la cloche, sinon elle passerait pour une parole.
    if (flux.currentFlowName !== "sleep") flux.transitionTo("sleep");
    await cloche(sortie, gain);
    await placeLibre();
    if (passages !== debut) return; // bouton pressé pendant la cloche
    flux.pendingExternalReply = phrase();
    flux.pendingExternalEmoji = "⏰";
    flux.transitionTo("external_answer");
    const limite = Date.now() + 60000;
    while (flux.currentFlowName === "external_answer") {
      if (Date.now() > limite) { // voix bloquée : on rend la main
        flux.streamResponser.stop();
        flux.transitionTo("sleep");
      }
      await attendre(200);
    }
  }
}

module.exports = { brancher, cloche, sonner };
