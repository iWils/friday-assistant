// Garde-fou : une action sensible n'est exécutée qu'après un « oui » de l'utilisateur, dit dans une
// NOUVELLE prise de parole. Le chatbot n'écrit son historique qu'à la fin d'un tour complet :
// tant que ce fichier n'a pas changé depuis la demande, c'est encore Claude qui parle tout seul.
const fs = require("fs");
const path = require("path");
const { simplifier } = require("./reglages");

const DELAI_MS = 90000;
const OUI = /\b(oui|ouais|confirme|confirmer|vas y|d accord|ok|okay|c est bon|fais le)\b/;
const NON = /\b(non|annule|annuler|stop|arrete|pas)\b/;

class Garde {
  constructor(dossierHistorique) {
    this.dossier = dossierHistorique;
    this.attente = null;
  }

  dernierTour() {
    try {
      const dates = fs.readdirSync(this.dossier).filter((f) => f.endsWith(".json"))
        .map((f) => fs.statSync(path.join(this.dossier, f)).mtimeMs);
      return Math.max(0, ...dates);
    } catch {
      return 0;
    }
  }

  demander(libelle, executer) {
    this.attente = { libelle, executer, date: Date.now(), tour: this.dernierTour() };
    return `RIEN N'EST FAIT. Cette action demande l'accord de l'utilisateur. Demande-lui à voix haute : « ${libelle}, tu confirmes ? », puis arrête-toi et attends sa réponse. N'appelle confirmer_action qu'après son oui.`;
  }

  async confirmer(paroles) {
    const a = this.attente;
    this.attente = null; // une demande ne sert qu'une fois, quoi qu'il arrive
    if (!a) return "Aucune action n'attend de confirmation. Rien n'a été fait.";
    if (Date.now() - a.date > DELAI_MS) return `La demande « ${a.libelle} » a expiré. Rien n'a été fait : si l'utilisateur la veut toujours, recommence.`;
    if (this.dernierTour() <= a.tour) return `Refusé : l'utilisateur n'a pas encore répondu. La demande « ${a.libelle} » est annulée et rien n'a été fait. Dis-le-lui.`;
    const dit = simplifier(paroles);
    if (!OUI.test(dit) || NON.test(dit)) return `Pas de oui clair : « ${a.libelle} » est annulé et rien n'a été fait.`;
    return a.executer();
  }
}

module.exports = { Garde, DELAI_MS };
