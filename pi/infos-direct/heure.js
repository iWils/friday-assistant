// Date et heure du Pi, toujours exprimées à l'heure de Paris.
const PARIS = { timeZone: "Europe/Paris" };
const dateDuJour = (d = new Date()) =>
  d.toLocaleDateString("fr-FR", { ...PARIS, weekday: "long", day: "numeric", month: "long", year: "numeric" });
const heureCourte = (d = new Date()) =>
  d.toLocaleTimeString("fr-FR", { ...PARIS, hour: "numeric", minute: "2-digit" }).replace(":", " h ");
const heure = () => `Il est ${heureCourte()}, le ${dateDuJour()}.`;
module.exports = { dateDuJour, heureCourte, heure };
