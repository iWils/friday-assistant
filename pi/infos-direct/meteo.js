// Météo par Open-Meteo : gratuit, sans compte ni clé, pour un usage personnel.
const demander = require("./reseau");
const CIEL = {
  0: "ciel dégagé", 1: "plutôt dégagé", 2: "partiellement nuageux", 3: "couvert",
  45: "brouillard", 48: "brouillard givrant", 51: "bruine légère", 53: "bruine", 55: "bruine dense",
  56: "bruine verglaçante", 57: "bruine verglaçante dense", 61: "pluie faible", 63: "pluie", 65: "forte pluie",
  66: "pluie verglaçante", 67: "forte pluie verglaçante", 71: "neige faible", 73: "neige", 75: "forte neige",
  77: "neige en grains", 80: "averses faibles", 81: "averses", 82: "violentes averses", 85: "averses de neige",
  86: "fortes averses de neige", 95: "orage", 96: "orage avec grêle", 97: "fort orage", 99: "fort orage avec grêle",
};
const ciel = (code) => CIEL[code] || "temps inconnu";
const arrondi = (n) => Math.round(n);

async function json(adresse) {
  const r = await demander(adresse);
  if (!r.ok) throw new Error(`Open-Meteo a répondu ${r.status}`);
  return r.json();
}

// Villes portant ce nom, la plus peuplée d'abord.
async function chercherVille(nom, pays) {
  const adresse = new URL("https://geocoding-api.open-meteo.com/v1/search");
  adresse.search = new URLSearchParams({ name: nom, count: "10", language: "fr", ...(pays && { countryCode: pays }) });
  const { results = [] } = await json(adresse);
  return results.sort((a, b) => (b.population || 0) - (a.population || 0));
}

async function meteo(nom, parDefaut) {
  let lieu = parDefaut;
  if (nom && nom.trim().toLowerCase() !== parDefaut.nom.toLowerCase()) {
    const [trouve] = await chercherVille(nom.trim());
    if (!trouve) return `Aucune ville trouvée pour « ${nom} ».`;
    lieu = { ...trouve, nom: [trouve.name, trouve.admin2 || trouve.admin1, trouve.country].filter(Boolean).join(", ") };
  }
  const adresse = new URL("https://api.open-meteo.com/v1/forecast");
  adresse.search = new URLSearchParams({
    latitude: lieu.latitude,
    longitude: lieu.longitude,
    timezone: "auto",
    forecast_days: "7",
    forecast_hours: "25",
    current: "temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
    hourly: "temperature_2m,precipitation_probability,weather_code",
    daily: "weather_code,temperature_2m_min,temperature_2m_max,precipitation_probability_max,precipitation_sum,wind_gusts_10m_max,sunrise,sunset",
  });
  const { current: c, hourly: h, daily: d } = await json(adresse);
  const jour = (iso) => new Date(`${iso.slice(0, 10)}T12:00Z`)
    .toLocaleDateString("fr-FR", { timeZone: "UTC", weekday: "long", day: "numeric", month: "long" });
  const heures = h.time
    .map((t, i) => `${jour(t).split(" ")[0]} ${t.slice(11, 13)} h : ${arrondi(h.temperature_2m[i])} °C, ${ciel(h.weather_code[i])}, risque de pluie ${h.precipitation_probability[i] ?? 0} %`)
    .filter((_, i) => i % 3 === 0);
  const jours = d.time.map((t, i) =>
    `${i === 0 ? "aujourd'hui, " : i === 1 ? "demain, " : ""}${jour(t)} : ${ciel(d.weather_code[i])}, de ${arrondi(d.temperature_2m_min[i])} à ${arrondi(d.temperature_2m_max[i])} °C, risque de pluie ${d.precipitation_probability_max[i] ?? 0} %, ${d.precipitation_sum[i] ?? 0} mm, rafales ${arrondi(d.wind_gusts_10m_max[i])} km/h`);
  return [
    `Lieu : ${lieu.nom}`,
    `Maintenant : ${arrondi(c.temperature_2m)} °C, ressenti ${arrondi(c.apparent_temperature)} °C, ${ciel(c.weather_code)}, vent ${arrondi(c.wind_speed_10m)} km/h`,
    `Soleil aujourd'hui : lever ${d.sunrise[0].slice(11)}, coucher ${d.sunset[0].slice(11)}`,
    "Prochaines 24 heures :", ...heures,
    "Jours suivants (le temps le plus marqué de la journée) :", ...jours,
  ].join("\n");
}

module.exports = { meteo, chercherVille };
