// Liste des minuteurs et rappels, dans ~/friday-minuteurs/minuteurs.json. Elle survit à un redémarrage.
const fs = require("fs");
const path = require("path");

const MAX = 30;
const REPETITIONS = { jour: "tous les jours", semaine: "toutes les semaines", jours_ouvres: "du lundi au vendredi" };
const JOUR_MS = 86400000;

const duree = (ms) => {
  const s = Math.max(1, Math.round(ms / 1000));
  if (s < 60) return `${s} seconde${s > 1 ? "s" : ""}`;
  const j = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
  const p = [];
  if (j) p.push(`${j} jour${j > 1 ? "s" : ""}`);
  if (h) p.push(`${h} heure${h > 1 ? "s" : ""}`);
  if (m && !j) p.push(`${m} minute${m > 1 ? "s" : ""}`);
  if (r && !h && !j && m < 10) p.push(`${r} seconde${r > 1 ? "s" : ""}`);
  return p.join(" et ");
};
const quand = (ms) => new Date(ms).toLocaleString("fr-FR", { weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });

class Agenda {
  constructor(dossier) {
    this.fichier = path.join(dossier, "minuteurs.json");
    this.liste = [];
    try {
      const lus = JSON.parse(fs.readFileSync(this.fichier, "utf8"));
      this.liste = lus.filter((e) => Number.isInteger(e.id) && Number.isFinite(e.echeance) && typeof e.texte === "string");
    } catch (e) {
      if (e.code !== "ENOENT") {
        console.error(`[minuteurs] fichier illisible, mis de côté : ${e.message}`);
        try { fs.renameSync(this.fichier, `${this.fichier}.abime`); } catch { /* rien à garder */ }
      }
    }
  }

  enregistrer() {
    fs.mkdirSync(path.dirname(this.fichier), { recursive: true, mode: 0o700 });
    const provisoire = `${this.fichier}.nouveau`;
    const f = fs.openSync(provisoire, "w", 0o600);
    fs.writeSync(f, JSON.stringify(this.liste, null, 1));
    fs.fsyncSync(f);
    fs.closeSync(f);
    fs.renameSync(provisoire, this.fichier);
  }

  ajouter({ type, texte, dans_secondes: dans, heure, jour, repetition }) {
    if (this.liste.length >= MAX) throw new Error(`déjà ${MAX} minuteurs et rappels, il faut en annuler`);
    if (repetition && !REPETITIONS[repetition]) throw new Error("répétition inconnue");
    const maintenant = Date.now();
    const propre = String(texte || "").replace(/\s+/g, " ").trim().slice(0, 200);
    if (type !== "minuteur" && !propre) throw new Error("il manque ce qu'il faut rappeler");
    let echeance;
    if (dans !== undefined && dans !== null && !heure) {
      const s = Number(dans);
      if (!(s >= 5 && s <= 366 * 86400)) throw new Error("la durée doit aller de 5 secondes à un an");
      echeance = maintenant + s * 1000;
    } else {
      const h = String(heure || "").match(/^(\d{1,2})[:h](\d{2})$/);
      if (!h || h[1] > 23 || h[2] > 59) throw new Error("il faut dans_secondes, ou une heure au format HH:MM");
      const d = new Date(maintenant);
      if (jour) {
        const m = String(jour).match(/^(\d{4})-(\d{2})-(\d{2})$/);
        if (!m) throw new Error("jour attendu au format AAAA-MM-JJ");
        d.setFullYear(+m[1], m[2] - 1, +m[3]);
        if (d.getMonth() !== m[2] - 1) throw new Error("ce jour n'existe pas");
      }
      d.setHours(+h[1], +h[2], 0, 0);
      if (!jour && d <= maintenant) d.setDate(d.getDate() + 1);
      if (repetition === "jours_ouvres") while ([0, 6].includes(d.getDay())) d.setDate(d.getDate() + 1);
      if (d <= maintenant) throw new Error("ce moment est déjà passé");
      if (d - maintenant > 366 * JOUR_MS) throw new Error("c'est dans plus d'un an");
      echeance = d.getTime();
    }
    const id = 1 + Math.max(0, ...this.liste.map((e) => e.id));
    const e = { id, type: type === "minuteur" ? "minuteur" : "rappel", texte: propre, echeance, duree: dans && !heure ? Number(dans) * 1000 : undefined, repetition: repetition || undefined };
    this.liste.push(e);
    this.enregistrer();
    return e;
  }

  annuler(ids) {
    const partis = this.liste.filter((e) => ids.includes(e.id));
    if (!partis.length) throw new Error("aucun minuteur ni rappel ne porte ce numéro");
    this.liste = this.liste.filter((e) => !ids.includes(e.id));
    this.enregistrer();
    return partis;
  }

  // Retire ceux qui sont arrivés à échéance ; un rappel répété est aussitôt reprogrammé.
  echus(maintenant = Date.now()) {
    const e = this.liste.filter((x) => x.echeance <= maintenant).sort((a, b) => a.echeance - b.echeance);
    if (!e.length) return e;
    this.liste = this.liste.filter((x) => x.echeance > maintenant);
    for (const x of e) {
      if (!x.repetition) continue;
      const d = new Date(x.echeance);
      do d.setDate(d.getDate() + (x.repetition === "semaine" ? 7 : 1));
      while (d <= maintenant || (x.repetition === "jours_ouvres" && [0, 6].includes(d.getDay())));
      this.liste.push({ ...x, echeance: d.getTime() });
    }
    this.enregistrer();
    return e;
  }

  nommer(e) {
    if (e.type === "minuteur") return `minuteur${e.texte ? ` « ${e.texte} »` : ""}${e.duree ? ` de ${duree(e.duree)}` : ""}`;
    return `rappel « ${e.texte} »`;
  }

  decrire(e) {
    const reste = duree(e.echeance - Date.now());
    return `${e.id}. ${this.nommer(e)}, ${e.type === "minuteur" ? `il reste ${reste}` : `${quand(e.echeance)}, dans ${reste}`}${e.repetition ? `, ${REPETITIONS[e.repetition]}` : ""}`;
  }
}

module.exports = { Agenda, duree, quand, REPETITIONS };
