// Un second essai suffit souvent quand un site gratuit est débordé ou que le Wi-Fi hésite.
module.exports = async function demander(adresse, options = {}) {
  const essai = () => fetch(adresse, { ...options, signal: AbortSignal.timeout(6000) });
  let r;
  try { r = await essai(); } catch { /* second essai plus bas */ }
  if (r && r.status !== 429 && r.status < 500) return r;
  await r?.body?.cancel();
  await new Promise((fin) => setTimeout(fin, 800));
  return essai();
};
