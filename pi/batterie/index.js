// Batterie de Friday : relevé chaque minute et mode nuit. Tout reste sur le Pi, rien n'est envoyé.
const os = require("os");
const path = require("path");
const { brancher } = require("./nuit");
const { enregistrer, reglages } = require("./mesure");

module.exports = {
  name: "batterie",
  displayName: "Batterie et mode nuit",
  version: "1.0.0",
  type: "llm-tools",
  activate: () => {
    let plage = null;
    try { plage = require("./reglages.json").nuit; } catch { /* pas de mode nuit */ }
    let debut = null, cumul = 0; // temps passé hors veille
    const actif = () => {
      const t = Date.now();
      const s = cumul + (debut ? (t - debut) / 1000 : 0);
      cumul = 0;
      if (debut) debut = t;
      return s;
    };
    try {
      const { nuit } = brancher(plage, {
        suivre: (etat) => {
          const t = Date.now();
          if (debut) cumul += (t - debut) / 1000;
          debut = etat === "sleep" ? null : t;
        },
      });
      enregistrer(path.join(os.homedir(), "friday-batterie"), {
        mode: () => (nuit() ? "nuit" : "jour"),
        actif,
        texteReglages: reglages(path.join(__dirname, "..", "..")),
      });
    } catch (e) {
      console.error(`[batterie] ${e.message}`);
    }
    return { getTools: () => [] };
  },
};
