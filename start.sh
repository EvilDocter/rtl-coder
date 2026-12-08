#!/usr/bin/env bash
set -e

# If no external Ollama URL or Gemini API key is provided,
# start Ollama locally inside the container and ensure qwen2.5-coder:1.5b is pulled.
if [ -z "${GEMINI_API_KEY:-}" ] && [ -z "${GATEWAY_OLLAMA_BASE_URL:-}" ]; then
  export GATEWAY_OLLAMA_BASE_URL="http://127.0.0.1:11434"
  ollama serve >/tmp/ollama.log 2>&1 &
  for i in $(seq 1 30); do
    if curl -sf http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
      break
    fi
    sleep 1
  done
  if ! ollama list | grep -q "qwen2.5-coder:1.5b"; then
    ollama pull qwen2.5-coder:1.5b
  fi
fi

exec python cli.py serve --host 0.0.0.0 --port "${PORT:-7860}"
