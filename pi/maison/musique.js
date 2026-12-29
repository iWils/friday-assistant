// Cherche et lance de la musique sur une enceinte de Music Assistant, à travers Home Assistant.
// Seul un résultat de recherche peut être lancé, jamais une adresse Internet.
const { simplifier } = require("./reglages");

const GENRES = { playlist: "playlist", artiste: "artist", album: "album", titre: "track", radio: "radio" };
const NOMS = Object.fromEntries(Object.entries(GENRES).map(([nom, type]) => [type, nom]));
const LENT_MS = 20000; // Apple Music met parfois plusieurs secondes à répondre

class Musique {
  constructor(maison) {
    this.maison = maison;
  }

  // Home Assistant ne retient que les enceintes qui savent chercher, donc celles de Music Assistant.
  async chercher(recherche, nom) {
    const cible = nom ? { player_name: nom } : {};
    try {
      const j = await this.maison.appeler("media_player__search_media", { search_query: recherche, ...cible }, LENT_MS);
      return { cible, nom, resultats: j?.results || [] };
    } catch (e) {
      if (/No entities|single target|did not match any/i.test(e.message)) return null;
      if (/tool.*not found|unknown tool/i.test(e.message)) throw new Error("aucune enceinte de Music Assistant n'est exposée à Assist dans Home Assistant");
      throw e;
    }
  }

  async lancer({ recherche, genre, enceinte }) {
    if (!String(recherche || "").trim()) throw new Error("il manque ce qu'il faut chercher");
    const lecteurs = (await this.maison.appareils()).filter((a) => a.type === "media_player");
    const connues = () => lecteurs.map((a) => `${a.nom}${a.pieces[0] && simplifier(a.pieces[0]) !== simplifier(a.nom) ? ` (${a.pieces[0]})` : ""}`).join(", ") || "aucune";
    const vus = enceinte ? this.maison.chercher(lecteurs, enceinte) : [];
    const interdit = vus.find((a) => this.maison.regle(a) === "interdit");
    if (interdit) return `Rien n'est lancé. L'utilisateur a interdit à Friday de toucher à « ${interdit.nom} ».`;
    // Une télé peut porter le nom de la même pièce : on garde ce qui accepte la recherche.
    const noms = enceinte ? [...new Set(vus.map((a) => a.noms[0]))].slice(0, 5) : [undefined];
    const trouvees = (await Promise.all(noms.map((nom) => this.chercher(recherche, nom)))).filter(Boolean);
    if (trouvees.length > 1) return `Rien n'est lancé. Plusieurs enceintes possibles, demande laquelle : ${trouvees.map((t) => t.nom).join(", ")}.`;
    if (!trouvees.length) {
      return enceinte
        ? `Rien n'est lancé. Aucune enceinte de Music Assistant pour « ${enceinte} ». Lecteurs connus : ${connues()}.`
        : `Rien n'est lancé. Demande à l'utilisateur sur quelle enceinte. Lecteurs connus : ${connues()}.`;
    }
    const [{ cible, nom, resultats }] = trouvees;
    const jouables = resultats.filter((r) => r.can_play);
    const voulu = GENRES[genre];
    const duGenre = jouables.filter((r) => r.media_content_type === voulu);
    const [choix, ...autres] = duGenre.length ? duGenre : jouables.filter((r) => NOMS[r.media_content_type]);
    if (!choix) return `Rien n'est lancé. Aucun résultat pour « ${recherche} ».`;
    await this.maison.appeler("media_player__play_media", { media_content_id: choix.media_content_id, media_content_type: choix.media_content_type, ...cible }, LENT_MS);
    const suite = autres.slice(0, 3).map((r) => r.title).join(" ; ");
    return `Lancé : ${NOMS[choix.media_content_type]} « ${choix.title} »${nom ? `, sur ${nom}` : ""}.${suite ? ` Autres résultats, si l'utilisateur veut autre chose : ${suite}.` : ""} Confirme en quelques mots.`;
  }
}

module.exports = { Musique, GENRES };
