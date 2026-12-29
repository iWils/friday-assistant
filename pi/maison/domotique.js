// Parle à Home Assistant par son point d'accès officiel pour assistants (/api/mcp/assist).
// Home Assistant n'y montre que les appareils exposés à Assist : c'est lui qui fixe la limite.
const { simplifier } = require("./reglages");

const TYPES = {
  light: "lumière", scene: "scène", switch: "prise ou interrupteur", climate: "chauffage", cover: "volet",
  media_player: "télé ou enceinte", sensor: "capteur", binary_sensor: "détecteur", lock: "serrure", fan: "ventilateur",
  alarm_control_panel: "alarme", vacuum: "aspirateur", script: "script", input_boolean: "interrupteur virtuel",
};
const ETATS = {
  on: "allumé", off: "éteint", open: "ouvert", closed: "fermé", opening: "s'ouvre", closing: "se ferme", locked: "verrouillé", unlocked: "déverrouillé",
  playing: "en lecture", paused: "en pause", idle: "inactif", standby: "en veille", heat: "chauffe", auto: "automatique",
  unavailable: "injoignable", unknown: "inconnu", docked: "à sa base", cleaning: "nettoie", disarmed: "désarmée",
};
// Sans confirmation : ce qui ne coûte rien si le mot d'éveil s'est déclenché tout seul.
const LIBRES = ["light", "scene", "media_player", "climate", "fan"];
const CHAUFFAGE = [15, 24];

const ACTIONS = {
  allumer: { outil: "intent__HassTurnOn", types: ["light", "switch", "fan", "media_player", "input_boolean", "climate", "script", "scene"], dit: "allumer" },
  eteindre: { outil: "intent__HassTurnOff", types: ["light", "switch", "fan", "media_player", "input_boolean", "climate"], dit: "éteindre" },
  activer: { outil: "intent__HassTurnOn", types: ["scene", "script"], dit: "activer" },
  ouvrir: { outil: "intent__HassTurnOn", types: ["cover"], dit: "ouvrir" },
  fermer: { outil: "intent__HassTurnOff", types: ["cover"], dit: "fermer" },
  verrouiller: { outil: "intent__HassTurnOn", types: ["lock"], dit: "verrouiller" },
  deverrouiller: { outil: "intent__HassTurnOff", types: ["lock"], dit: "déverrouiller" },
  luminosite: { outil: "light__HassLightSet", types: ["light"], dit: "régler la luminosité de", valeur: (v) => ({ brightness: nombre(v, 0, 100) }) },
  couleur: { outil: "light__HassLightSet", types: ["light"], dit: "changer la couleur de", valeur: (v) => ({ color: texte(v) }) },
  temperature: { outil: "climate__HassClimateSetTemperature", types: ["climate"], dit: "régler la température de", sansDomaine: true, valeur: (v) => ({ temperature: nombre(v, ...CHAUFFAGE) }) },
  pause: { outil: "media_player__HassMediaPause", types: ["media_player"], dit: "mettre en pause" },
  lecture: { outil: "media_player__HassMediaUnpause", types: ["media_player"], dit: "relancer" },
  suivant: { outil: "media_player__HassMediaNext", types: ["media_player"], dit: "passer au suivant sur" },
  precedent: { outil: "media_player__HassMediaPrevious", types: ["media_player"], dit: "revenir au précédent sur" },
  volume: { outil: "media_player__HassSetVolume", types: ["media_player"], dit: "régler le volume de", valeur: (v) => ({ volume_level: nombre(v, 0, 100) }) },
};

const LIAISONS = new Set("le la les l un une du de des d au aux a en dans mon ma mes".split(" "));
const MOTS_TYPES = { light: /^(lumieres?|lampes?|eclairages?)$/, climate: /^(chauffages?|radiateurs?|thermostats?)$/, media_player: /^(tv|enceintes?|musique)$/, scene: /^(scenes?|ambiances?)$/ };

function nombre(v, min, max) {
  const n = Number(String(v ?? "").replace(",", ".").replace(/[^\d.-]/g, "") || NaN);
  if (!(n >= min && n <= max)) throw new Error(`il faut une valeur entre ${min} et ${max}`);
  return max === 100 ? Math.round(n) : n;
}
function texte(v) {
  if (!v) throw new Error("il manque la valeur");
  return String(v);
}

// Home Assistant répond en YAML très régulier : inutile d'ajouter une bibliothèque sur le Pi.
const scalaire = (v) => {
  const t = v.trim();
  if (t.startsWith("'")) return t.slice(1, -1).replace(/''/g, "'");
  if (t.startsWith('"')) { try { return JSON.parse(t); } catch { return t.slice(1, -1); } }
  return t;
};
function lireContexte(yaml) {
  const appareils = [];
  let courant, bloc, cle;
  for (const l of yaml.split("\n").slice(1)) {
    let m;
    if ((m = l.match(/^- (\w+): ?(.*)$/))) {
      appareils.push((courant = { attributes: {} }));
      bloc = courant; cle = m[1]; bloc[cle] = m[2];
    } else if (courant && (m = l.match(/^ {2}(\w+):(?: (.*))?$/))) {
      if (m[1] === "attributes") { bloc = courant.attributes; cle = null; } else { bloc = courant; cle = m[1]; bloc[cle] = m[2] || ""; }
    } else if (courant && bloc === courant.attributes && (m = l.match(/^ {4}(\w+):(?: (.*))?$/))) {
      cle = m[1]; bloc[cle] = m[2] || "";
    } else if (courant && cle && l.trim()) {
      bloc[cle] += ` ${l.trim()}`; // valeur longue, repliée sur plusieurs lignes
    }
  }
  return appareils.map((a) => ({
    nom: scalaire(a.names || ""),
    noms: scalaire(a.names || "").split(", "),
    type: scalaire(a.domain || ""),
    etat: scalaire(a.state || ""),
    pieces: scalaire(a.areas || "").split(", ").filter(Boolean),
    attributs: Object.fromEntries(Object.entries(a.attributes).map(([k, v]) => [k, scalaire(v)])),
  }));
}

class Domotique {
  constructor({ url, jeton, reglages, garde }) {
    this.url = String(url || "").replace(/\/+$/, "");
    this.jeton = jeton;
    this.reglages = reglages;
    this.garde = garde;
  }

  async appeler(outil, args, delai = 8000) {
    let r;
    try {
      r = await fetch(`${this.url}/api/mcp/assist`, {
        method: "POST",
        redirect: "error", // le jeton ne suit jamais une redirection
        headers: { Authorization: `Bearer ${this.jeton}`, Accept: "application/json", "Content-Type": "application/json" },
        body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/call", params: { name: outil, arguments: args } }),
        signal: AbortSignal.timeout(delai),
      });
    } catch (e) {
      throw new Error(e.name === "TimeoutError" ? "Home Assistant ne répond pas à temps ; l'action a pu partir quand même" : "Home Assistant est injoignable, sans doute parce que Friday n'est pas sur le réseau de la maison");
    }
    if (r.status === 401) throw new Error("Home Assistant refuse le jeton");
    if (r.status === 404) throw new Error("l'intégration « Model Context Protocol Server » manque dans Home Assistant");
    if (!r.ok) throw new Error(`Home Assistant a répondu ${r.status}`);
    const rep = await r.json();
    if (rep.error) throw new Error(rep.error.message);
    const contenu = rep.result.content.map((c) => c.text || "").join("\n");
    let j = null;
    try { j = JSON.parse(contenu); } catch { /* texte simple */ }
    if (rep.result.isError) throw Object.assign(new Error(j?.error || contenu), { reponse: true });
    if (j?.data?.failed?.length) throw new Error(`échec pour ${j.data.failed.map((f) => f.name).join(", ")}`);
    return j;
  }

  async appareils() {
    const j = await this.appeler("homeassistant__GetLiveContext", {});
    return lireContexte(j?.result || "").filter((a) => a.nom && a.type);
  }

  // interdit, libre, ou confirmer
  regle(a) {
    const { interdit, libre } = this.reglages.regles();
    const entier = ` ${simplifier(a.nom)} `;
    if (interdit.some((i) => entier.includes(` ${i} `))) return "interdit";
    if (LIBRES.includes(a.type) || a.noms.some((n) => libre.includes(simplifier(n)))) return "libre";
    return "confirmer";
  }

  decrire(a) {
    const t = a.attributs;
    const plus = [];
    if (a.type === "sensor") return `${a.nom} : ${ETATS[a.etat] || a.etat}${t.unit_of_measurement ? ` ${t.unit_of_measurement}` : ""}`;
    if (a.type === "scene") return `${a.nom} (scène)`;
    if (t.brightness_pct) plus.push(`luminosité ${t.brightness_pct} %`);
    if (t.current_temperature) plus.push(`il fait ${t.current_temperature} °C`);
    if (t.temperature) plus.push(`réglé sur ${t.temperature} °C`);
    if (t.current_position) plus.push(`ouvert à ${t.current_position} %`);
    if (t.media_title) plus.push(`« ${t.media_title} »${t.media_artist ? ` de ${t.media_artist}` : ""}`);
    if (t.volume_level) plus.push(`volume ${Math.round(Number(t.volume_level) * 100)} %`);
    return `${a.nom} (${TYPES[a.type] || a.type}) : ${[ETATS[a.etat] || a.etat, ...plus].join(", ")}`;
  }

  dansPiece(a, piece) {
    const p = simplifier(piece);
    return a.pieces.some((x) => simplifier(x) === p);
  }

  async etat({ piece, type, appareil }) {
    const tous = await this.appareils();
    if (piece && !tous.some((a) => this.dansPiece(a, piece))) return `Aucune pièce « ${piece} ». Pièces connues : ${this.pieces(tous).join(", ")}.`;
    let liste = tous.filter((a) => (!piece || this.dansPiece(a, piece)) && (!type || a.type === type));
    if (appareil) liste = this.chercher(liste, appareil, piece);
    if (!liste.length) return "Aucun appareil ne correspond parmi ceux que Home Assistant expose.";
    if (!piece && !type && !appareil) liste = liste.filter((a) => a.type !== "scene");
    const parPiece = new Map();
    for (const a of liste) {
      const p = a.pieces[0] || "Sans pièce";
      parPiece.set(p, [...(parPiece.get(p) || []), this.decrire(a)]);
    }
    const texte = [...parPiece].map(([p, l]) => `${p} : ${l.join(" ; ")}`).join("\n");
    return texte.length > 6000 ? `${texte.slice(0, 6000)}\n(liste coupée : précise une pièce ou un type)` : texte;
  }

  pieces(tous) {
    return [...new Set(tous.map((a) => a.pieces[0]).filter(Boolean))];
  }

  // Du plus précis au plus souple : nom exact, tous les mots, puis « la lumière du salon ».
  chercher(liste, nom, piece) {
    const trouver = (l, mots) => {
      if (!mots.length) return [];
      const n = mots.join(" ");
      const exacts = l.filter((a) => a.noms.some((x) => simplifier(x) === n) || simplifier(a.nom) === n);
      if (exacts.length) return exacts;
      return l.filter((a) => {
        const cible = ` ${simplifier(`${a.nom} ${a.pieces.join(" ")}`)} `;
        return mots.every((m) => cible.includes(` ${m} `));
      });
    };
    const bruts = simplifier(nom).split(" ").filter(Boolean);
    const utiles = bruts.filter((m) => !LIAISONS.has(m)).map((m) => (/^(teles?|televisions?|televiseurs?)$/.test(m) ? "tv" : m));
    const direct = trouver(liste, bruts);
    if (direct.length) return direct;
    if (piece) {
      const complet = [...utiles, ...simplifier(piece).split(" ")].join(" ");
      const exact = liste.filter((a) => simplifier(a.nom) === complet);
      if (exact.length) return exact;
    }
    const second = trouver(liste, utiles);
    if (second.length) return second;
    const type = Object.keys(MOTS_TYPES).find((t) => utiles.some((m) => MOTS_TYPES[t].test(m)));
    if (!type) return [];
    const reste = utiles.filter((m) => !MOTS_TYPES[type].test(m));
    const duType = liste.filter((a) => a.type === type);
    if (reste.length) return trouver(duType, reste);
    return piece ? trouver(duType, simplifier(piece).split(" ")) : duType;
  }

  arguments(action, a, valeur) {
    const args = { name: a.noms[0], ...valeur };
    if (a.pieces[0] && !action.sansDomaine) args.area = a.pieces[0];
    if (!action.sansDomaine) args.domain = [a.type];
    return args;
  }

  async piloter({ action: nomAction, appareil, piece, valeur }) {
    const action = ACTIONS[nomAction];
    if (!action) throw new Error(`action inconnue : ${nomAction}`);
    const reglage = action.valeur ? action.valeur(valeur) : {};
    const tous = await this.appareils();
    if (piece && !tous.some((a) => this.dansPiece(a, piece))) return `Rien n'est fait. Aucune pièce « ${piece} ». Pièces connues : ${this.pieces(tous).join(", ")}.`;
    const possibles = tous.filter((a) => action.types.includes(a.type) && (!piece || this.dansPiece(a, piece)));
    const lumieres = simplifier(appareil) === "toutes les lumieres";
    if (lumieres && !["allumer", "eteindre", "luminosite", "couleur"].includes(nomAction)) throw new Error("cette action ne vaut pas pour toutes les lumières");
    const cibles = lumieres ? possibles.filter((a) => a.type === "light" && this.regle(a) === "libre") : this.chercher(possibles, appareil, piece);
    if (!cibles.length) return `Rien n'est fait. Aucun appareil « ${appareil} » pour cette action. Possibles : ${possibles.slice(0, 40).map((a) => a.nom).join(", ") || "aucun"}.`;
    if (!lumieres && cibles.length > 1) return `Rien n'est fait. Plusieurs appareils correspondent, demande lequel : ${cibles.slice(0, 15).map((a) => `${a.nom} (${a.pieces[0] || "sans pièce"})`).join(", ")}.`;

    const executer = async () => {
      const rates = [];
      for (let i = 0; i < cibles.length; i += 5) {
        const lot = cibles.slice(i, i + 5);
        const res = await Promise.allSettled(lot.map((a) => this.appeler(action.outil, this.arguments(action, a, reglage))));
        res.forEach((r, k) => r.status === "rejected" && rates.push(`${lot[k].nom} (${r.reason.message})`));
      }
      if (rates.length === cibles.length) throw new Error(rates.slice(0, 3).join(" ; "));
      const fait = cibles.length === 1 ? cibles[0].nom : `${cibles.length - rates.length} lumières`;
      return `Fait : ${action.dit} ${fait}${valeur ? ` (${valeur})` : ""}.${rates.length ? ` Échecs : ${rates.join(" ; ")}.` : ""} Confirme en quelques mots.`;
    };
    if (lumieres) return executer();
    const [a] = cibles;
    const regle = this.regle(a);
    if (regle === "interdit") return `Rien n'est fait. L'utilisateur a interdit à Friday de toucher à « ${a.nom} ». Il peut le faire lui-même dans Home Assistant.`;
    if (regle === "libre") return executer();
    return this.garde.demander(`${action.dit} ${a.nom}${a.pieces[0] ? `, ${a.pieces[0]}` : ""}`, executer);
  }
}

module.exports = { Domotique, ACTIONS, TYPES, lireContexte };
