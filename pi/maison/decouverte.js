// Cherche les services sur le réseau de la maison (lancé à la main par maison.sh --decouvrir).
const fs = require("fs");
const dns = require("dns").promises;
const readline = require("readline");
const { port, page, prive } = require("./serveurs");

const PORTS = {
  22: "SSH", 80: "", 443: "", 1883: "MQTT", 3000: "Grafana ou autre", 3001: "Uptime Kuma ou autre", 3493: "Onduleur (NUT)", 5000: "", 5001: "",
  5678: "n8n", 6443: "Kubernetes", 8006: "Proxmox", 8080: "", 8123: "Home Assistant", 8443: "", 9000: "Portainer ou autre", 9090: "Prometheus ou Cockpit",
  9100: "Node exporter", 9443: "Portainer", 32400: "Plex",
};
const HTTPS = [443, 5001, 6443, 8006, 8443, 9443];
const SANS_PAGE = [22, 1883, 3493];

const adresses = (reseau) => {
  const m = reseau.match(/^(\d+)\.(\d+)\.(\d+)\.(\d+)\/(\d+)$/);
  const o = m && m.slice(1, 5).map(Number);
  if (!m || o.some((x) => x > 255) || m[5] < 22 || m[5] > 30 || !prive(o.join("."))) throw new Error(`« ${reseau} » : donne un réseau privé de /22 à /30, par exemple 192.168.1.0/24`);
  const taille = 2 ** (32 - m[5]);
  const base = o.reduce((a, x) => a * 256 + x, 0);
  const debut = base - (base % taille);
  return Array.from({ length: taille - 2 }, (_, i) => [24, 16, 8, 0].map((s) => ((debut + 1 + i) >>> s) & 255).join("."));
};

// Si le tableau de bord de Traefik est ouvert, il connaît le nom de tous les sites qu'il sert.
async function sitesTraefik(adresse) {
  try {
    const r = await fetch(`${adresse}/api/http/routers?per_page=200`, { signal: AbortSignal.timeout(5000) });
    const routes = r.ok ? await r.json() : [];
    if (!Array.isArray(routes)) return [];
    const sites = new Map();
    for (const { rule, tls, status } of routes) {
      if (status === "disabled") continue;
      for (const [, liste] of String(rule).matchAll(/(?<![!\w])Host\(([^)]*)\)/g)) {
        for (const [, h] of liste.matchAll(/[`"]([a-z0-9.-]+)[`"]/gi)) if (tls || !sites.has(h)) sites.set(h, tls ? "https" : "http");
      }
    }
    return [...sites].map(([h, p]) => ({ hote: h, port: 0, machine: "Traefik", nom: h, adresse: `${p}://${h}` }));
  } catch {
    return []; // ce n'est pas Traefik, ou son API est fermée
  }
}

async function parLots(taches, n, action) {
  let i = 0;
  await Promise.all(Array.from({ length: n }, async () => { while (i < taches.length) await action(taches[i++]); }));
}

(async () => {
  const [fichier, ...reseaux] = process.argv.slice(2);
  const hotes = reseaux.flatMap(adresses);
  console.log(`Recherche sur ${reseaux.join(", ")}...`);
  const trouves = [];
  await parLots(hotes.flatMap((h) => Object.keys(PORTS).map((p) => [h, Number(p)])), 100, async ([h, p]) => {
    if ((await port(h, p, 700)).ok) trouves.push({ hote: h, port: p });
  });
  await parLots(trouves, 10, async (t) => {
    t.machine = await Promise.race([dns.reverse(t.hote).then((n) => n[0].split(".")[0]), new Promise((f) => setTimeout(f, 1500))]).catch(() => null) || t.hote;
    t.adresse = SANS_PAGE.includes(t.port) ? `${t.hote}:${t.port}` : `${HTTPS.includes(t.port) ? "https" : "http"}://${t.hote}:${t.port}`;
    if ([80, 8080, 9000].includes(t.port)) t.sites = await sitesTraefik(t.adresse);
    const connu = PORTS[t.port] && !PORTS[t.port].includes(" ou ") ? PORTS[t.port] : "";
    const titre = connu || SANS_PAGE.includes(t.port) ? "" : (await page(t.adresse)).titre;
    t.nom = `${connu || titre || (t.sites?.length && "Traefik") || PORTS[t.port] || "Page web"} (${t.machine})`.replace(/[|\r\n]+/g, " ").replace(/\s+/g, " ");
  });
  const parAdresse = new Map([...trouves, ...trouves.flatMap((t) => t.sites || [])].map((t) => [t.adresse, t]));
  const deja = fs.existsSync(fichier) ? fs.readFileSync(fichier, "utf8") : "";
  const connues = new Set(deja.split("\n").map((l) => l.split("|")[1]?.trim()));
  const nouveaux = [...parAdresse.values()].filter((t) => !connues.has(t.adresse)).sort((a, b) => a.hote.localeCompare(b.hote, "fr", { numeric: true }) || a.port - b.port);
  if (trouves.some((t) => t.sites?.length)) console.log("Traefik donne la liste de ses sites : ils sont proposés par leur nom.");
  if (!nouveaux.length) return console.log("Aucun nouveau service trouvé.");
  nouveaux.forEach((t, i) => console.log(`${String(i + 1).padStart(3)}. ${t.nom.padEnd(45)} ${t.adresse}`));
  const rl = readline.createInterface({ input: process.stdin, output: process.stdout });
  const rep = await new Promise((f) => { rl.question("Lesquels surveiller ? Des numéros (1 3 5), tout, ou Entrée pour aucun : ", f); rl.on("close", () => f("")); });
  rl.close();
  const choix = /^tout$/i.test(rep.trim()) ? nouveaux : rep.split(/[\s,]+/).filter(Boolean).map((n) => nouveaux[n - 1]).filter(Boolean);
  if (choix.length) fs.appendFileSync(fichier, (deja && !deja.endsWith("\n") ? "\n" : "") + [...new Set(choix)].map((t) => `${t.nom} | ${t.adresse}\n`).join(""));
  console.log(`${new Set(choix).size} service(s) ajouté(s) à ${fichier}`);
})().catch((e) => { console.error(e.message); process.exit(1); });
