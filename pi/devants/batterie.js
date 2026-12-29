// Prévient quand la batterie baisse : une fois au seuil réglé, une dernière fois vers 13 %, juste avant
// l'arrêt propre de la PiSugar (10 %). La lecture vient du module de 11-batterie.sh.
const fs = require("fs");
const path = require("path");

const DERNIER = 13;
const LECTURES = 2; // une lecture isolée peut être fausse
const REMONTEE = 10; // points au-dessus du seuil pour pouvoir prévenir à nouveau

class Batterie {
  constructor(reglages, { module: dossierModule = path.join(__dirname, "..", "batterie"), lire } = {}) {
    const fichier = path.join(dossierModule, "mesure.js");
    this.reglages = reglages;
    this.mesurer = lire || (fs.existsSync(fichier) ? require(fichier).batterie : null);
    this.basses = [0, 0];
  }

  seuils() {
    const s = this.reglages.valeurs.batterie;
    return s === null ? [] : s > DERNIER + 2 ? [s, DERNIER] : [s];
  }

  // Appelée chaque minute, même pendant que Friday attend le calme : branchée entre-temps, elle se tait.
  async relever() {
    this.etat = this.mesurer ? await this.mesurer() : null;
    if (!this.etat) return;
    const { pct, branche } = this.etat;
    const seuils = this.seuils();
    this.basses = this.basses.map((n, i) => (!branche && pct <= seuils[i] ? n + 1 : 0));
    const dits = this.reglages.etat.batterieDits || 0;
    if (dits && (branche || pct >= (seuils[0] || 0) + REMONTEE)) this.reglages.garder({ batterieDits: 0 });
  }

  // Nombre de seuils franchis, à comparer à ce qui a déjà été dit (gardé après un redémarrage).
  niveau() {
    return this.basses[1] >= LECTURES ? 2 : this.basses[0] >= LECTURES ? 1 : 0;
  }

  phrase() {
    this.dite = this.niveau();
    if (this.dite <= (this.reglages.etat.batterieDits || 0)) return "";
    const pct = Math.round(this.etat.pct); // le chatbot efface le signe %, d'où « pour cent »
    return this.dite === 2
      ? `Ma batterie n'est plus qu'à ${pct} pour cent. Branche-moi maintenant, sinon je vais m'éteindre.`
      : `Ma batterie est à ${pct} pour cent. Pense à me brancher.`;
  }

  annoncer() {
    this.reglages.garder({ batterieDits: this.dite });
  }
}

module.exports = { Batterie };
