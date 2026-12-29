// Lecture et écriture des fichiers de mémoire, lisibles par le seul compte pi.
const fs = require("fs");
const path = require("path");

const lire = (fichier) => {
  try {
    return fs.readFileSync(fichier, "utf8");
  } catch (e) {
    if (e.code === "ENOENT") return "";
    throw e;
  }
};

// Écrit à côté puis renomme : une coupure de courant ne laisse pas un fichier à moitié écrit.
const ecrire = (fichier, contenu) => {
  fs.mkdirSync(path.dirname(fichier), { recursive: true, mode: 0o700 });
  const provisoire = `${fichier}.nouveau`;
  const f = fs.openSync(provisoire, "w", 0o600);
  fs.writeSync(f, contenu);
  fs.fsyncSync(f);
  fs.closeSync(f);
  fs.renameSync(provisoire, fichier);
};

const jourLocal = (d = new Date()) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

// Sans accents ni majuscules, pour que « café » trouve « Cafe ».
const simple = (texte) => texte.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

const VIDES = new Set("les des une aux que qui quoi est sur pour par dans avec mon mes ton tes son ses nos vos leur pas plus elle ils nous vous parle dit cela cette ces".split(" "));
const motsUtiles = (texte) => [...new Set(simple(texte).match(/[\p{L}\p{N}]+/gu) || [])].filter((m) => m.length > 2 && !VIDES.has(m));

// Un mot est trouvé même au pluriel ou conjugué autrement : on compare le début.
const note = (mots, texte) => {
  const t = (simple(texte).match(/[\p{L}\p{N}]+/gu) || []);
  return mots.filter((m) => t.some((x) => x.startsWith(m.length > 5 ? m.slice(0, -2) : m.replace(/[sx]$/, "")))).length;
};

module.exports = { lire, ecrire, jourLocal, motsUtiles, note };
