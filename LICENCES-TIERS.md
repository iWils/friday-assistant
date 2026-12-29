# Licences des projets utilisés

Le code de ce dépôt est sous [GPL-3.0](LICENSE), comme le chatbot de PiSugar qu'il modifie. Ce fichier note ce qui a une autre licence. Relevé le 29 décembre 2026, à titre d'information : ce n'est pas un avis juridique.

## Dans ce dépôt

| Fichier | Origine | Licence |
| --- | --- | --- |
| `pi/cerveau/corriger.py` | Contient des lignes de [whisplay-ai-chatbot](https://github.com/PiSugar/whisplay-ai-chatbot) | GPL-3.0 |
| `pi/mot-eveil/friday.npz`, `pi/coupe/oreille.npz`, `entrainement/mot-eveil/hey-friday/final.npz` | Modèles entraînés pour Friday, avec les données ci-dessous | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/deed.fr), donc **pas d'usage commercial** |

Les modèles `.npz` ne sont pas sous GPL, car une partie des sons de leur entraînement est réservée à un usage non commercial.

## Données d'entraînement

Aucun de ces sons n'est dans le dépôt.

| Données | Licence |
| --- | --- |
| [ESC-50](https://github.com/karolpiczak/ESC-50), bruits | CC BY-NC 3.0 |
| [Multilingual Spoken Words Corpus](https://huggingface.co/datasets/MLCommons/ml_spoken_words), mots | CC BY 4.0 |
| [FLEURS](https://huggingface.co/datasets/google/fleurs), phrases | CC BY 4.0 |
| [Voix Piper](https://huggingface.co/rhasspy/piper-voices), appels de synthèse | D'après leurs fiches : Siwis et LibriTTS-R, CC BY 4.0 ; UPMC, CC BY-SA 4.0 ; Gilles, CC0 ; Miro, CC BY-NC-SA 4.0 ; Tom, AGPL-3.0. MLS : [corpus](https://www.openslr.org/94/) en CC BY 4.0, fiche de la voix non consultée |
| [Supertonic 3](https://github.com/supertone-inc/supertonic), voix de synthèse | OpenRAIL-M |

## Téléchargé ou installé par les scripts

| Projet | Rôle | Licence |
| --- | --- | --- |
| [whisplay-ai-chatbot](https://github.com/PiSugar/whisplay-ai-chatbot) | Le chatbot | GPL-3.0 |
| [Whisplay](https://github.com/PiSugar/Whisplay) | Pilotes de l'écran et du son | Apache 2.0 |
| [openWakeWord](https://github.com/dscripka/openWakeWord) | Calcul des empreintes du son pour « Hey Friday » | Code : Apache 2.0. Modèles fournis : CC BY-NC-SA 4.0 |
| [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) | Fait tourner la voix et l'écoute | Apache 2.0 |
| [Supertonic 3](https://github.com/supertone-inc/supertonic) | Voix Sarah | Code : MIT. Modèle : OpenRAIL-M |
| [Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) | Écoute sur le VPS | CC BY 4.0 |
| Kroko français (2025-08-06) | Écoute de secours sur le Pi | Pas clairement indiquée : non fourni ici, le script le télécharge. À vérifier avant tout usage autre que personnel |
| [edge-tts](https://github.com/rany2/edge-tts) | Voix Eloise, Denise et Henri | LGPL-3.0 (un fichier sous MIT). Le service de Microsoft n'est pas officiellement ouvert |
