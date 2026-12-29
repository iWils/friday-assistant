// L'écoute de Friday : ne perd plus le début des phrases, et transcrit avec Parakeet sur ton VPS,
// ou avec Kroko sur le Pi si le VPS ne répond pas.
// Aucun code du chatbot n'est modifié. Dans le .env : ASR_SERVER=parakeet.
const fs = require("fs");
const os = require("os");
const path = require("path");
const { brancher, chatbot } = require("./micro");
const { transcrire, finir } = require("./transcrire");
const secours = require("./secours");

// Phrases enregistrées d'avance avec Pico : elles marchent même sans Internet.
const PANNE = ["panne.wav", "Je ne peux pas t'écouter : mon serveur ne répond pas."];
const ATTENTE = ["attente.wav", "Mon serveur ne répond pas. Je me prépare à t'écouter toute seule, ça prend moins d'une minute."];

async function annoncer(dossier, [fichier, texte]) {
  try { chatbot("display").display({ status: "error", emoji: "😕", RGB: "#ff0000", text: texte }); } catch {}
  try {
    const son = path.join(dossier, fichier);
    const duree = (fs.statSync(son).size - 44) / 32; // 16 kHz, 16 bits, en millisecondes
    await chatbot("audio").playAudioData({ duration: duree, filePath: son });
  } catch (e) {
    console.error(`[ecoute] annonce impossible : ${e.message}`);
  }
}

module.exports = {
  name: "parakeet",
  displayName: "Parakeet sur le VPS",
  version: "2.1.0",
  type: "asr",
  audioFormat: "wav",
  activate: (ctx) => {
    const dossier = ctx.env.ECOUTE_DOSSIER || path.join(os.homedir(), "friday-ecoute");
    // Le chatbot charge ce module avant son propre code du micro : on attend qu'il ait fini.
    if (ctx.env.ECOUTE_SANS_MICRO !== "1") setImmediate(() => {
      try { brancher(ctx.env); } catch (e) { console.error(`[ecoute] micro d'origine gardé : ${e.message}`); }
    });
    return {
      recognizeAudio: async (fichier) => {
        if (!fs.existsSync(fichier)) return ""; // personne n'a parlé : rien n'est envoyé
        const son = fs.readFileSync(fichier);
        const corrections = path.join(dossier, "corrections.txt");
        if (!secours.pret()) { // tant que Kroko est en service, lui-même surveille le retour du VPS
          try {
            return await transcrire(son, corrections);
          } catch (e) {
            console.error(`[ecoute] VPS : ${e.message || e.code || e}`);
          }
        }
        try {
          return finir(await secours.ecouter(son, {
            lanceur: path.join(dossier, "kroko", "lancer"),
            claude: ctx.env.ANTHROPIC_BASE_URL,
            prevenir: () => annoncer(dossier, ATTENTE),
          }), corrections);
        } catch (e) {
          console.error(`[ecoute] secours : ${e.message}`);
          await annoncer(dossier, PANNE);
          return "";
        }
      },
    };
  },
};
