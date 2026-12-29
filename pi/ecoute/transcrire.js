// Envoie la phrase à Parakeet, sur ton VPS. Rien ne part ailleurs : si le VPS ne répond pas,
// secours.js prend le relais sur le Pi.
const fs = require("fs");
const https = require("https");
const os = require("os");
const path = require("path");

const REGLAGES = process.env.ECOUTE_VPS || path.join(os.homedir(), "voix", "vps.env"); // les mêmes que pour la voix Sarah
const DELAI_CONNEXION = 4000;
const DELAI = 6000; // plus une seconde par tranche de 4 s de son, pour une connexion lente
const ligne = new https.Agent({ keepAlive: true, maxSockets: 2 }); // évite une négociation HTTPS par phrase

function acces() {
  let t = "";
  try { t = fs.readFileSync(REGLAGES, "utf8"); } catch {}
  const lire = (c) => t.match(new RegExp(`^${c}=(.*)$`, "m"))?.[1].trim();
  const url = lire("VPS_URL"), jeton = lire("VPS_JETON");
  if (!url?.startsWith("https://") || !jeton) throw new Error(`adresse ou jeton absent de ${REGLAGES}`);
  return { url: `${url}/ecoute`, jeton };
}

function appeler(son) {
  return new Promise((ok, non) => {
    const { url, jeton } = acces();
    const r = https.request(url, {
      agent: ligne,
      method: son ? "POST" : "GET",
      headers: { Authorization: `Bearer ${jeton}`, ...(son && { "Content-Type": "audio/wav", "Content-Length": son.length }) },
    });
    const connexion = setTimeout(() => r.destroy(new Error("pas de connexion")), DELAI_CONNEXION);
    const total = setTimeout(() => r.destroy(new Error("pas de réponse à temps")), DELAI + (son?.length || 0) / 128);
    const finir = (suite, x) => { clearTimeout(connexion); clearTimeout(total); suite(x); };
    r.on("socket", (s) => (s.connecting ? s.once("secureConnect", () => clearTimeout(connexion)) : clearTimeout(connexion)));
    r.on("error", (e) => finir(non, e));
    r.on("response", (rep) => {
      const morceaux = [];
      rep.on("data", (d) => morceaux.push(d));
      rep.on("error", (e) => finir(non, e));
      rep.on("end", () => {
        if (rep.statusCode === 200) return finir(ok, Buffer.concat(morceaux).toString());
        const sens = { 401: " (jeton refusé)", 404: " (écoute absente du VPS)" }[rep.statusCode] || "";
        finir(non, Object.assign(new Error(`réponse ${rep.statusCode}${sens}`), { refus: rep.statusCode < 500 }));
      });
    });
    r.end(son);
  });
}

// Pendant que tu parles, on ouvre la connexion : elle est prête quand la phrase se termine.
const preparer = () => appeler().catch(() => {});

async function demander(son) {
  const debut = Date.now();
  let rep;
  try {
    rep = await appeler(son);
  } catch (e) {
    if (e.refus || Date.now() - debut > 2000) throw e;
    rep = await appeler(son); // une coupure brève mérite un second essai
  }
  const { texte } = JSON.parse(rep);
  if (typeof texte !== "string") throw new Error("réponse illisible");
  return texte.trim();
}

// Lignes « ce qu'elle entend = ce qu'il faut écrire ».
function corrections(fichier) {
  try {
    return fs.readFileSync(fichier, "utf8").split("\n").filter((l) => !l.startsWith("#") && l.includes("="))
      .map((l) => { const i = l.indexOf("="); return [l.slice(0, i).trim(), l.slice(i + 1).trim()]; }).filter(([a]) => a);
  } catch {
    return [];
  }
}

function corriger(texte, liste) {
  for (const [entendu, ecrit] of liste) {
    const motif = entendu.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/\s+/g, "\\s+");
    texte = texte.replace(new RegExp(`(?<![\\p{L}\\p{N}])${motif}(?![\\p{L}\\p{N}])`, "giu"), () => ecrit);
  }
  return texte;
}

// Un mot très court est parfois pris pour du russe ou de l'anglais.
const CYRILLIQUE = Object.fromEntries([..."абвгдеёзийклмнопрстуфыэ"].map((c, i) => [c, [..."abvgdeeziyklmnoprstufye"][i]]));
const SEULS = [[/^(?:o[iy]|u[iy]|we|fui|oj)$/i, "Oui."], [/^(?:s?top)$/i, "Stop."]];
const APPEL = "fr(?:i|a[iïy]|e[ey]?|é)\\s?d+(?:a[iy]|e[iy]|[éèeyi])";

// « Hey Friday, quelle heure est-il ? » devient « quelle heure est-il ? ». Un appel seul devient vide :
// Friday continue alors d'écouter. « Merci, Friday » perd sa virgule pour terminer la discussion.
function nettoyer(texte) {
  if (/[а-яё]/i.test(texte)) texte = texte.toLowerCase().replace(/[а-яё]/g, (c) => CYRILLIQUE[c] ?? "");
  const nu = texte.replace(/^[^\p{L}]+|[^\p{L}]+$/gu, "");
  for (const [motif, mot] of SEULS) if (motif.test(nu)) return mot;
  if (/^(?:every day|a free day|[ae][iy]?frid?a?y?)$/i.test(nu)) return "";
  return texte
    .replace(/^[\s"«»]*(?:e[iy]?f+r[eéi]+y?\s?d(?:é|a[iy]|e[iyï]?)|fr[eé]+day)(?!\p{L})[\s,;:!?.…-]*/iu, "") // façon Kroko
    .replace(new RegExp(`^[\\s"«»]*(?:(?:h?[eéè]+[yhi]?|et|ok|allez|ah?|hi)[\\s,!.]*(?:${APPEL}|(?<=e[yi]f?\\s)day)(?!\\p{L})[\\s,;:!?.…-]*|friday(?:[\\s"»]*$|[\\s]*[,;:!?.…-]+\\s*))`, "iu"), "")
    .replace(new RegExp(`\\bmerci,?\\s+${APPEL}(?!\\p{L})`, "iu"), "Merci Friday")
    .trim();
}

async function transcrire(son, fichierCorrections) {
  const debut = Date.now();
  const texte = await demander(son);
  console.log(`[ecoute] parakeet : ${((Date.now() - debut) / 1000).toFixed(1)} s`);
  return finir(texte, fichierCorrections);
}

const finir = (texte, fichierCorrections) => corriger(nettoyer(texte), corrections(fichierCorrections));

module.exports = { transcrire, finir, appeler, preparer, nettoyer, corriger, corrections };
