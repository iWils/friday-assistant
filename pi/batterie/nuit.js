// Mode nuit : pendant la plage choisie, le mot d'éveil est coupé et la LED de veille éteinte.
// Le bouton, les minuteurs et les rappels ne passent pas par ici : ils marchent comme le jour.
const path = require("path");

const minutes = (h) => {
  const m = String(h || "").match(/^(\d{1,2}):(\d{2})$/);
  return m && m[1] < 24 && m[2] < 60 ? m[1] * 60 + +m[2] : null;
};

function estNuit(plage, date = new Date()) {
  const debut = minutes(plage?.debut), fin = minutes(plage?.fin);
  if (debut === null || fin === null || debut === fin) return false;
  const m = date.getHours() * 60 + date.getMinutes();
  return debut < fin ? m >= debut && m < fin : m >= debut || m < fin;
}

const VEILLE = "#000055"; // couleur que le chatbot donne à la LED en veille

// suivre(etat) est appelé à chaque changement d'état de Friday.
function brancher(plage, { suivre = () => {}, periode = 20000, maintenant = () => new Date() } = {}) {
  const racine = path.dirname(require.main?.filename || path.join(process.cwd(), "dist", "index.js"));
  const { FlowStateMachine } = require(path.join(racine, "core", "chat-flow", "stateMachine"));
  const nuit = () => estNuit(plage, maintenant());
  let flux = null, ecran = null, appliquee = false;

  // Fait au premier changement d'état : tout le chatbot est alors chargé.
  const accrocher = () => {
    ecran = require(path.join(racine, "device", "display"));
    const afficher = ecran.display;
    ecran.display = (etat = {}) => afficher(etat.status === "idle" && nuit() ? { ...etat, RGB: "#000000" } : etat);
    const { WakeWordListener } = require(path.join(racine, "device", "wakeword"));
    const demarrer = WakeWordListener.prototype.start;
    WakeWordListener.prototype.start = function () {
      if (!nuit()) demarrer.call(this);
    };
  };

  const transition = FlowStateMachine.prototype.transitionTo;
  FlowStateMachine.prototype.transitionTo = function (etat) {
    if (!flux && plage) {
      try { accrocher(); } catch (e) { console.error(`[batterie] mode nuit indisponible : ${e.message}`); ecran = null; }
    }
    flux = this.ctx;
    suivre(etat);
    return transition.call(this, etat);
  };

  const verifier = () => {
    if (!flux || !ecran || nuit() === appliquee) return;
    // Pendant une discussion, on attend : le retour en veille applique déjà le bon réglage.
    if (flux.currentFlowName !== "sleep") return;
    appliquee = nuit();
    console.log(`[batterie] ${appliquee ? "mode nuit : micro au repos, bouton actif" : "fin du mode nuit"}`);
    if (appliquee) flux.wakeWordListener?.stop();
    else if (flux.chatActive && !flux.shutdownPromise) flux.wakeWordListener?.start();
    ecran.display({ RGB: appliquee ? "#000000" : VEILLE });
  };
  if (plage) setInterval(verifier, periode);
  return { nuit };
}

module.exports = { estNuit, minutes, brancher };
