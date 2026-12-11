#!/usr/bin/env bash
# Everything that must be downloaded WHILE ONLINE, before the demo.
# Nothing here is needed for AI_MODE=mock.
#
#   scripts/download_models.sh
set -euo pipefail
cd "$(dirname "$0")/.."

VOICES_DIR="${PIPER_VOICES_DIR:-./data/voices}"
mkdir -p "$VOICES_DIR"

echo "== 1/4  python packages for live mode (pulls PyTorch, ~2 GB)"
if command -v uv >/dev/null; then
  uv pip install --python brain/.venv/bin/python -r brain/requirements-models.txt
else
  brain/.venv/bin/python -m pip install -q -r brain/requirements-models.txt
fi

echo "== 2/4  Lemonade models"
echo "   verify the exact names first:  lemonade list"
for model in \
  "Qwen3.5-9B-GGUF" \
  "Qwen3.5-4B-GGUF" \
  "Whisper-Large-v3-Turbo"
do
  echo "   lemonade pull $model"
  lemonade pull "$model" || echo "   !! '$model' not pulled - check the name with 'lemonade list'"
done

echo "== 3/4  Piper voices -> $VOICES_DIR"
for voice in \
  de_DE-thorsten-medium \
  en_US-lessac-medium \
  ar_JO-kareem-medium \
  tr_TR-dfki-medium \
  uk_UA-ukrainian_tts-medium \
  ru_RU-irina-medium \
  pl_PL-gosia-medium
do
  if [ -f "$VOICES_DIR/$voice.onnx" ]; then
    echo "   $voice already there"
    continue
  fi
  echo "   $voice"
  brain/.venv/bin/python -m piper.download_voices "$voice" --download-dir "$VOICES_DIR" \
    || echo "   !! download helper failed - check 'python -m piper.download_voices --help'"
done

echo "== 4/4  warm up the embedding model"
PYTHONPATH=brain EMBED_BACKEND=live brain/.venv/bin/python - <<'PY'
from app.ai import embed
print("embedding dim:", embed.embed_query(["warmup"]).shape)
PY

echo
echo "Done. Switch AI_MODE=live in .env, then:"
echo "  PYTHONPATH=brain brain/.venv/bin/python -m app.kb.ingest data/kb   # re-embed with the real model"
echo "  brain/.venv/bin/python scripts/check_env.py"
