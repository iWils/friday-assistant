// Friday prend les devants : le point du matin, une alerte quand un service tombe ou que sa batterie baisse.
// Tout est composé sur le Pi. Claude n'intervient que si l'utilisateur demande le point ou change un réglage.
const fs = require("fs");
const os = require("os");
const path = require("path");
const { Reglages, minutes, jour } = require("./reglages");
const { Veille } = require("./veille");
const { Batterie } = require("./batterie");
const { composer } = require("./point");
const { brancher, dire } = require("./parole");

const RETARD_MAX = 180; // minutes : allumée plus tard, elle ne fait plus le point toute seule
const RECENT_MS = 15 * 60000;
const HORLOGE = "/run/systemd/timesync/synchronized";

module.exports = {
  name: "devants",
  displayName: "Point du matin et alertes",
  version: "1.0.0",
  type: "llm-tools",
  activate: (ctx) => {
    const reglages = new Reglages(ctx.env.DEVANTS_DOSSIER || path.join(os.homedir(), "friday-devants"));
    const options = ctx.env.DEVANTS_OPTIONS ? JSON.parse(ctx.env.DEVANTS_OPTIONS) : {}; // pour les essais
    const veille = new Veille(reglages, options);
    const batterie = new Batterie(reglages, options.batterie);
    const recents = []; // ce qu'elle vient d'annoncer, pour comprendre « lequel ? »

    if (ctx.env.DEVANTS_SANS_PAROLE !== "1") {
      const gain = Number(ctx.env.DEVANTS_GAIN ?? -16);
      const sortie = brancher();
      const battement = options.battement || 20000;
      const parler = async (phrase, emoji, patience) => {
        let dit = "";
        const ok = await dire(() => (dit = phrase()), { sortie, gain, emoji, patience });
        if (ok) recents.push({ texte: dit, date: Date.now() });
        return ok;
      };
      const faireLePoint = async (retard) => {
        const { texte, serveurs } = await composer(veille, { essais: 2, salut: retard > 15 ? "Bonjour. Le point du matin, avec un peu de retard." : "Bonjour.", ...options });
        const ok = await parler(() => texte, "☀️", 10 * 60000);
        if (ok && serveurs) veille.retenir(serveurs);
        return ok;
      };
      // Demandé par 12-devants.sh --ecouter, pour essayer sans attendre demain.
      const essai = async () => {
        const fichier = path.join(reglages.dossier, "ecouter");
        if (!fs.existsSync(fichier)) return;
        const quoi = fs.readFileSync(fichier, "utf8").trim();
        fs.unlinkSync(fichier);
        if (quoi === "alerte") await parler(() => "Ceci est un essai. Alerte. Grafana ne répond plus : connexion refusée, le service est arrêté. Je répète, c'est un essai, laisse Grafana tranquille.", "⚠️");
        else if (quoi === "batterie") await parler(() => `Ceci est un essai. ${batterie.etat ? `Ma batterie est à ${Math.round(batterie.etat.pct)} pour cent${batterie.etat.branche ? ", et je suis branchée" : ""}.` : "Je n'arrive pas à lire ma batterie."}`, "🪫");
        else await faireLePoint(0);
      };

      const relever = () => batterie.relever().catch((e) => console.error(`[devants] batterie : ${e.message}`));
      relever();
      setInterval(relever, options.releve || 60000);

      let prochain = 0;
      let occupe = false;
      const battre = async () => {
        if (occupe) return;
        occupe = true;
        try {
          const v = reglages.lire();
          const periode = options.periode || v.verifier * 60000;
          await essai();
          const pile = () => (reglages.silencieux() ? "" : batterie.phrase());
          if (pile() && (await parler(pile, "🪫"))) batterie.annoncer();
          const d = new Date();
          const h = reglages.heurePoint(d);
          const retard = h === null ? -1 : minutes(d) - h;
          if (retard >= 0 && retard < RETARD_MAX && reglages.etat.dernierPoint !== jour(d)) {
            if (await faireLePoint(retard)) reglages.garder({ dernierPoint: jour(d) });
            prochain = Date.now() + periode;
          } else if (reglages.silencieux(d)) {
            veille.nuit();
          } else if (v.alertes && !reglages.enPause() && Date.now() >= prochain) {
            prochain = Date.now() + (await veille.tour(periode));
            const phrase = () => (reglages.silencieux() ? "" : veille.phrase());
            if (phrase() && (await parler(phrase, "⚠️"))) veille.annoncer();
          }
        } catch (e) {
          console.error(`[devants] ${e.message}`);
          prochain = Math.max(prochain, Date.now() + 60000);
        } finally {
          occupe = false;
        }
      };
      // Le Pi n'a pas toujours l'heure au démarrage : on attend sa mise à l'heure, trois minutes au plus.
      const debut = Date.now();
      const attente = setInterval(() => {
        const age = Date.now() - debut;
        if (age < (options.depart ?? 45000) || (options.depart === undefined && !fs.existsSync(HORLOGE) && age < 180000 && age >= 0)) return;
        clearInterval(attente);
        setInterval(battre, battement);
      }, Math.min(5000, battement));
    }

    const f = {
      name: "point_du_jour",
      description: "",
      parameters: {
        type: "object",
        properties: {
          action: { type: "string", enum: ["faire", "regler", "pause_alertes", "reprendre_alertes"], description: "faire : donne le point maintenant. regler : change un réglage. pause_alertes : coupe un temps les alertes de panne, par exemple pendant une maintenance." },
          semaine: { type: "string", description: "regler : heure HH:MM du point du lundi au vendredi, ou « non »." },
          week_end: { type: "string", description: "regler : heure HH:MM du point le week-end, ou « non »." },
          silence: { type: "string", description: "regler : heure HH:MM à partir de laquelle elle ne parle plus d'elle-même." },
          batterie: { type: "string", description: "regler : pourcentage de sa batterie auquel elle demande à être branchée, de 11 à 50, ou « non »." },
          heures: { type: "number", description: "pause_alertes : durée en heures, 2 par défaut." },
        },
        required: ["action"],
      },
    };
    // Relue à chaque question : Friday connaît ses réglages et sa dernière annonce sans appeler d'outil.
    Object.defineProperty(f, "description", {
      enumerable: true,
      get: () => {
        reglages.lire();
        const vus = recents.filter((r) => Date.now() - r.date < RECENT_MS);
        return "Le point de l'utilisateur (météo, rappels du jour, serveurs), quand il le demande, et le réglage de ce que Friday annonce d'elle-même : point du matin, alertes de panne, alerte de sa batterie. " +
          `Réglages : ${reglages.decrire()}.` +
          (vus.length ? ` Tu viens d'annoncer : « ${vus.map((r) => r.texte).join(" ")} »` : "");
      },
    });
    const func = async (p = {}) => {
      try {
        if (p.action === "faire") {
          const { texte, serveurs } = await composer(veille, { salut: "", pause: 2000, essais: 1, ...options });
          if (serveurs) veille.retenir(serveurs);
          return `[success]${texte}\nRedis ce point presque tel quel, sans rien ajouter.`;
        }
        if (p.action === "regler") {
          const c = {};
          if (p.semaine) c.semaine = p.semaine;
          if (p.week_end) c["week-end"] = p.week_end;
          if (p.silence) c.silence = p.silence;
          if (p.batterie) c.batterie = p.batterie;
          if (!Object.keys(c).length) throw new Error("il manque ce qu'il faut régler");
          reglages.regler(c);
        } else if (p.action === "pause_alertes") {
          const h = Number(p.heures ?? 2);
          if (!(h > 0 && h <= 168)) throw new Error("la pause va jusqu'à une semaine");
          reglages.garder({ pauseJusque: Date.now() + h * 3600000 });
        } else if (p.action === "reprendre_alertes") {
          reglages.garder({ pauseJusque: 0 });
          if (!reglages.lire().alertes) reglages.regler({ alertes: "oui" });
        } else throw new Error("action inconnue");
        return `[success]C'est réglé : ${reglages.decrire()}. Confirme en une courte phrase.`;
      } catch (e) {
        console.error(`[devants] ${e.message}`);
        return `[error]Échec : ${e.message}. Dis-le simplement, sans prétendre que c'est fait.`;
      }
    };
    return { getTools: () => [{ type: "function", function: f, func }], reglages, veille };
  },
};
