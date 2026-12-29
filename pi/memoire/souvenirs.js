// Souvenirs : un par ligne dans souvenirs.txt, « date | texte ». Le fichier se corrige à la main.
const path = require("path");
const { lire, ecrire, jourLocal, motsUtiles, note } = require("./fichiers");

const MAX_SOUVENIRS = 200;
const MAX_CARACTERES = 300; // par souvenir
const MAX_ENVOI = 6000; // caractères joints à chaque question

class Souvenirs {
  constructor(dossier, delai) {
    this.fichier = path.join(dossier, "souvenirs.txt");
    this.delai = delai;
    this.modifie = 0;
    this.vus = [];
  }

  lignes() {
    return lire(this.fichier).split("\n").map((l) => l.trim()).filter((l) => l && !l.startsWith("#"));
  }

  enregistrer(lignes) {
    ecrire(this.fichier, lignes.map((l) => l + "\n").join(""));
    this.modifie = Date.now();
  }

  // Après une modification, la liste montrée ne bouge pas pendant quelques secondes :
  // les numéros restent valables et la demande envoyée à Claude ne change pas en cours de réponse.
  liste() {
    if (Date.now() - this.modifie >= this.delai) this.vus = this.lignes();
    if (!this.vus.length) return "Souvenirs actuels : aucun.";
    const choix = [];
    let taille = 0;
    for (let i = this.vus.length - 1; i >= 0; i--) {
      const ligne = `${i + 1}. ${this.vus[i]}`;
      if ((taille += ligne.length + 1) > MAX_ENVOI) break;
      choix.unshift(ligne);
    }
    const caches = this.vus.length - choix.length;
    return `Souvenirs actuels, avec leur date d'enregistrement${caches ? ` (${caches} plus anciens à retrouver avec chercher_memoire)` : ""} :\n${choix.join("\n")}`;
  }

  // Traduit les numéros montrés à Claude en lignes du fichier actuel.
  viser(numeros) {
    const voulues = numeros.map((n) => this.vus[n - 1]).filter(Boolean);
    return new Set(this.lignes().filter((l) => voulues.includes(l)));
  }

  ajouter(texte, remplace) {
    const propre = String(texte || "").replace(/\s+/g, " ").trim().slice(0, MAX_CARACTERES);
    if (!propre) throw new Error("souvenir vide");
    const anciennes = remplace ? this.viser([remplace]) : new Set();
    const lignes = this.lignes().filter((l) => !anciennes.has(l));
    if (lignes.some((l) => l.replace(/^[\d-]+ \| /, "").toLowerCase() === propre.toLowerCase())) return "Déjà connu.";
    if (lignes.length >= MAX_SOUVENIRS) throw new Error(`mémoire pleine, ${MAX_SOUVENIRS} souvenirs : propose à l'utilisateur d'en effacer`);
    lignes.push(`${jourLocal()} | ${propre}`);
    this.enregistrer(lignes);
    return remplace && !anciennes.size ? "Noté, mais l'ancien souvenir n'a pas été trouvé." : "Noté.";
  }

  effacer(numeros) {
    const visees = this.viser(numeros);
    if (!visees.size) throw new Error("aucun souvenir ne porte ces numéros");
    this.enregistrer(this.lignes().filter((l) => !visees.has(l)));
    return `Effacé : ${[...visees].map((l) => l.replace(/^[\d-]+ \| /, "")).join(" ; ")}`;
  }

  vider() {
    const n = this.lignes().length;
    this.enregistrer([]);
    return `${n} souvenir(s) effacé(s).`;
  }

  chercher(mots) {
    const utiles = motsUtiles(mots);
    return this.lignes().map((l) => [note(utiles, l), l]).filter(([n]) => n).sort((a, b) => b[0] - a[0]).slice(0, 5).map(([, l]) => l);
  }
}

module.exports = { Souvenirs };
