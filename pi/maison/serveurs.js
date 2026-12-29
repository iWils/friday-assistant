// Vérifie que les services de serveurs.txt répondent. Lecture seule : une simple connexion, sans identifiant.
const dns = require("dns");
const net = require("net");
const http = require("http");
const https = require("https");

const DELAI_MS = 5000;
const CERTIFICAT_JOURS = 14;
const prive = (h) => /^(10\.|127\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.)/.test(h) || /\.(local|lan|home|internal|home\.arpa)$/i.test(h) || !h.includes(".");

// Hors de chez toi, le DNS du moment ne connaît pas les noms de la maison (grafana.exemple.lan).
// Ces noms-là sont demandés au DNS de la maison, à travers le VPN ; les autres, d'abord au DNS habituel.
const nomPrive = (h) => /\.(lan|home|internal|home\.arpa)$/i.test(h);
async function resoudre(hote, serveursDns = []) {
  if (net.isIP(hote)) return hote;
  const habituel = async () => (await dns.promises.lookup(hote)).address;
  const maison = async () => {
    if (!serveursDns.length) throw Object.assign(new Error("nom introuvable"), { code: "ENOTFOUND" });
    const r = new dns.promises.Resolver({ timeout: 2000, tries: 1 });
    r.setServers(serveursDns);
    return (await r.resolve4(hote))[0];
  };
  const [premier, second] = nomPrive(hote) ? [maison, habituel] : [habituel, maison];
  return premier().catch(() => second());
}

async function page(adresse, attendu, serveursDns) {
  let u = new URL(adresse);
  const ip = await resoudre(u.hostname.replace(/^\[|\]$/g, ""), serveursDns).catch((e) => e);
  if (ip instanceof Error) return { ok: false, detail: expliquer(ip), notes: [] };
  // Un nom comme grafana.exemple.fr peut mener chez soi : c'est l'adresse obtenue qui compte.
  const chezSoi = { ip, prive: prive(u.hostname) || prive(ip) };
  let r = await demanderPage(u, chezSoi);
  // Un proxy renvoie de http vers https même quand le site est arrêté : on suit, sur le même site.
  for (let i = 0; i < 3 && r.vers; i++) {
    const suite = URL.canParse(r.vers, u) ? new URL(r.vers, u) : null;
    if (!suite || suite.hostname !== u.hostname || !/^https?:$/.test(suite.protocol)) break;
    u = suite;
    r = await demanderPage(u, chezSoi);
  }
  if (attendu && r.code) {
    const ok = r.code === attendu;
    return { ...r, ok, detail: ok ? "" : `code ${r.code} au lieu de ${attendu}` };
  }
  if (r.code === 404 && !net.isIP(u.hostname) && u.hostname.includes(".")) {
    // Conteneur arrêté : Traefik oublie le site et répond comme pour n'importe quel nom inconnu.
    const inconnu = await demanderPage(u, chezSoi, "friday-site-inconnu.invalid");
    if (inconnu.code === 404 && inconnu.corps === r.corps) return { ...r, ok: false, detail: "le proxy ne connaît plus ce site, il est sans doute arrêté (404)" };
  }
  return r;
}

const demanderPage = (u, { ip, prive: chezSoi }, hote) => new Promise((fin) => {
  const debut = Date.now();
  const securise = u.protocol === "https:";
  const headers = { "User-Agent": "friday", ...(hote && { Host: hote }) };
  // Chez soi, les certificats faits maison sont normaux ; sur Internet, un certificat invalide est une panne.
  const lookup = (_, o, suite) => (o.all ? suite(null, [{ address: ip, family: net.isIP(ip) }]) : suite(null, ip, net.isIP(ip)));
  const options = { lookup, rejectUnauthorized: !chezSoi, agent: false, headers, ...(securise && !net.isIP(u.hostname) && { servername: u.hostname }) };
  const req = (securise ? https : http).get(u, options, (r) => {
    const ms = Date.now() - debut;
    const notes = [];
    if (securise && !chezSoi) {
      const jours = Math.floor((new Date(r.socket.getPeerCertificate().valid_to) - Date.now()) / 86400000);
      if (jours <= CERTIFICAT_JOURS) notes.push(`certificat à renouveler, il expire dans ${jours} jours`);
    }
    let corps = "";
    r.setEncoding("utf8");
    const conclure = () => {
      clearTimeout(garde);
      req.destroy();
      const ok = r.statusCode < 500;
      fin({ ok, code: r.statusCode, corps, detail: ok ? "" : `erreur ${r.statusCode}`, ms, notes, titre: (corps.match(/<title[^>]*>([^<]{1,80})/i)?.[1] || "").trim(), vers: r.headers.location });
    };
    r.on("data", (d) => { corps += d; if (corps.length > 20000) conclure(); });
    r.on("end", conclure);
    r.on("error", conclure);
  });
  const garde = setTimeout(() => req.destroy(new Error("pas de réponse")), DELAI_MS);
  req.on("error", (e) => { clearTimeout(garde); fin({ ok: false, detail: expliquer(e), notes: [] }); });
});

const port = (hote, numero, delai = DELAI_MS) => new Promise((fin) => {
  const debut = Date.now();
  const s = net.connect({ host: hote, port: numero });
  const finir = (r) => { clearTimeout(garde); s.destroy(); fin(r); };
  const garde = setTimeout(() => finir({ ok: false, detail: "pas de réponse", notes: [] }), delai);
  s.on("connect", () => finir({ ok: true, ms: Date.now() - debut, notes: [] }));
  s.on("error", (e) => finir({ ok: false, detail: expliquer(e), notes: [] }));
});

const expliquer = (e) => ({ ECONNREFUSED: "connexion refusée, le service est arrêté", ENOTFOUND: "nom introuvable", ENODATA: "nom introuvable", EAI_AGAIN: "le DNS ne répond pas", ETIMEOUT: "le DNS ne répond pas", EHOSTUNREACH: "machine injoignable", ENETUNREACH: "réseau injoignable", CERT_HAS_EXPIRED: "certificat expiré" }[e.code] || e.message);

async function verifier({ adresse, attendu, dns: serveursDns }) {
  if (/^https?:\/\//i.test(adresse)) return page(adresse, attendu, serveursDns);
  const m = adresse.replace(/^tcp:\/\//i, "").match(/^([^:/\s]+):(\d+)$/);
  if (!m) return { ok: false, detail: "adresse incomprise dans serveurs.txt", notes: [] };
  const ip = await resoudre(m[1], serveursDns).catch((e) => e);
  return ip instanceof Error ? { ok: false, detail: expliquer(ip), notes: [] } : port(ip, Number(m[2]));
}

async function etatServeurs(serveurs) {
  const resultats = new Array(serveurs.length);
  let i = 0;
  const suivant = async () => {
    while (i < serveurs.length) {
      const n = i++;
      resultats[n] = { ...serveurs[n], ...(await verifier(serveurs[n]).catch((e) => ({ ok: false, detail: e.message, notes: [] }))) };
    }
  };
  await Promise.all(Array.from({ length: 10 }, suivant));
  return resultats;
}

module.exports = { etatServeurs, port, page, prive, resoudre };
