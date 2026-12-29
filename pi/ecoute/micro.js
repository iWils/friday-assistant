// Remplace l'enregistrement du chatbot. Après « Hey Friday », le programme d'écoute garde le micro
// ouvert et passe ici la suite du son : il n'y a plus de moment où Friday est sourde.
const fs = require("fs");
const net = require("net");
const os = require("os");
const path = require("path");
const { spawn } = require("child_process");
const { Oreille, OCTETS } = require("./oreille");
const { preparer } = require("./transcrire");

const GARDES = 30; // phrases gardées sur la carte
let fond; // bruit de la pièce, d'une écoute à l'autre
let fondLe = 0;
let carillonDemande = false;

const suite = () => path.join(process.env.MOT_EVEIL_DOSSIER || path.join(os.homedir(), "mot-eveil"), "suite.sock");

// Le micro passé par le programme d'écoute, ou null s'il n'y en a pas.
function reprendre(fichier) {
  return new Promise((ok) => {
    if (!fs.existsSync(fichier)) return ok(null);
    const s = net.connect(fichier);
    s.once("error", () => ok(null));
    s.once("connect", () => ok({ flux: s, veille: null, arreter: () => s.end(), fin: new Promise((f) => s.once("close", f)) }));
  });
}

function ouvrir(entree) {
  const p = spawn("sox", ["-q", "--buffer", "2048", "-t", "alsa", entree, "-r", "16000", "-b", "16", "-e", "signed-integer", "-L", "-c", "1", "-t", "raw", "-"], { stdio: ["ignore", "pipe", "pipe"] });
  let plainte = "";
  p.stderr.on("data", (d) => { plainte = (plainte + d).slice(-300); });
  const fin = new Promise((f) => { p.once("close", f); p.once("error", (e) => { plainte = e.message; f(); }); });
  return { flux: p.stdout, veille: 0, arreter: () => p.kill("SIGTERM"), fin, plainte: () => plainte.trim() };
}

// Bip d'éveil, joué pendant que le micro écoute.
function carillon(sortie, fini) {
  const p = spawn("sox", ["-q", "-n", "-r", "48000", "-c", "2", "-t", "alsa", sortie, "synth", "0.3", "sine", "720-1320", "vol", "0.35", "fade", "q", "0.02", "0.30", "0.08", "gain", "-30"], { stdio: "ignore" });
  const garde = setTimeout(() => p.kill("SIGKILL"), 1500);
  const conclure = () => { clearTimeout(garde); setTimeout(fini, 150); };
  p.once("error", conclure);
  p.once("exit", conclure);
}

function ranger(dossier) {
  try {
    const vieux = fs.readdirSync(dossier).filter((f) => /^user-\d+\.wav$/.test(f)).sort().slice(0, -GARDES);
    for (const f of vieux) fs.unlinkSync(path.join(dossier, f));
  } catch {}
}

async function enregistrer(fichier, duree, signal, { entree, sortie, silence, bip = true }) {
  if (signal?.aborted) throw signal.reason;
  const sonner = carillonDemande;
  carillonDemande = false;
  const source = (await reprendre(suite())) || ouvrir(entree);
  const oreille = new Oreille({ fond: Date.now() - fondLe < 120000 ? fond : undefined, silence, attente: duree });
  let sourd = false;
  let reste = Buffer.alloc(0);
  const verdict = await new Promise((ok) => {
    source.flux.resume();
    if (signal?.aborted) return ok("abandon");
    signal?.addEventListener("abort", () => ok("abandon"), { once: true });
    source.fin.then(() => ok("panne"));
    source.flux.on("error", () => ok("panne"));
    let aSonner = sonner;
    let prevenu = false;
    source.flux.on("data", (d) => {
      reste = reste.length ? Buffer.concat([reste, d]) : d;
      if (source.veille === null) { // en tête : combien d'octets viennent d'avant l'appel
        if (reste.length < 4) return;
        source.veille = reste.readUInt32LE(0);
        source.repris = true;
        reste = reste.subarray(4);
      }
      let i = 0;
      for (; i + OCTETS <= reste.length; i += OCTETS) {
        const avant = source.veille > 0;
        const etat = oreille.entendre(reste.subarray(i, i + OCTETS), { sourd, veille: avant });
        if (avant && (source.veille -= OCTETS) <= 0) oreille.marquer();
        if (!prevenu && oreille.debut !== null) { prevenu = true; preparer(); }
        if (etat) { source.flux.removeAllListeners("data"); source.flux.resume(); return ok(etat); }
      }
      reste = reste.subarray(i);
      // Le bip attend que le retard soit rattrapé, et se tait si tu parles déjà.
      if (aSonner && !(source.veille > 0) && d.length < 32768) {
        aSonner = false;
        if (!oreille.parle && bip) { sourd = true; carillon(sortie, () => { sourd = false; }); }
      }
    });
  });
  source.arreter();
  await source.fin; // le micro est libre avant de continuer
  if (verdict === "abandon") throw signal.reason;
  if (verdict === "panne") throw new Error(`le micro s'est arrêté ${source.plainte?.() || ""}`);
  fond = oreille.fond;
  fondLe = Date.now();
  const bruit = `bruit ${fond.toFixed(0)}`;
  if (verdict === "rien") {
    console.log(`[ecoute] personne n'a parlé (${bruit})`);
    return `${fichier}.vide`; // ce fichier n'existe pas : rien ne part au VPS
  }
  const wav = oreille.wav();
  fs.writeFileSync(fichier, wav);
  ranger(path.dirname(fichier));
  console.log(`[ecoute] phrase de ${((wav.length - 44) / 32000).toFixed(1)} s (${bruit}, voix ${oreille.crete.toFixed(0)}${source.repris ? ", sans coupure après l'appel" : ""})`);
  return fichier;
}

// Les modules du chatbot qui parlent au matériel.
function chatbot(nom) {
  return require(path.join(path.dirname(require.main?.filename || path.join(process.cwd(), "dist", "index.js")), "device", nom));
}

function brancher(env) {
  const audio = chatbot("audio");
  const voix = chatbot("voice-detect");
  const { alsaInputDevice: entree, alsaOutputDevice: sortie } = chatbot("audio-device");
  const { webAudioBridge } = chatbot("web-audio-bridge");
  const manques = ["recordAudio", "recordAudioManually", "playWakeupChime"].filter((n) => typeof audio[n] !== "function");
  if (typeof voix.getDynamicVoiceDetectLevel !== "function") manques.push("getDynamicVoiceDetectLevel");
  if (manques.length) throw new Error(`cette version du chatbot n'a pas ${manques.join(", ")}`);
  const silence = Number(env.VOICE_DETECT_END_SILENCE_SEC) > 0 ? Number(env.VOICE_DETECT_END_SILENCE_SEC) : 1.5;
  const { recordAudio, recordAudioManually, playWakeupChime } = audio;
  const web = () => webAudioBridge?.isAvailable?.();
  const mesurer = voix.getDynamicVoiceDetectLevel;

  // Le chatbot mesurait le bruit de la pièce juste après l'appel, donc pendant que tu parlais.
  voix.getDynamicVoiceDetectLevel = async () => (web() ? mesurer() : 2);
  audio.playWakeupChime = async () => { if (web()) return playWakeupChime(); carillonDemande = true; };
  audio.recordAudio = (fichier, duree = 10, niveau, signal, ...suiteArgs) =>
    web() ? recordAudio(fichier, duree, niveau, signal, ...suiteArgs) : enregistrer(fichier, duree, signal, { entree, sortie, silence, bip: env.ECOUTE_BIP !== "non" });
  // Au bouton : on garde le quart de seconde qui suit le relâchement, pour ne pas couper le dernier mot.
  audio.recordAudioManually = (...args) => {
    if (!web()) { liberer(); preparer(); }
    const r = recordAudioManually(...args);
    return web() ? r : { result: r.result, stop: () => setTimeout(r.stop, 250) };
  };
  process.env.FRIDAY_SUITE = "1"; // dit au programme d'écoute de garder le micro ouvert
  console.log("[ecoute] micro sans coupure branché");
}

// Bouton pressé juste après l'appel : on reprend le micro au programme d'écoute.
function liberer() {
  try {
    process.kill(Number(fs.readFileSync(`${suite()}.pid`, "utf8")), "SIGTERM");
    Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 150);
  } catch {}
}

module.exports = { brancher, enregistrer, chatbot };
