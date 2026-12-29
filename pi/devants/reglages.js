// Lit et écrit ~/friday-devants : reglages.txt (à corriger avec nano) et etat.json (tenu par Friday).
const fs = require("fs");
const path = require("path");

const DEPART = `# Quand Friday parle d'elle-même. Une correction ici compte dans la minute, sans redémarrer.
# Heure du point du matin, ou « non » pour ne pas en avoir.
semaine: 7:30
week-end: 9:00
# À partir de cette heure et jusqu'au point du matin (8:00 s'il n'y en a pas), aucune annonce et aucune vérification.
silence: 22:00
# Alerte quand un service de ~/friday-maison/serveurs.txt tombe : oui ou non.
alertes: oui
# Minutes entre deux vérifications des serveurs, de 2 à 120.
verifier: 10
# Pourcentage auquel Friday demande à être branchée, de 11 à 50, ou « non ».
batterie: 20
`;
const FIN_NUIT = 8 * 60;

const heure = (v, cle) => {
  if (/^non$/i.test(v)) return null;
  const m = String(v).match(/^(\d{1,2})\s*[:h]\s*(\d{2})?$/i);
  if (!m || m[1] > 23 || (m[2] || 0) > 59) throw new Error(`${cle} : il faut une heure comme 7:30, ou non`);
  return m[1] * 60 + Number(m[2] || 0);
};
const LIRE = {
  semaine: heure,
  "week-end": heure,
  silence: heure,
  alertes: (v) => {
    if (!/^(oui|non)$/i.test(v)) throw new Error("alertes : il faut oui ou non");
    return /^oui$/i.test(v);
  },
  verifier: (v) => {
    if (!(v >= 2 && v <= 120)) throw new Error("verifier : il faut un nombre de minutes entre 2 et 120");
    return Number(v);
  },
  batterie: (v) => {
    if (/^non$/i.test(v)) return null;
    const n = Number(String(v).replace(/\s*%$/, ""));
    if (!(n >= 11 && n <= 50)) throw new Error("batterie : il faut un pourcentage entre 11 et 50, ou non");
    return n;
  },
};
const enHeure = (min) => (min === null ? "non" : `${Math.floor(min / 60)}:${String(min % 60).padStart(2, "0")}`);
const minutes = (d) => d.getHours() * 60 + d.getMinutes();
const jour = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

const ecrire = (fichier, texte) => {
  fs.writeFileSync(`${fichier}.nouveau`, texte, { mode: 0o600 });
  fs.renameSync(`${fichier}.nouveau`, fichier);
};
const analyser = (texte) => {
  const r = {};
  for (const l of texte.split(/\r?\n/)) {
    const m = l.match(/^\s*([a-z-]+)\s*:\s*(.*?)\s*$/i);
    if (m && LIRE[m[1].toLowerCase()]) r[m[1].toLowerCase()] = LIRE[m[1].toLowerCase()](m[2], m[1]);
  }
  return r;
};

class Reglages {
  constructor(dossier) {
    this.dossier = dossier;
    this.fichier = path.join(dossier, "reglages.txt");
    this.fichierEtat = path.join(dossier, "etat.json");
    fs.mkdirSync(dossier, { recursive: true, mode: 0o700 });
    this.valeurs = analyser(DEPART);
    if (!fs.existsSync(this.fichier)) {
      ecrire(this.fichier, DEPART);
      this.etat = {};
      this.passerSiDepasse();
    }
    try {
      this.etat = JSON.parse(fs.readFileSync(this.fichierEtat, "utf8"));
    } catch {
      this.etat = {}; // premier démarrage, ou fichier abîmé : on repart de zéro
    }
    this.lire();
  }

  // Relit le fichier seulement s'il a changé. Une ligne fausse : on garde les réglages d'avant.
  lire() {
    try {
      const { mtimeMs } = fs.statSync(this.fichier);
      if (mtimeMs !== this.lu) {
        this.lu = mtimeMs;
        const neuves = { ...analyser(DEPART), ...analyser(fs.readFileSync(this.fichier, "utf8")) };
        const avant = this.heurePoint();
        this.valeurs = neuves;
        if (this.charge && this.heurePoint() !== avant) this.passerSiDepasse();
        this.charge = true;
      }
    } catch (e) {
      console.error(`[devants] reglages.txt : ${e.message}`);
    }
    return this.valeurs;
  }

  regler(changements) {
    let texte = fs.readFileSync(this.fichier, "utf8");
    for (const [cle, v] of Object.entries(changements)) {
      LIRE[cle](String(v), cle); // refuse une valeur fausse avant d'écrire
      const ligne = `${cle}: ${v}`;
      const re = new RegExp(`^\\s*${cle}\\s*:.*$`, "im");
      texte = re.test(texte) ? texte.replace(re, ligne) : `${texte.trimEnd()}\n${ligne}\n`;
    }
    ecrire(this.fichier, texte);
    this.lu = null;
    this.lire();
  }

  // Une heure réglée après coup vaut pour demain : pas de point surprise dans la minute.
  passerSiDepasse(d = new Date()) {
    const h = this.heurePoint(d);
    if (h !== null && minutes(d) >= h) this.garder({ dernierPoint: jour(d) });
  }

  garder(changements) {
    Object.assign(this.etat, changements);
    ecrire(this.fichierEtat, JSON.stringify(this.etat));
  }

  heurePoint(d = new Date()) {
    return this.valeurs[[0, 6].includes(d.getDay()) ? "week-end" : "semaine"];
  }

  silencieux(d = new Date()) {
    const soir = this.valeurs.silence;
    if (soir === null) return false;
    const matin = this.heurePoint(d) ?? FIN_NUIT;
    const h = minutes(d);
    return soir > matin ? h >= soir || h < matin : h >= soir && h < matin;
  }

  enPause() {
    return (this.etat.pauseJusque || 0) > Date.now();
  }

  decrire() {
    const v = this.valeurs;
    return `point du matin en semaine ${enHeure(v.semaine)}, le week-end ${enHeure(v["week-end"])} ; ${v.silence === null ? "pas d'heures de silence" : `silence dès ${enHeure(v.silence)}`} ; alerte de batterie ${v.batterie === null ? "coupée" : `à ${v.batterie} %`} ; alertes de panne ${!v.alertes ? "coupées" : this.enPause() ? `en pause jusqu'à ${new Date(this.etat.pauseJusque).toLocaleString("fr-FR", { weekday: "long", hour: "2-digit", minute: "2-digit" })}` : "actives"}`;
  }
}

module.exports = { Reglages, minutes, jour };
