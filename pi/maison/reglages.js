// Lit ~/friday-maison : reglages.txt (appareils interdits ou libres) et serveurs.txt.
const fs = require("fs");
const path = require("path");

const simplifier = (t) => String(t ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();

const lignes = (fichier) => {
  try {
    return fs.readFileSync(fichier, "utf8").split(/\r?\n/).map((l) => l.trim()).filter((l) => l && !l.startsWith("#"));
  } catch (e) {
    if (e.code === "ENOENT") return [];
    throw e;
  }
};

// Les fichiers sont relus à chaque demande : une correction avec nano compte tout de suite.
class Reglages {
  constructor(dossier) {
    this.dossier = dossier;
  }

  regles() {
    const r = { interdit: [], libre: [] };
    for (const l of lignes(path.join(this.dossier, "reglages.txt"))) {
      const m = l.match(/^(interdit|libre)\s*:\s*(.+)$/i);
      if (!m || !simplifier(m[2])) throw new Error(`ligne incomprise dans reglages.txt : ${l}`);
      r[m[1].toLowerCase()].push(simplifier(m[2]));
    }
    return r;
  }

  serveurs() {
    const dns = lignes(path.join(this.dossier, "dns.txt")); // écrit par dehors.sh
    return lignes(path.join(this.dossier, "serveurs.txt")).map((l) => {
      const [nom, adresse, code] = l.split("|").map((x) => x.trim());
      if (!nom || !adresse || (code && !/^[1-5]\d\d$/.test(code))) throw new Error(`ligne incomprise dans serveurs.txt : ${l}`);
      return { nom, adresse, attendu: code ? Number(code) : undefined, dns };
    });
  }
}

module.exports = { Reglages, simplifier };
