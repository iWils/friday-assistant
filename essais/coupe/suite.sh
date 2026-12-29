N=$1; V=$2; NIV=$3; shift 3; mkdir -p run/$N/me; cp run/rien/me/echo.npz run/$N/me/; timeout 60 ./lance.sh $N $V $NIV "$@"
echo "=== $N"; cat run/$N/journal; grep -E "coupe|ecoute|rror" run/$N/log | tail -n +6 | grep -v cairosvg
