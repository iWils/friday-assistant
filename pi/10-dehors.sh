#!/bin/bash
# Relie Friday à la maison quand tu es dehors, par le VPN WireGuard de ta passerelle UniFi.
# Usage : bash 10-dehors.sh ~/friday.conf           installe, avec le fichier du client créé dans UniFi (à lancer chez toi)
#         bash 10-dehors.sh ~/friday.conf --adresse 82.1.2.3:51820    ... si la passerelle est derrière une box
#         bash 10-dehors.sh ~/friday.conf --reseaux 192.168.1.0/24,10.0.0.0/24    ... pour choisir les réseaux joignables
#           (sans --reseaux : ceux déjà réglés, sinon le réseau du Wi-Fi et celui de Home Assistant)
#         bash 10-dehors.sh --essai                 passe une minute sur l'iPhone, essaie, puis revient sur la box
#         bash 10-dehors.sh --resultat              affiche le résultat de l'essai
#         bash 10-dehors.sh --dns                   note le DNS de la maison (à lancer chez toi ; l'installation le fait aussi)
#         bash 10-dehors.sh --annuler               retire tout
#
# Ce que ce script change sur le Pi (il demande ton mot de passe sudo) :
#   - il crée la connexion « maison » : /etc/NetworkManager/system-connections/maison.nmconnection,
#     lisible par root seul. WireGuard est déjà dans Linux : rien à installer ;
#   - il crée /etc/NetworkManager/dispatcher.d/90-friday-maison, qui allume le VPN dès que le Pi
#     quitte le Wi-Fi de la maison, et l'éteint au retour.
#   - il note l'adresse du DNS de la maison dans ~/friday-maison/dns.txt, pour que Friday trouve
#     dehors les noms de serveurs.txt en .lan. Il ne change pas le DNS du Pi.
#   Il ne touche ni au chatbot, ni à tes connexions Wi-Fi.
#
# Ce qui passe par le VPN : seulement ce qui va vers les réseaux de la maison (Home Assistant et
# serveurs). La voix, Claude et le reste d'Internet continuent de sortir directement.
#
# Ce qui sort du Pi : rien de plus vers Internet. Le VPN ne parle qu'à ta passerelle.
#
# ATTENTION : le fichier du client contient une clé privée. Ne l'envoie à personne. Si tu perds le
# boîtier, supprime le client « friday » dans UniFi : le VPN ne marche plus aussitôt.
set -euo pipefail
PROFIL=/etc/NetworkManager/system-connections/maison.nmconnection
RELAIS=/etc/NetworkManager/dispatcher.d/90-friday-maison
JOURNAL="$HOME/friday-maison/essai-dehors.txt"
MODULE="$HOME/whisplay-ai-chatbot/plugins/maison"
IPHONE="${IPHONE:-iphone}"
[ "$(id -u)" != 0 ] || { echo "Lance ce script sans sudo : il le demandera quand il en a besoin."; exit 1; }

aide() { sed -n '3,10p' "$0" | sed 's/^# \{0,1\}//'; exit 1; }

# Le DNS du Wi-Fi de la maison connaît tes noms en .lan : on le note, et on le rend joignable par le VPN.
noter_dns() {
  local adresses
  mapfile -t adresses < <(nmcli -g IP4.DNS device show wlan0 | tr '|' '\n' | tr -d ' ' | grep -E '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)' || true)
  if [ ${#adresses[@]} = 0 ]; then
    echo "Pas de DNS privé sur ce Wi-Fi : dehors, les noms en .lan de serveurs.txt resteront introuvables."
    return
  fi
  sudo python3 - "$PROFIL" "${adresses[@]}" <<'FIN_DNS'
import ipaddress, re, sys
fichier, adresses = sys.argv[1], sys.argv[2:]
texte = open(fichier).read()
m = re.search(r"^allowed-ips=(.*)$", texte, re.M)
permis = [r for r in m[1].split(";") if r]
for a in adresses:
    if not any(ipaddress.ip_address(a) in ipaddress.ip_network(r) for r in permis):
        permis.append(f"{a}/32")
nouveau = texte[:m.start()] + "allowed-ips=" + "".join(f"{r};" for r in permis) + texte[m.end():]
if nouveau != texte:
    with open(fichier, "r+") as f:  # même fichier : propriétaire et droits conservés
        f.write(nouveau)
        f.truncate()
FIN_DNS
  sudo nmcli connection load "$PROFIL"
  mkdir -p -m 700 "$HOME/friday-maison"
  printf '%s\n' "${adresses[@]}" > "$HOME/friday-maison/dns.txt"
  echo "DNS de la maison noté : ${adresses[*]}"
}

case "${1:-}" in
  ""|--aide) aide ;;
  --dns)
    sudo test -f "$PROFIL" || { echo "Installe d'abord : bash $0 ~/friday.conf"; exit 1; }
    ici="$(nmcli -g GENERAL.CON-UUID device show wlan0 || true)"
    [ -n "$ici" ] && grep -q "$ici" "$RELAIS" || { echo "Lance cette commande chez toi, sur le Wi-Fi de la box."; exit 1; }
    noter_dns
    if [ -f "$MODULE/serveurs.js" ]; then
      grep -q resoudre "$MODULE/serveurs.js" || { echo "Il faut aussi la dernière version de maison.sh : relance-la."; exit 1; }
      node -e '
        const { resoudre } = require(process.argv[1] + "/serveurs.js");
        const { Reglages } = require(process.argv[1] + "/reglages.js");
        const noms = new Map(new Reglages(process.argv[2]).serveurs().map((s) => [s.adresse.replace(/^\w+:\/\//, "").split(/[:/]/)[0], s.dns]));
        for (const [n, dns] of noms) if (/\.lan$/i.test(n)) resoudre(n, dns).then((ip) => console.log("OK    ", n, ip), () => console.log("ÉCHEC ", n, "introuvable"));' "$MODULE" "$HOME/friday-maison"
    fi
    echo "Vérifie dehors avec : bash $0 --essai"
    exit 0 ;;
  --resultat)
    [ -f "$JOURNAL" ] || { echo "Pas encore d'essai. Lance : bash $0 --essai"; exit 1; }
    cat "$JOURNAL"; exit 0 ;;
  --annuler)
    sudo nmcli connection delete maison 2>/dev/null || true
    sudo rm -f "$PROFIL" "$RELAIS"
    rm -f "$HOME/friday-maison/dns.txt"
    echo "Accès de l'extérieur retiré. Supprime aussi le client « friday » dans UniFi."
    exit 0 ;;
  --essai)
    [ -f "$RELAIS" ] || { echo "Installe d'abord : bash $0 ~/friday.conf"; exit 1; }
    [ -f "$MODULE/.env" ] || { echo "Le module maison n'est pas installé : lance d'abord 09-maison.sh."; exit 1; }
    nmcli -t -f NAME connection show | grep -qx "$IPHONE" || { echo "Connexion « $IPHONE » introuvable : ajoute d'abord le partage de l'iPhone (voir le guide)."; exit 1; }
    box="$(nmcli -g GENERAL.CON-UUID device show wlan0)"
    echo "Ouvre l'écran « Partage de connexion » sur l'iPhone et laisse-le affiché."
    read -r -p "Puis appuie sur Entrée. Le Terminal va se couper, c'est normal : "
    mkdir -p "$(dirname "$JOURNAL")"
    echo "Essai en cours, ou interrompu avant la fin." > "$JOURNAL"
    essai="$(mktemp)"
    cat > "$essai" <<'FIN_ESSAI'
box="$1" iphone="$2" module="$3" journal="$4" compte="$5" node="$6"
dire() { echo "$*" >> "$journal"; }
retour() { nmcli --wait 40 connection up "$box" >/dev/null 2>&1; dire "Retour sur le Wi-Fi de la maison à $(date +%H:%M)."; rm -f "$0"; }
trap retour EXIT
echo "Essai du $(date '+%d/%m à %H:%M')" > "$journal"
if ! nmcli --wait 40 connection up "$iphone" >/dev/null 2>&1; then dire "ÉCHEC : le Pi n'a pas trouvé le partage de l'iPhone."; exit; fi
dire "OK     connecté à l'iPhone"
ha="$(sed -n 's/^HA_URL=//p' "$module/.env")"
code=000
for _ in $(seq 10); do
  sleep 2
  code="$(curl -s -o /dev/null -m 4 -w '%{http_code}' "$ha/manifest.json" || true)"
  [ "$code" = 000 ] || break
done
nmcli -t -f NAME connection show --active | grep -qx maison && dire "OK     VPN allumé tout seul" || dire "ÉCHEC : le VPN ne s'est pas allumé"
# Une passerelle WireGuard ignore en silence ce qu'elle refuse : le moindre octet reçu prouve la poignée de main.
recu="$(cat /sys/class/net/maison/statistics/rx_bytes 2>/dev/null || echo 0)"
if [ "$recu" -gt 0 ]; then
  dire "OK     la passerelle a répondu au VPN ($recu octets reçus) : port et clés sont bons"
else
  dire "ÉCHEC : la passerelle n'a jamais répondu au VPN (0 octet reçu)."
  dire "        Pistes : port UDP non redirigé par la box, mauvaise adresse (Endpoint), ou client supprimé dans UniFi."
fi
if [ "$code" = 000 ]; then
  dire "ÉCHEC : Home Assistant injoignable."
  [ "$recu" -eq 0 ] || dire "        Le VPN marche : c'est sans doute une règle de pare-feu UniFi, entre le VPN et le réseau de Home Assistant."
else
  dire "OK     Home Assistant répond"
fi
if [ "$recu" -gt 0 ]; then
  sudo -u "$compte" "$node" -e '
    const { etatServeurs } = require(process.argv[1] + "/serveurs.js");
    const { Reglages } = require(process.argv[1] + "/reglages.js");
    etatServeurs(new Reglages(process.argv[2]).serveurs()).then((r) => r.forEach((s) => console.log(s.ok ? "OK    " : "PANNE ", s.nom, s.ok ? s.ms + " ms" : s.detail)));' "$module" "$(dirname "$journal")" >> "$journal" 2>&1
fi
curl -s -o /dev/null -m 8 https://api.anthropic.com && dire "OK     Claude joignable en direct" || dire "ÉCHEC : pas d'Internet par l'iPhone"
FIN_ESSAI
    sudo systemd-run --quiet --collect --unit=friday-essai bash "$essai" "$box" "$IPHONE" "$MODULE" "$JOURNAL" "$(id -un)" "$(command -v node)"
    echo "C'est parti. Dans deux minutes, reconnecte-toi au Pi et lance : bash $0 --resultat"
    exit 0 ;;
  --*) aide ;;
esac

CONF="$1"; shift
ADRESSE="" RESEAUX=""
while [ $# -gt 0 ]; do
  [ $# -ge 2 ] || aide
  case "$1" in --adresse) ADRESSE="$2" ;; --reseaux) RESEAUX="$2" ;; *) aide ;; esac
  shift 2
done
[ -f "$CONF" ] || { echo "Fichier $CONF introuvable."; exit 1; }
chmod 600 "$CONF"

box="$(nmcli -g GENERAL.CON-UUID device show wlan0 || true)"
nom="$(nmcli -g GENERAL.CONNECTION device show wlan0 || true)"
[ -n "$box" ] || { echo "Le Pi n'est pas en Wi-Fi."; exit 1; }
[ "$nom" != "$IPHONE" ] || { echo "Le Pi est sur le partage de l'iPhone. Lance ce script chez toi, sur le Wi-Fi de la box."; exit 1; }
sudo modprobe wireguard || { echo "Ce noyau n'a pas WireGuard : envoie-moi ce message."; exit 1; }

if [ -z "$RESEAUX" ]; then
  # Une réinstallation garde les réseaux du profil déjà en place.
  RESEAUX="$(sudo sed -n 's/^allowed-ips=//p' "$PROFIL" 2>/dev/null | tr ';' ',' || true)"
  [ -n "$RESEAUX" ] || RESEAUX="$(python3 - "$(nmcli -g IP4.ADDRESS device show wlan0 | sed -n 1p | cut -d'|' -f1 | tr -d ' ')" "$(sed -n 's/^HA_URL=//p' "$MODULE/.env" 2>/dev/null || true)" <<'FIN_RESEAUX'
import ipaddress, sys, urllib.parse
reseaux = []
for a in (sys.argv[1], f"{urllib.parse.urlsplit(sys.argv[2]).hostname}/24"):
    try:
        r = ipaddress.ip_network(a, strict=False)
    except ValueError:
        continue  # Home Assistant désigné par un nom, ou pas encore installé
    if r.version == 4 and r.is_private and r not in reseaux:
        reseaux.append(r)
print(",".join(map(str, reseaux)))
FIN_RESEAUX
)"
  [ -n "$RESEAUX" ] || { echo "Réseaux de la maison inconnus : donne-les avec --reseaux 192.168.1.0/24"; exit 1; }
  echo "Réseaux joignables par le VPN : ${RESEAUX%,}. Pour en choisir d'autres : --reseaux"
fi

neuf="$(mktemp)"; trap 'rm -f "$neuf"' EXIT
python3 - "$CONF" "$ADRESSE" "$RESEAUX" > "$neuf" <<'FIN_PYTHON'
import base64, ipaddress, re, sys, uuid
fichier, adresse, reseaux = sys.argv[1:]
sections, courante = {}, None
for ligne in open(fichier, encoding="utf-8-sig"):
    ligne = ligne.split("#")[0].strip()
    if re.fullmatch(r"\[\w+\]", ligne):
        courante = ligne[1:-1].lower()
        if courante in sections:
            sys.exit("Ce fichier a plusieurs serveurs : prends celui du client créé dans UniFi.")
        sections[courante] = {}
    elif "=" in ligne and courante:
        cle, valeur = ligne.split("=", 1)
        cle = cle.strip().lower()
        ancienne = sections[courante].get(cle)
        sections[courante][cle] = f"{ancienne},{valeur.strip()}" if ancienne else valeur.strip()

def cle_valide(nom, valeur):
    try:
        assert len(base64.b64decode(valeur, validate=True)) == 32
    except Exception:
        sys.exit(f"{nom} absente ou abîmée : retélécharge le fichier dans UniFi.")
    return valeur

i, p = sections.get("interface", {}), sections.get("peer", {})
privee = cle_valide("Clé privée (PrivateKey)", i.get("privatekey", ""))
publique = cle_valide("Clé publique (PublicKey)", p.get("publickey", ""))
partagee = cle_valide("Clé partagée (PresharedKey)", p["presharedkey"]) if p.get("presharedkey") else ""
point = adresse or p.get("endpoint", "")
m = re.fullmatch(r"\[?([^\s\[\];]+?)\]?:(\d{1,5})", point)
if not m or not 0 < int(m[2]) < 65536:
    sys.exit("Adresse de la passerelle incomprise. Donne-la avec --adresse IP_PUBLIQUE:51820")
try:
    if not ipaddress.ip_address(m[1]).is_global:
        sys.exit(f"UniFi a mis {m[1]}, une adresse privée : ta passerelle est derrière une box.\n"
                 f"1. Dans la box, redirige le port UDP {m[2]} vers {m[1]}.\n"
                 f"2. Relance avec l'adresse Internet de la box : --adresse IP_PUBLIQUE:{m[2]}")
except ValueError:
    pass  # un nom, comme maison.exemple.fr
try:
    adresses = [ipaddress.ip_interface(a.strip()) for a in i.get("address", "").split(",") if a.strip()]
    permis = [ipaddress.ip_network(r.strip()) for r in reseaux.split(",") if r.strip()]
except ValueError as e:
    sys.exit(f"Réseau incompris : {e}")
v4 = [a for a in adresses if a.version == 4]
if not v4 or not permis:
    sys.exit("Il manque l'adresse du client (Address) ou les réseaux de la maison.")
if any(not r.is_private or r.version != 4 or r.prefixlen < 8 for r in permis):
    sys.exit("--reseaux n'accepte que des réseaux privés, par exemple 192.168.1.0/24")

print(f"""[connection]
id=maison
uuid={uuid.uuid4()}
type=wireguard
interface-name=maison
autoconnect=false

[wireguard]
private-key={privee}
""" + (f"mtu={int(i['mtu'])}\n" if i.get("mtu", "").isdigit() else "") + f"""
[wireguard-peer.{publique}]
endpoint={point}
""" + (f"preshared-key={partagee}\npreshared-key-flags=0\n" if partagee else "") + f"""allowed-ips={''.join(f'{r};' for r in permis)}

[ipv4]
method=manual
""" + "".join(f"address{n}={a.ip}/32\n" for n, a in enumerate(v4, 1)) + """never-default=true

[ipv6]
method=disabled""")
FIN_PYTHON

sudo nmcli connection delete maison >/dev/null 2>&1 || true
sudo install -o root -g root -m 600 "$neuf" "$PROFIL"
sudo nmcli connection load "$PROFIL"
nmcli -t -f NAME,TYPE connection show | grep -qx 'maison:wireguard' || { echo "Le Pi refuse cette connexion : envoie-moi ce message, sans le contenu du fichier."; exit 1; }

sudo tee "$RELAIS" >/dev/null <<FIN_RELAIS
#!/bin/bash
# Friday : allume le VPN « maison » hors du Wi-Fi de la maison, l'éteint au retour. Créé par dehors.sh.
[ "\$1" = wlan0 ] && [ "\$2" = up ] || exit 0
if [ "\$CONNECTION_UUID" = "$box" ]; then
  nmcli --wait 0 connection down maison 2>/dev/null
else
  nmcli --wait 0 connection up maison
fi
exit 0
FIN_RELAIS
sudo chown root:root "$RELAIS"
sudo chmod 755 "$RELAIS"
sudo systemctl enable --now NetworkManager-dispatcher.service >/dev/null 2>&1 || true
noter_dns

echo "Installé. Ici, sur « $nom », le VPN reste éteint ; partout ailleurs, il s'allume tout seul."
echo "Essaie-le avec l'iPhone à côté du Pi : bash $0 --essai"
echo "Si l'essai est bon, efface le fichier de la clé : rm $CONF"
