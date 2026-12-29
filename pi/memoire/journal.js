// Journal des conversations : une ligne JSON par message dans conversations.jsonl.
// Le chatbot écrit déjà la conversation en cours dans data/chat_history, mais l'écrase à la
// suivante. Ce module en recopie les nouveaux messages et les garde 90 jours.
const fs = require("fs");
const path = require("path");
const { lire, ecrire, jourLocal, motsUtiles, note } = require("./fichiers");

const JOURS_GARDES = 90;
const MAX_REPONSE = 4000; // caractères renvoyés à Claude par recherche

class Journal {
  constructor(dossier, historique) {
    this.fichier = path.join(dossier, "conversations.jsonl");
    this.historique = historique;
    this.dernier = null; // dernier message recopié
    this.attente = null;
  }

  messages() {
    return lire(this.fichier).split("\n").filter(Boolean).flatMap((l) => {
      try {
        return [JSON.parse(l)];
      } catch {
        return []; // ligne abîmée : ignorée
      }
    });
  }

  enregistrer(messages) {
    ecrire(this.fichier, messages.map((m) => JSON.stringify(m) + "\n").join(""));
  }

  suivre() {
    const limite = jourLocal(new Date(Date.now() - JOURS_GARDES * 86400000));
    const tous = this.messages();
    const gardes = tous.filter((m) => m.date.slice(0, 10) >= limite);
    if (gardes.length < tous.length) this.enregistrer(gardes);
    try {
      fs.mkdirSync(this.historique, { recursive: true });
      fs.watch(this.historique, (_, nom) => {
        if (!nom?.endsWith(".json")) return;
        clearTimeout(this.attente);
        this.attente = setTimeout(() => this.recopier(path.join(this.historique, nom)), 300);
        this.attente.unref();
      }).on("error", (e) => console.error(`[memoire] suivi arrêté : ${e.message}`)).unref();
    } catch (e) {
      console.error(`[memoire] conversations non suivies : ${e.message}`);
    }
  }

  recopier(source) {
    try {
      const contenu = lire(source);
      if (!contenu) return;
      const cle = (m) => `${m.role}:${m.content}`;
      const paroles = JSON.parse(contenu).filter((m) => (m.role === "user" || m.role === "assistant") && typeof m.content === "string" && m.content.trim());
      if (!paroles.length) return;
      const nouveaux = paroles.slice(this.dernier ? paroles.map(cle).lastIndexOf(this.dernier) + 1 : 0);
      this.dernier = cle(paroles[paroles.length - 1]);
      if (!nouveaux.length) return;
      const d = new Date();
      const date = `${jourLocal(d)} ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
      fs.mkdirSync(path.dirname(this.fichier), { recursive: true, mode: 0o700 });
      fs.appendFileSync(this.fichier, nouveaux.map((m) => JSON.stringify({ date, qui: m.role === "user" ? "Utilisateur" : "Friday", texte: m.content.trim() }) + "\n").join(""), { mode: 0o600 });
    } catch (e) {
      // Fichier lu pendant son écriture : la prochaine modification rattrapera.
      console.error(`[memoire] conversation non recopiée : ${e.message}`);
    }
  }

  chercher(mots, jour) {
    const tous = this.messages();
    const utiles = motsUtiles(mots || "");
    const retenus = new Map();
    const notes = tous
      .map((m, i) => ({ i, n: jour && !m.date.startsWith(jour) ? 0 : utiles.length ? note(utiles, m.texte) : 1 }))
      .filter((x) => x.n)
      .sort((a, b) => b.n - a.n || b.i - a.i);
    let taille = 0;
    for (const { i } of notes) {
      // Avec chaque message trouvé, la question ou la réponse qui va avec.
      for (const j of tous[i].qui === "Utilisateur" ? [i, i + 1] : [i - 1, i]) {
        if (!tous[j] || retenus.has(j)) continue;
        const ligne = `${tous[j].date} ${tous[j].qui} : ${tous[j].texte.slice(0, 500)}`;
        if ((taille += ligne.length) > MAX_REPONSE) return this.ranger(retenus);
        retenus.set(j, ligne);
      }
    }
    return this.ranger(retenus);
  }

  ranger(retenus) {
    return [...retenus].sort((a, b) => a[0] - b[0]).map(([, l]) => l);
  }

  effacer(quand) {
    const tout = /^tout/i.test(quand);
    if (!tout && !/^\d{4}-\d{2}-\d{2}$/.test(quand)) throw new Error("jour attendu au format AAAA-MM-JJ, ou « tout »");
    const tous = this.messages();
    const gardes = tout ? [] : tous.filter((m) => !m.date.startsWith(quand));
    this.enregistrer(gardes);
    // Copies du chatbot : une par démarrage, réécrite tant que la conversation en cours dure.
    for (const nom of fs.readdirSync(this.historique)) {
      const f = path.join(this.historique, nom);
      if (nom.endsWith(".json") && (tout || jourLocal(fs.statSync(f).mtime) === quand)) fs.rmSync(f);
    }
    return `${tous.length - gardes.length} message(s) de conversation effacé(s).`;
  }
}

module.exports = { Journal };
