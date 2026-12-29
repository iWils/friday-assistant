#!/bin/bash
# lance.sh NOM voix.wav niveau [VAR=val...]
N=$1; V=$2; NIV=$3; shift 3; export T=/tmp/w/essai/run/$N; mkdir -p $T/me $T/joue; : > $T/journal
cp /tmp/w/sim/me/* $T/me/ 2>/dev/null
/tmp/w/sim/v/bin/python - "$V" $NIV $T <<'P'
import sys,subprocess,numpy as np,json
x=np.concatenate([np.frombuffer(subprocess.run(["/usr/bin/sox",f,"-r","16000","-c","1","-t","raw","-e","signed","-b","16","-"],capture_output=True).stdout,np.int16).astype(float) for f in sys.argv[1].split(",")])
x*=float(sys.argv[2])/np.sqrt(np.mean(x[np.abs(x)>300]**2)); np.clip(x,-32767,32767).astype(np.int16).tofile(sys.argv[3]+"/voix.raw"); json.dump(0,open(sys.argv[3]+"/voix.json","w"))
P
printf '#!/bin/bash\nexec /tmp/w/sim/v/bin/python '$T'/me/ecoute.py\n' > $T/ecouter; chmod +x $T/ecouter
cd /tmp/w/bot; env PATH=/tmp/w/essai/bin:$PATH HOME=$T MOT_EVEIL_DOSSIER=$T/me COUPE_PYTHON=/tmp/w/sim/v/bin/python WAKE_WORD_ENABLED=true WAKE_WORD_PYTHON_PATH=$T/ecouter WAKE_WORD_IDLE_TIMEOUT_SEC=15 WAKE_WORD_RECORD_MAX_SEC=20 ALSA_INPUT_DEVICE=FAUXMIC ALSA_OUTPUT_DEVICE=HP ASR_SERVER=parakeet LLM_SERVER=anthropic ANTHROPIC_BASE_URL=http://127.0.0.2:9 ANTHROPIC_API_KEY=x TTS_SERVER=piper-http PIPER_HTTP_HOST=127.0.0.2 SARAH=/tmp/w/sim/sarah "$@" node dist/essai-coupe.js > $T/log 2>&1
