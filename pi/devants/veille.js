// Surveille les services de ~/friday-maison/serveurs.txt et décide ce qui mérite une annonce.
// Une panne n'est annoncée qu'après 4 échecs en 3 minutes, et seulement si le chemin jusqu'au
// service est bon : hors de la maison, un VPN coupé n'est pas une panne.
const fs = require("fs");
const os = require("os");
const path = require("path");
const dns = require("dns");

const ECHECS = 4;
const RETOURS = 2;
const RAPPEL_MS = 60000; // entre deux vérifications d'un service qui hésite
const YOYO_MS = 3 * 3600000; // après deux alertes sur un même service, silence de trois heures

const attendre = (ms) => new Promise((f) => setTimeout(f, ms));
const liste = (noms) => (noms.length < 2 ? noms.join("") : `${noms.slice(0, -1).join(", ")} et ${noms.at(-1)}`);
const duree = (ms) => {
  const m = Math.max(1, Math.round(ms / 60000));
  if (m < 60) return `${m} minute${m > 1 ? "s" : ""}`;
  const h = Math.round(m / 60);
  return h < 48 ? `environ ${h} heure${h > 1 ? "s" : ""}` : `environ ${Math.round(h / 24)} jours`;
};
// Seules les explications en bon français sont lues à voix haute.
const raison = (d) => (/^(connexion refusée|machine injoignable|erreur \d+|le proxy|pas de réponse|certificat|nom introuvable)/.test(d || "") ? ` : ${d.replace(/ \(\d+\)$/, "")}` : "");
const hote = (adresse) => {
  try {
    return new URL(/^\w+:\/\//.test(adresse) ? adresse : `tcp://${adresse}`).hostname;
  } catch {
    return "";
  }
};

class Veille {
  constructor(reglages, { module: dossierModule = path.join(__dirname, "..", "maison"), dossier = path.join(os.homedir(), "friday-maison"), rappel = RAPPEL_MS, temoin = "api.anthropic.com" } = {}) {
    Object.assign(this, { reglages, dossierModule, dossier, rappel, temoin });
    // Une panne déjà annoncée ne l'est pas une seconde fois après un redémarrage.
    this.suivi = new Map(Object.entries(reglages.etat.pannes || {}).map(([nom, p]) => [nom, { ...p, echecs: p.annonce ? ECHECS : 0, retours: 0, flou: true }]));
  }

  // Le module maison (09-maison.sh) sait déjà vérifier les services : on s'en sert.
  outils() {
    if (!fs.existsSync(path.join(this.dossierModule, "serveurs.js"))) return null;
    const { Reglages } = require(path.join(this.dossierModule, "reglages.js"));
    return { ...require(path.join(this.dossierModule, "serveurs.js")), services: new Reglages(this.dossier).serveurs() };
  }

  // La maison répond-elle ? Oui si un service privé répond, ou si son DNS connaît ses noms.
  async cheminMaison(services) {
    const adresses = services[0].dns || [];
    if (!adresses.length) return false;
    const connu = services.map((s) => hote(s.adresse)).find((h) => h.endsWith(".lan"));
    const r = new dns.promises.Resolver({ timeout: 2000, tries: 1 });
    r.setServers(adresses);
    try {
      await r.resolve4(connu || "friday-temoin.lan");
      return true;
    } catch (e) {
      return !connu && ["ENOTFOUND", "ENODATA"].includes(e.code);
    }
  }

  async verifier(services, outils) {
    const r = await outils.etatServeurs(services);
    const lieu = async (s) => {
      const h = hote(s.adresse).replace(/^\[|\]$/g, "");
      if (outils.prive(h)) return "maison";
      return outils.resoudre(h, s.dns).then((ip) => (outils.prive(ip) ? "maison" : "internet"), () => "inconnu");
    };
    await Promise.all(r.map(async (s) => { s.lieu = await lieu(s); }));
    if (r.every((s) => s.ok)) return r;
    const bon = (l) => r.some((s) => s.ok && s.lieu === l);
    const [maison, internet] = await Promise.all([
      bon("maison") || this.cheminMaison(services),
      bon("internet") || outils.resoudre(this.temoin).then((ip) => outils.port(ip, 443, 5000)).then((x) => x.ok, () => false),
    ]);
    const chemins = { maison, internet, inconnu: maison && internet };
    for (const s of r) s.sur = s.ok || chemins[s.lieu]; // sûr : on peut croire ce résultat
    return r;
  }

  noter(resultats) {
    const noms = new Set(resultats.map((s) => s.nom));
    for (const s of resultats) {
      const p = this.suivi.get(s.nom) || { echecs: 0, retours: 0, alertes: [] };
      if (s.ok) {
        p.echecs = p.annonce ? p.echecs : 0;
        p.retours++;
      } else if (s.sur) {
        if (!p.echecs) Object.assign(p, { depuis: Date.now(), flou: false });
        p.echecs++;
        p.retours = 0;
        p.detail = s.detail;
      }
      this.suivi.set(s.nom, p);
    }
    this.total = noms.size;
    return noms;
  }

  muet(p) {
    const recentes = p.alertes.filter((t) => Date.now() - t < YOYO_MS);
    return recentes.length >= 2;
  }

  aDire() {
    const e = [...this.suivi];
    return {
      pannes: e.filter(([, p]) => p.echecs >= ECHECS && !p.annonce && !this.muet(p)),
      retours: e.filter(([, p]) => p.annonce && p.retours >= RETOURS),
    };
  }

  // Un tour de surveillance. Rend le délai avant le suivant.
  async tour(periode) {
    const outils = this.outils();
    if (!outils?.services.length) return periode;
    const noms = this.noter(await this.verifier(outils.services, outils));
    let change = false;
    for (const [nom, p] of this.suivi) {
      if (!noms.has(nom)) { this.suivi.delete(nom); change = true; } // retiré de serveurs.txt
      else if (p.annonce && p.retours >= RETOURS && this.muet(p)) { Object.assign(p, { annonce: false, echecs: 0 }); change = true; }
    }
    if (change) this.garder();
    const hesite = [...this.suivi.values()].some((p) => (p.annonce ? p.retours === 1 : p.echecs > 0 && p.echecs < ECHECS));
    return hesite ? this.rappel : periode;
  }

  // Relue juste avant de parler : ce qui s'est arrangé entre-temps n'est pas annoncé.
  phrase() {
    const { pannes, retours } = this.aDire();
    this.dites = { pannes: pannes.map(([n]) => n), retours: retours.map(([n]) => n) };
    const dire = [];
    if (pannes.length) {
      const noms = pannes.map(([n]) => n);
      if (noms.length === this.total && noms.length > 1) dire.push(`Alerte. Aucun de tes ${noms.length} services ne répond, alors que le réseau de la maison fonctionne.`);
      else if (noms.length === 1) dire.push(`Alerte. ${noms[0]} ne répond plus${raison(pannes[0][1].detail)}.`);
      else dire.push(`Alerte. ${noms.length} services ne répondent plus : ${liste(noms)}.`);
      const encore = pannes.filter(([, p]) => p.alertes.some((t) => Date.now() - t < YOYO_MS)).map(([n]) => n);
      if (encore.length) dire.push(`Pour ${liste(encore)}, c'est la deuxième fois en peu de temps : je n'en parle plus pendant trois heures.`);
    }
    if (retours.length) {
      const [[nom, p]] = retours;
      dire.push(retours.length === 1
        ? `${nom} répond de nouveau${p.flou ? "" : `, après ${duree(Date.now() - p.depuis)} de panne`}.`
        : `${liste(retours.map(([n]) => n))} répondent de nouveau.`);
    }
    return dire.join(" ");
  }

  annoncer() {
    for (const n of this.dites.pannes) {
      const p = this.suivi.get(n);
      p.annonce = true;
      p.alertes = [...p.alertes.filter((t) => Date.now() - t < YOYO_MS), Date.now()];
    }
    for (const n of this.dites.retours) Object.assign(this.suivi.get(n), { annonce: false, echecs: 0 });
    this.garder();
  }

  garder() {
    this.reglages.garder({
      pannes: Object.fromEntries([...this.suivi].filter(([, p]) => p.annonce || p.alertes.length)
        .map(([n, p]) => [n, { depuis: p.depuis, detail: p.detail, annonce: !!p.annonce, alertes: p.alertes }])),
    });
  }

  // La nuit, rien n'est vérifié : on ne sait plus quand un service est tombé ou revenu.
  nuit() {
    for (const p of this.suivi.values()) {
      p.flou = true;
      p.retours = 0;
      if (!p.annonce) p.echecs = 0;
    }
  }

  // Pour le point du matin : état complet, les échecs étant revérifiés.
  async bilan(pause = 15000, essais = 2) {
    const outils = this.outils();
    if (!outils?.services.length) return null;
    let r = await this.verifier(outils.services, outils);
    for (let i = 0; i < essais && r.some((s) => !s.ok); i++) {
      await attendre(pause);
      const encore = await this.verifier(outils.services, outils);
      r = r.map((s, k) => (s.ok ? s : encore[k]));
    }
    return r;
  }

  // Ce que le point vient de dire n'a pas à revenir en alerte.
  retenir(resultats) {
    for (const s of resultats) {
      const p = this.suivi.get(s.nom) || { echecs: 0, retours: 0, alertes: [], depuis: Date.now(), flou: true };
      if (s.ok) Object.assign(p, { annonce: false, echecs: 0 });
      else if (s.sur) Object.assign(p, { annonce: true, echecs: ECHECS, retours: 0, detail: s.detail });
      this.suivi.set(s.nom, p);
    }
    this.garder();
  }
}

module.exports = { Veille, liste, raison };
