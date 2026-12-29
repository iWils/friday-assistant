# monter.py modele.npz SEUIL sortie : fabrique mot-eveil.sh à partir de l'ancien, avec le nouveau programme et le nouveau modèle
import sys,base64,numpy as np,io,zipfile,textwrap,re
mod,SE,out=sys.argv[1:4]
s=open('/tmp/mot-eveil.sh').read() if len(sys.argv)<5 else open(sys.argv[4]).read()
def bloc(s,m,t):
    a=s.index(f"<<'{m}'\n")+len(m)+5;b=s.index("\n"+m+"\n",a);return s[:a]+t.rstrip("\n")+s[b:]
f=np.load(mod);b=io.BytesIO();np.savez_compressed(b,**{k:(f[k].astype(np.float16) if f[k].ndim else f[k]) for k in f.files})
s=bloc(s,"FIN_MODELE","\n".join(textwrap.wrap(base64.b64encode(b.getvalue()).decode(),124)))
s=bloc(s,"FIN_ECOUTE",open('ecoute4.py').read().replace('"SEUIL_DEFAUT"',f'"{SE}"').replace("SEUIL_DEFAUT",SE))
def r(a,b,n=1):
    global s
    assert s.count(a)>=1,a
    s=s.replace(a,b)
r("# Appeler Friday à la voix, sans appuyer sur le bouton.","# Appeler Friday à la voix, en disant « Hey Friday », sans appuyer sur le bouton.")
r("""#         bash mot-eveil.sh --annuler ""","""#         bash mot-eveil.sh --ma-voix    réapprend ta voix (2 minutes, proposé à l'installation)
#         bash mot-eveil.sh --maison 60  écoute la maison 60 minutes et compte les faux réveils
#         bash mot-eveil.sh --oublier    efface ce qui a été appris de ta voix et de la maison
#         bash mot-eveil.sh --annuler """)
r("""#     il n'est ni enregistré ni envoyé ;
""","""#     il n'est ni enregistré ni envoyé ;
#   - --ma-voix et --maison travaillent entièrement sur le Pi. Ils ne gardent aucun son,
#     seulement des listes de nombres qui servent à comparer (~/mot-eveil/voix.npz).
#     On ne peut pas les réécouter, mais elles viennent des voix entendues :
#     préviens les gens de la maison avant --maison. --oublier efface tout ;
""")
r("#   - après « Friday »,","#   - après « Hey Friday »,")
r("SEUIL=0.85\n",f"SEUIL={SE}\n")
r("""essai() {
  [ -x "$DOSSIER/ecouter" ] || { echo "Lance d'abord : bash $0"; exit 1; }
  # Le chatbot garde le micro quand il attend « Friday » : on le lui reprend le temps de l'essai.
  pkill -f "$DOSSIER/ecoute.py" 2>/dev/null && sleep 1 || true
  echo "Dis « Friday » à ta façon, de près puis de loin. Ne touche pas au bouton pendant l'essai."
  local s; s=$(sed -n 's/^WAKE_WORD_THRESHOLD=//p' "$ENVF" | tail -1)
  WAKE_WORD_THRESHOLD="${s:-$SEUIL}" "$DOSSIER/venv/bin/python" "$DOSSIER/ecoute.py" --essai || true
  echo "Fin de l'essai. Pour que le chatbot reprenne le micro : sudo reboot"
}
""","""ecoute() { # ecoute --essai|--ma-voix|--maison N : lance le programme d'écoute à la main
  [ -x "$DOSSIER/ecouter" ] || { echo "Lance d'abord : bash $0"; exit 1; }
  grep -q 'ma-voix' "$DOSSIER/ecoute.py" || { echo "Ancienne version installée. Lance d'abord : bash $0"; exit 1; }
  # Le chatbot garde le micro quand il attend l'appel : on le lui reprend le temps de l'essai.
  pkill -f "$DOSSIER/ecoute.py" 2>/dev/null && sleep 1 || true
  local s; s=$(sed -n 's/^WAKE_WORD_THRESHOLD=//p' "$ENVF" | tail -1)
  WAKE_WORD_THRESHOLD="${s:-$SEUIL}" "$DOSSIER/venv/bin/python" "$DOSSIER/ecoute.py" "$@"
}
""")
r("""  --essai) essai; exit 0 ;;
""","""  --essai)
    echo "Dis « Hey Friday » à ta façon, de près puis de loin. Ne touche pas au bouton pendant l'essai."
    ecoute --essai || true
    echo "Fin de l'essai. Pour que le chatbot reprenne le micro : sudo reboot"; exit 0 ;;
  --ma-voix) ecoute --ma-voix; echo "Redémarre le Pi : sudo reboot"; exit 0 ;;
  --maison)
    [[ "${2:-60}" =~ ^[0-9]+$ ]] || { echo "Donne un nombre de minutes, par exemple : bash $0 --maison 60"; exit 1; }
    ecoute --maison "${2:-60}"; echo "Redémarre le Pi : sudo reboot"; exit 0 ;;
  --oublier)
    rm -f "$DOSSIER/voix.npz" "$DOSSIER/voix.tmp.npz"
    echo "Voix oubliée. Redémarre le Pi : sudo reboot"; exit 0 ;;
""")
s=re.sub(r"# Le modèle « Friday », entraîné.*\n# Version du.*\n","# Le modèle « Hey Friday », entraîné pour ce projet : des nombres seulement, aucun code.\n",s)
r("""grep -q '^WAKE_WORD_THRESHOLD=' "$ENVF" || regler WAKE_WORD_THRESHOLD "$SEUIL"
""","""# Un ancien réglage du seuil ne vaut plus rien avec ce modèle : on repart du bon, une seule fois.
if ! grep -q '^WAKE_WORD_THRESHOLD=' "$ENVF" || [ "$(cat "$DOSSIER/appel" 2>/dev/null)" != "hey friday" ]; then
  regler WAKE_WORD_THRESHOLD "$SEUIL"
  echo "hey friday" > "$DOSSIER/appel"
fi
""")
r("""echo "C'est installé. Essaie d'abord le micro : bash $0 --essai"
""","""echo "C'est installé : on l'appelle maintenant en disant « Hey Friday »."
if [ -t 0 ] && [ ! -f "$DOSSIER/voix.npz" ]; then
  echo
  read -rp "Apprendre ta voix maintenant ? Deux minutes, tout reste sur le Pi. [O/n] " rep
  case "$rep" in [nN]*) ;; *) ecoute --ma-voix || true ;; esac
fi
""")
open(out,"w").write(s)
