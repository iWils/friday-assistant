// Actualité (franceinfo, Google Actualités), recherche (DuckDuckGo) et lecture de pages.
const dns = require("dns/promises");
const net = require("net");
const { dateDuJour, heureCourte } = require("./heure");
const demander = require("./reseau");

const TAILLE_MAX = 1_500_000; // octets lus par page, pour ménager la mémoire du Pi
const TEXTE_MAX = 6000; // caractères transmis à Claude
const ENTETES = {
  "User-Agent": "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36",
  "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.5",
};

// Friday ne visite que des sites publics : jamais la box ni les appareils de la maison.
const PRIVEES = new net.BlockList();
for (const [ip, bits] of [["0.0.0.0", 8], ["10.0.0.0", 8], ["100.64.0.0", 10], ["127.0.0.0", 8], ["169.254.0.0", 16],
  ["172.16.0.0", 12], ["192.0.0.0", 24], ["192.168.0.0", 16], ["198.18.0.0", 15], ["224.0.0.0", 3]]) PRIVEES.addSubnet(ip, bits, "ipv4");
for (const [ip, bits] of [["::", 127], ["64:ff9b::", 96], ["fc00::", 7], ["fe80::", 10], ["ff00::", 8]]) PRIVEES.addSubnet(ip, bits, "ipv6");

async function verifierPublique(url) {
  if (!/^https?:$/.test(url.protocol)) throw new Error("adresse non prise en charge");
  const ips = await dns.lookup(url.hostname.replace(/^\[|\]$/g, ""), { all: true });
  if (ips.some((ip) => PRIVEES.check(ip.address, `ipv${ip.family}`))) throw new Error("adresse privée refusée");
}

async function telecharger(adresse, publiqueSeulement = false) {
  let url = new URL(adresse);
  let r;
  for (let saut = 0; ; saut++) {
    if (publiqueSeulement) await verifierPublique(url);
    r = await demander(url, { headers: ENTETES, redirect: "manual" });
    const suite = r.status >= 300 && r.status < 400 && r.headers.get("location");
    if (!suite) break;
    if (saut === 5) throw new Error("trop de redirections");
    await r.body?.cancel();
    url = new URL(suite, url);
  }
  if (!r.ok) throw new Error(`${url.hostname} a répondu ${r.status}`);
  const type = r.headers.get("content-type") || "";
  if (type && !/html|xml|text|json/i.test(type)) throw new Error("ce n'est pas une page de texte");
  const morceaux = [];
  let taille = 0;
  for await (const m of r.body) {
    morceaux.push(m);
    if ((taille += m.length) >= TAILLE_MAX) break;
  }
  const octets = Buffer.concat(morceaux);
  const jeu = (type.match(/charset=["']?([\w-]+)/i) || octets.toString("latin1", 0, 2048).match(/charset=["']?([\w-]+)/i) || [])[1];
  let decodeur;
  try { decodeur = new TextDecoder(jeu || "utf-8"); } catch { decodeur = new TextDecoder(); }
  return { url, statut: r.status, contenu: decodeur.decode(octets) };
}

const ENTITES = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: " ", rsquo: "’", lsquo: "‘", laquo: "«", raquo: "»",
  hellip: "…", ndash: "–", mdash: "—", euro: "€", eacute: "é", egrave: "è", ecirc: "ê", agrave: "à", acirc: "â", ccedil: "ç",
  ocirc: "ô", icirc: "î", iuml: "ï", ugrave: "ù", ucirc: "û", oelig: "œ", Eacute: "É", Agrave: "À", deg: "°" };
const decoder = (s) => s.replace(/&(?:#x([\da-f]+)|#(\d+)|(\w+));/gi, (tout, hexa, deci, nom) => {
  if (nom) return ENTITES[nom] ?? tout;
  const code = parseInt(hexa || deci, hexa ? 16 : 10);
  return code <= 0x10ffff ? String.fromCodePoint(code) : tout;
});
const texteSeul = (html) => decoder(html.replace(/<\/?(?:a|b|i|em|strong|span|sup|sub)\b[^>]*>/gi, "").replace(/<[^>]+>/g, " ")).replace(/\s+/g, " ").trim();
const couper = (s, max) => (s.length > max ? `${s.slice(0, max).trim()}…` : s);

function lireFlux(xml, max) {
  const balise = (bloc, nom) => {
    const brut = (bloc.match(new RegExp(`<${nom}[^>]*>([\\s\\S]*?)</${nom}>`, "i")) || [])[1] || "";
    const cdata = brut.match(/^\s*<!\[CDATA\[([\s\S]*?)\]\]>/);
    return texteSeul(cdata ? cdata[1] : decoder(brut));
  };
  return [...xml.matchAll(/<item[\s>][\s\S]*?<\/item>/gi)]
    .map(([bloc]) => ({ titre: balise(bloc, "title"), resume: balise(bloc, "description"), source: balise(bloc, "source"), date: new Date(balise(bloc, "pubDate")) }))
    .filter((a) => a.titre)
    .slice(0, max)
    .map((a) => {
      const quand = isNaN(a.date) ? "" : ` (${dateDuJour(a.date)}, ${heureCourte(a.date)})`;
      // Google Actualités répète le titre dans le résumé.
      const resume = a.resume && !a.source ? ` : ${couper(a.resume, 300)}` : "";
      return `- ${a.titre}${quand}${resume}`;
    });
}

async function googleActualites(sujet) {
  const base = sujet ? `https://news.google.com/rss/search?q=${encodeURIComponent(sujet)}&` : "https://news.google.com/rss?";
  const { contenu } = await telecharger(`${base}hl=fr&gl=FR&ceid=FR:fr`);
  return lireFlux(contenu, 8);
}

async function actualites({ rubrique = "titres", sujet }) {
  if (sujet) {
    const articles = await googleActualites(sujet);
    return articles.length ? `Presse, sur « ${sujet} » :\n${articles.join("\n")}` : `Aucun article trouvé sur « ${sujet} ».`;
  }
  if (!/^[a-z]+$/.test(rubrique)) throw new Error("rubrique inconnue");
  try {
    const { contenu } = await telecharger(`https://www.franceinfo.fr/${rubrique}.rss`);
    const articles = lireFlux(contenu, 8);
    if (!articles.length) throw new Error("flux vide");
    return `franceinfo, rubrique ${rubrique} :\n${articles.join("\n")}`;
  } catch (e) {
    console.warn(`[infos-direct] franceinfo indisponible (${e.message}), passage à Google Actualités`);
    const articles = await googleActualites(rubrique === "titres" ? "" : rubrique);
    if (!articles.length) throw new Error("aucun titre reçu");
    return `Google Actualités :\n${articles.join("\n")}`;
  }
}

function lireDuckDuckGo(html) {
  return html.split(/<a\b(?=[^>]*\bresult__a\b)/i).slice(1).map((bloc) => {
    const [, lien = "", titre = ""] = bloc.match(/^[^>]*\bhref="([^"]*)"[^>]*>([\s\S]*?)<\/a>/i) || [];
    const [, extrait = ""] = bloc.match(/\bresult__snippet\b[^>]*>([\s\S]*?)<\/(?:a|div|td)>/i) || [];
    let url;
    try { url = new URL(decoder(lien), "https://duckduckgo.com"); } catch { return null; }
    const cible = url.hostname.endsWith("duckduckgo.com") ? url.searchParams.get("uddg") : url.href;
    // Les publicités passent par duckduckgo.com/y.js.
    if (!cible || /duckduckgo\.com\/y\.js/.test(cible)) return null;
    return `- ${texteSeul(titre)}\n  ${couper(texteSeul(extrait), 400)}\n  ${cible}`;
  }).filter(Boolean).slice(0, 6);
}

async function recherche(mots) {
  if (!mots?.trim()) throw new Error("rien à chercher");
  let raison;
  try {
    const { contenu, statut } = await telecharger(`https://html.duckduckgo.com/html/?kl=fr-fr&q=${encodeURIComponent(mots)}`);
    const resultats = lireDuckDuckGo(contenu);
    if (resultats.length) return `Résultats pour « ${mots} » :\n${resultats.join("\n")}`;
    if (statut === 200 && /no-results|No results/i.test(contenu)) return `Aucun résultat pour « ${mots} ».`;
    raison = `pas de résultat lisible, code ${statut}`;
  } catch (e) {
    raison = e.message;
  }
  console.warn(`[infos-direct] DuckDuckGo indisponible (${raison}), passage à Google Actualités`);
  const articles = await googleActualites(mots);
  if (!articles.length) throw new Error(`DuckDuckGo : ${raison}`);
  return `Recherche générale indisponible. Titres de presse pour « ${mots} » :\n${articles.join("\n")}`;
}

async function lirePage(adresse) {
  const { contenu } = await telecharger(/^https?:\/\//i.test(adresse) ? adresse : `https://${adresse}`, true);
  const titre = texteSeul((contenu.match(/<title[^>]*>([\s\S]*?)<\/title>/i) || [])[1] || "");
  const corps = contenu.replace(/<(script|style|noscript|svg|nav|header|footer|aside|form|template)\b[\s\S]*?<\/\1>|<!--[\s\S]*?-->/gi, " ");
  const enTexte = (html = "") => html.split(/<\/?(?:p|div|li|h[1-6]|tr|br|section|ul|ol|table)\b[^>]*>/i).map(texteSeul).filter(Boolean).join("\n");
  // L'article seul s'il existe, sinon la partie principale, sinon toute la page.
  const zones = ["article", "main"].map((b) => (corps.match(new RegExp(`<${b}\\b[\\s\\S]*</${b}>`, "i")) || [])[0]);
  const texte = zones.map(enTexte).find((t) => t.length > 500) || enTexte(corps);
  return texte ? `${titre}\n${couper(texte, TEXTE_MAX)}` : "Page vide ou illisible sans navigateur.";
}

module.exports = { actualites, recherche, lirePage, lireFlux, lireDuckDuckGo };
