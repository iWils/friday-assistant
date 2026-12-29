// Montre ce qui travaille sur le Pi quand Friday ne fait rien. Usage : node conso.js [secondes]
const fs = require("fs");
const { batterie, service } = require("./mesure");

const NOMS = [
  [/ecoute\.py/, "Mot d'éveil"],
  [/^sox .*alsa/, "Micro (sox)"],
  [/chatbot-ui\.py/, "Visage à l'écran"],
  [/whisplay_daemon/, "Écran et bouton (whisplay-daemon)"],
  [/dist\/index\.js/, "Chatbot"],
  [/pisugar-server/, "Service PiSugar"],
  [/sugar-wifi-conf/, "Wi-Fi par Bluetooth"],
  [/conso\.js/, "Cette mesure"],
];

function releve() {
  const r = new Map();
  for (const pid of fs.readdirSync("/proc").filter((n) => /^\d+$/.test(n))) {
    try {
      const stat = fs.readFileSync(`/proc/${pid}/stat`, "utf8");
      const c = stat.slice(stat.lastIndexOf(")") + 2).split(" ");
      const cmd = fs.readFileSync(`/proc/${pid}/cmdline`, "utf8").replace(/\0/g, " ").trim();
      const nom = NOMS.find(([m]) => m.test(cmd))?.[1] || (cmd ? stat.slice(stat.indexOf("(") + 1, stat.lastIndexOf(")")) : "Noyau Linux");
      r.set(`${pid}/${c[19]}`, { nom, t: +c[11] + +c[12] });
    } catch { /* processus terminé */ }
  }
  return r;
}
const total = () => fs.readFileSync("/proc/stat", "utf8").split("\n")[0].trim().split(/\s+/).slice(1, 9).reduce((s, v, i) => (i === 3 || i === 4 ? s : s + +v), 0);

(async () => {
  const s = Number(process.argv[2]) || 60;
  console.log(`Mesure pendant ${s} secondes. Ne parle pas à Friday et ne touche pas au bouton...`);
  const a = releve(), ta = total(), d = process.hrtime.bigint();
  await new Promise((f) => setTimeout(f, s * 1000));
  const b = releve(), tb = total(), duree = Number(process.hrtime.bigint() - d) / 1e9;
  const somme = {};
  for (const [cle, { nom, t }] of b) somme[nom] = (somme[nom] || 0) + t - (a.get(cle)?.t || 0);
  const pct = (t) => `${(t / duree).toFixed(1).padStart(5)} %`; // 100 tics par seconde : 1 tic par seconde = 1 % d'un coeur
  console.log("\nProcesseur, en % d'un coeur (il y en a 4) :");
  console.log(`  ${pct(tb - ta)}  Total`);
  for (const [nom, t] of Object.entries(somme).filter(([, t]) => t / duree >= 0.3).sort((x, y) => y[1] - x[1]).slice(0, 10)) console.log(`  ${pct(t)}  ${nom}`);
  const e = await batterie();
  console.log(`\nBatterie : ${e ? `${e.pct} %, ${(e.mv / 1000).toFixed(2)} V, ${e.branche ? "branchée" : "sur batterie"}` : "illisible"}`);
  const p = await service(["battery_i", "safe_shutdown_level"]);
  if (parseFloat(p.battery_i) > 0) console.log(`Courant annoncé par la PiSugar : ${Math.round(parseFloat(p.battery_i) * 1000)} mA (à vérifier)`);
  if ("safe_shutdown_level" in p) {
    const n = parseFloat(p.safe_shutdown_level);
    console.log(n > 0 ? `Arrêt propre automatique : sous ${n} %` : "Arrêt propre automatique : désactivé. À 0 %, le Pi se coupe net, ce qui peut abîmer la carte microSD.");
  }
})();
