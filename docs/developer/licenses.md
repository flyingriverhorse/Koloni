# Licenses

KOLONİ, backend and frontend, is under the **GNU Affero General Public License, version 3 or later**
(AGPL-3.0-or-later): see `LICENSE` and `NOTICE` in the repository. `COMMERCIAL-LICENSE.md` says what the AGPL asks and how
to ask for a commercial license. Contributions come under `CLA.md`.

## What KOLONİ includes

`THIRD-PARTY-NOTICES.md` lists every third-party package KOLONİ ships, with its licence text: the page's packages and
fonts, the Python packages and other assets. `scripts/notices.py` writes it; run it again after `npm ci`. Its last section
names the packages whose licences need a closer look.

| Also included | Licence |
|---|---|
| The model catalogue (`app/llm/models_dev.json`), from models.dev | MIT |
| The draw.io viewer (`frontend/public/drawio/`), unchanged. A script of KOLONİ's keeps it from loading anything from outside | Apache 2.0 |
| IBM Plex, the page's font | SIL Open Font License |
| A part of three.js (`pages/assets/three/three.js`). It draws the hive on the Memory page | MIT |

## What it downloads when you ask

These are not shipped with KOLONİ:

| For [Voice](../use/voice.md) | From | Licence |
|---|---|---|
| Whisper turbo and the Silero voice detector | GitHub, `k2-fsa/sherpa-onnx` | MIT |
| Supertonic 3, the reading voice | GitHub, `k2-fsa/sherpa-onnx` | OpenRAIL-M, which **limits what the voice may be used for** |
| Whisper for the graphics card | Hugging Face, `ggerganov/whisper.cpp` | MIT |
| KOLONİ's library for the graphics card (`app/voice/card/`), with whisper.cpp in it | KOLONİ's releases on GitHub | whisper.cpp: MIT |

What runs the first two, sherpa-onnx (Apache 2.0), is a Python package.
