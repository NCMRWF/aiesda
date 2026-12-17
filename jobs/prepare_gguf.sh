#!/usr/bin/env bash
set -u

STAGE="${1:-all}"

WORK_TMPDIR="${TMPDIR:-${HOME}/tmpFldr}"
ARCHIVE_DIR="${HOME}/archive"
HF_DL_DIR="${WORK_TMPDIR}/hf-dl"
HF_VENV_DIR="${HF_DL_DIR}/.venv"
HF_MODEL_REPO="Qwen/Qwen3-14B"
HF_MODEL_DIR="${WORK_TMPDIR}/qwen3-14b-hf"

GGUF_VENV_DIR="${WORK_TMPDIR}/gguf-venv"
LLAMA_CPP_DIR="${HOME}/packages/llama.cpp"

MODEL_DIR="${ARCHIVE_DIR}/models"
GGUF_FILE="${MODEL_DIR}/qwen3-14b-f16.gguf"
MODELFILE_PATH="${MODEL_DIR}/Modelfile"
MODEL_NAME="qwen3:14b"
OLLAMA_URL="http://127.0.0.1:11434"
CHATBOT_SCRIPT="../scripts/chatbot.py"

log_msg() {
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*"
}

run_download() {
  log_msg "Stage [download]: Preparing workspace in ${WORK_TMPDIR}"
  mkdir -p "${HF_DL_DIR}" "${HF_MODEL_DIR}"
  cd "${HF_DL_DIR}" || return 1

  if command -v module >/dev/null 2>&1; then
    module load python/3.12.5 2>/dev/null || true
  fi

  if [ ! -d "${HF_VENV_DIR}" ]; then
    python3 -m venv "${HF_VENV_DIR}" || return 1
  fi

  # shellcheck disable=SC1091
  source "${HF_VENV_DIR}/bin/activate" || return 1
  unset PYTHONPATH

  python3 -m pip install --no-user --upgrade pip || { deactivate; return 1; }
  python3 -m pip install --no-user "huggingface_hub[cli]" || { deactivate; return 1; }

  hf download "${HF_MODEL_REPO}" --local-dir "${HF_MODEL_DIR}"
  local dl_status=$?

  deactivate 2>/dev/null || true

  if [ "${dl_status}" -ne 0 ]; then
    log_msg "ERROR: Hugging Face download failed."
    return 1
  fi

  ls -lh "${HF_MODEL_DIR}"
}

run_convert() {
  log_msg "Stage [convert]: Setting up gguf-venv in ${GGUF_VENV_DIR}"
  mkdir -p "${MODEL_DIR}"

  if [ ! -f "${HF_MODEL_DIR}/config.json" ]; then
    log_msg "ERROR: Missing ${HF_MODEL_DIR}/config.json. Stage real Hugging Face weights first (do not use qwen/0.24.4 CLI)."
    return 1
  fi

  if command -v module >/dev/null 2>&1; then
    module load python/3.12.5 2>/dev/null || true
  fi

  if [ ! -d "${GGUF_VENV_DIR}" ]; then
    python3 -m venv "${GGUF_VENV_DIR}" || return 1
  fi

  # shellcheck disable=SC1091
  source "${GGUF_VENV_DIR}/bin/activate" || return 1
  unset PYTHONPATH

  python3 -m pip install --no-user --upgrade pip || { deactivate; return 1; }
  python3 -m pip install --no-user -r "${LLAMA_CPP_DIR}/requirements/requirements-convert_hf_to_gguf.txt" || { deactivate; return 1; }

  python3 "${LLAMA_CPP_DIR}/convert_hf_to_gguf.py" \
    "${HF_MODEL_DIR}" \
    --outfile "${GGUF_FILE}" \
    --outtype f16
  local conv_status=$?

  deactivate 2>/dev/null || true

  if [ "${conv_status}" -ne 0 ] || [ ! -s "${GGUF_FILE}" ]; then
    log_msg "ERROR: GGUF conversion failed or produced an empty file at ${GGUF_FILE}."
    return 1
  fi

  ls -lh "${GGUF_FILE}"
}

run_register() {
  log_msg "Stage [register]: Checking Ollama daemon at ${OLLAMA_URL}"
  mkdir -p "${MODEL_DIR}"

  if command -v module >/dev/null 2>&1; then
    module load ollama/0.34.4 2>/dev/null || true
  fi

  if ! python3 -c "import urllib.request; urllib.request.urlopen('${OLLAMA_URL}/api/version', timeout=3)" >/dev/null 2>&1; then
    log_msg "ERROR: Ollama is not reachable at ${OLLAMA_URL}. Start it first or check your tunnel/host."
    return 1
  fi

  if [ ! -s "${GGUF_FILE}" ]; then
    log_msg "ERROR: GGUF file not found or empty at ${GGUF_FILE}."
    return 1
  fi

  cat <<EOF > "${MODELFILE_PATH}"
FROM ${GGUF_FILE}
EOF

  ollama create "${MODEL_NAME}" -f "${MODELFILE_PATH}" || return 1
  ollama list
}

run_cleanup() {
  log_msg "Stage [cleanup]: Removing temporary download and conversion environments under ${WORK_TMPDIR}"
  rm -rf "${HF_VENV_DIR}" "${HF_DL_DIR}" "${GGUF_VENV_DIR}"
  ls -lh "${MODEL_DIR}" 2>/dev/null || true
}

case "${STAGE}" in
  download)
    run_download
    ;;
  convert)
    run_convert
    ;;
  register)
    run_register
    ;;
  cleanup)
    run_cleanup
    ;;
  all)
    run_download && run_convert && run_register
    ;;
  *)
    echo "Usage: $0 {download|convert|register|cleanup|all}"
    exit 1
    ;;
esac


