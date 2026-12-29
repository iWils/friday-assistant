// Décide quand la phrase commence et quand elle finit, d'après la force du son.
// Le bruit de la pièce est suivi en continu : rien n'est mesuré pendant que tu parles.
const HZ = 16000;
const TRAME = 320; // 20 ms
const OCTETS = TRAME * 2;
const trames = (s) => Math.round(s * 50);

class Oreille {
  // fond : bruit déjà connu. appel : le son reçu commence avant la fin de « Hey Friday ».
  constructor({ fond, silence = 1.5, attente = 20, phrase = 30 }) {
    Object.assign(this, { connu: fond, silence: trames(silence), attente: trames(attente), phrase: trames(phrase) });
    this.son = []; // trames gardées
    this.niveaux = []; // 10 s au plus, pour le bruit de fond
    this.lisse = 0;
    this.xAvant = this.yAvant = 0;
    this.marque = 0; // première trame après l'appel
    this.appel = false;
    this.debut = null;
    this.serie = 0; // trames de voix, trous courts permis
    this.trou = 99;
    this.depart = 0;
    this.calme = 0;
    this.crete = 0;
    this.vuCalme = true;
  }

  get fond() {
    if (this.niveaux.length < 100 && this.connu !== undefined) return this.connu;
    const t = [...this.niveaux].sort((a, b) => a - b);
    return t.length ? t[Math.floor(t.length * 0.2)] : 0;
  }

  niveau(trame) { // force du son sans les grondements graves
    let somme = 0;
    for (let i = 0; i < TRAME; i++) {
      const x = trame.readInt16LE(i * 2);
      const y = 0.96 * (this.yAvant + x - this.xAvant);
      this.xAvant = x;
      this.yAvant = y;
      somme += y * y;
    }
    return Math.sqrt(somme / TRAME);
  }

  // Tout ce qui précède vient de la veille : cela sert au bruit de fond, et à ne rien perdre.
  marquer() {
    this.marque = this.son.length;
    this.appel = true;
    this.vuCalme = false;
    this.serie = 0;
    this.debut = null;
  }

  // Rend "fini", "rien" ou undefined. sourd : ignore le son pour le départ (carillon).
  entendre(trame, { sourd = false, veille = false } = {}) {
    this.son.push(trame);
    const n = this.niveau(trame);
    this.lisse = this.lisse ? 0.6 * this.lisse + 0.4 * n : n;
    this.niveaux.push(n);
    if (this.niveaux.length > 500) this.niveaux.shift();
    if (veille) return;
    const i = this.son.length - 1;
    if (i % 5 === 0 || this.seuil === undefined) {
      const fond = this.fond;
      this.seuil = Math.max(fond * 2.5, fond + 12);
      this.bas = Math.max(fond * 1.8, fond + 8);
    }
    if (this.debut === null) {
      if (!sourd && this.lisse > this.seuil) {
        if (!this.serie) this.depart = i;
        this.serie++;
        this.trou = 0;
        // La fin du mot « Friday » ne compte pas : il faut parler plus longtemps, ou après une pause.
        if (this.serie >= (this.vuCalme ? 6 : 22)) this.debut = this.depart;
      } else if (++this.trou > 8) {
        this.serie = 0;
        this.vuCalme = true;
      }
      if (this.debut === null) return i - this.marque >= this.attente ? "rien" : undefined;
    }
    this.crete = Math.max(this.crete * 0.999, this.lisse);
    this.calme = this.lisse < Math.max(this.bas, this.crete * 0.05) ? this.calme + 1 : 0;
    if (this.calme >= this.silence || i - this.debut >= this.phrase) return "fini";
  }

  get parle() { return this.debut !== null || this.serie >= 10; }

  // La phrase, avec 0,4 s d'avance, et avec l'appel s'il vient d'être dit. On ne garde qu'une demi-seconde
  // de silence à la fin : au-delà, Parakeet perd les mots courts comme « oui ».
  wav() {
    const enchaine = this.appel && this.debut - this.marque < 75;
    const de = Math.max(0, enchaine ? this.marque - 80 : this.debut - 20);
    const pcm = Buffer.concat(this.son.slice(de, this.son.length - Math.max(0, this.calme - 25)));
    let max = 1;
    for (let i = 0; i < pcm.length; i += 2) max = Math.max(max, Math.abs(pcm.readInt16LE(i)));
    const gain = Math.min(12, 23000 / max);
    if (gain > 1) for (let i = 0; i < pcm.length; i += 2) pcm.writeInt16LE(Math.round(pcm.readInt16LE(i) * gain), i);
    const t = Buffer.alloc(44);
    t.write("RIFF", 0); t.writeUInt32LE(36 + pcm.length, 4); t.write("WAVEfmt ", 8);
    t.writeUInt32LE(16, 16); t.writeUInt16LE(1, 20); t.writeUInt16LE(1, 22);
    t.writeUInt32LE(HZ, 24); t.writeUInt32LE(HZ * 2, 28); t.writeUInt16LE(2, 32); t.writeUInt16LE(16, 34);
    t.write("data", 36); t.writeUInt32LE(pcm.length, 40);
    return Buffer.concat([t, pcm]);
  }
}

module.exports = { Oreille, OCTETS };
