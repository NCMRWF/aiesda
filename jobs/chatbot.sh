#!/usr/bin/env bash
SELF=$(realpath ${0})
HOST=$(hostname)
export JOBSDIR=${SELF%/*}
export PKG_HOME=${SELF%/jobs/*}
export PKG_NAME=${PKG_HOME##*/}
set -u

MODEL_NAME="${MODEL_NAME:-qwen3:14b}"
OLLAMA_PORT="${OLLAMA_PORT:-11434}"
OLLAMA_URL="${OLLAMA_URL:-http://127.0.0.1:${OLLAMA_PORT}}"
ARCHIVE_MODEL_DIR="${HOME:-$PWD}/archive/models"
TMP_WORK_DIR="${TMPDIR}"
PBSJOBSDIR="${TMP_WORK_DIR}/pbsjobs"
PBS_SCRIPT="${PBSJOBSDIR}/ollama_qwen3_14b.pbs"
REGISTRY_DIR="${TMPDIR}/registry"
REGISTRY_FILE="${REGISTRY_DIR}/ollama_qwen3_14b.endpoint"
LOG_DIR="${TMP_WORK_DIR}/logs/ollama_qwen3_14b"
mkdir -p "${TMP_WORK_DIR}"
mkdir -p "${LOG_DIR}"
mkdir -p "${REGISTRY_DIR}"
##################################################################################
PBS_QUEUE="${PBS_QUEUE:-gpu}"
PBS_WALLTIME="${PBS_WALLTIME:-04:00:00}"
PBS_SELECT="${PBS_SELECT:-1:ncpus=8:ngpus=1}"
PBS_JOB_NAME="${PBS_JOB_NAME:-ollama_qwen3_14b}"
PBS_LOG_DIR="${PBS_LOG_DIR:-${LOG_DIR}/pbslogs/${PBS_JOB_NAME}}"

mkdir -p "$(dirname "${PBS_SCRIPT}")" "${PBS_LOG_DIR}"

cat > "${PBS_SCRIPT}" <<EOF
#!/usr/bin/env bash
#PBS -N ${PBS_JOB_NAME}
#PBS -q ${PBS_QUEUE}
#PBS -l walltime=${PBS_WALLTIME}
#PBS -l select=${PBS_SELECT}
#PBS -j n
#PBS -o ${PBS_LOG_DIR}/
#PBS -e ${PBS_LOG_DIR}/

set -u

MODEL_NAME="${MODEL_NAME}"
ARCHIVE_MODEL_DIR="${ARCHIVE_MODEL_DIR}"
TMP_WORK_DIR="${TMP_WORK_DIR}"
OLLAMA_PORT="${OLLAMA_PORT}"
REGISTRY_DIR="${REGISTRY_DIR}"
REGISTRY_FILE="${REGISTRY_FILE}"

LOG_DIR="\${TMPDIR:-/tmp}/logs"
mkdir -p "\${LOG_DIR}"
LOG_FILE="\${LOG_DIR}/ollama_\${PBS_JOBID:-local}.log"

if command -v module >/dev/null 2>&1; then
  module load ollama/0.34.4 2>/dev/null || true
fi

export OLLAMA_HOST="0.0.0.0:${OLLAMA_PORT}"
export OLLAMA_MODELS="\${TMPDIR:-/tmp}/ollama_models"
mkdir -p "\${OLLAMA_MODELS}"

nohup ollama serve > "\${LOG_FILE}" 2>&1 &
OLLAMA_PID=\$!

cleanup() {
  if kill -0 "\${OLLAMA_PID}" 2>/dev/null; then
    kill "\${OLLAMA_PID}" 2>/dev/null || true
    wait "\${OLLAMA_PID}" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

# Wait for Ollama HTTP API to come up
READY=0
for _ in \$(seq 1 60); do
  if ! kill -0 "\${OLLAMA_PID}" 2>/dev/null; then
    echo "Error: ollama serve exited prematurely; see \${LOG_FILE}" >&2
    exit 1
  fi
  if curl -sf "http://127.0.0.1:${OLLAMA_PORT}/api/tags" >/dev/null 2>&1; then
    READY=1
    break
  fi
  sleep 2
done

if [ "\${READY}" -ne 1 ]; then
  echo "Error: ollama serve did not become ready in time; see \${LOG_FILE}" >&2
  exit 1
fi

# Register the model if Modelfile was prepared
if [ -s "${TMP_WORK_DIR}/Modelfile" ]; then
  ollama create "${MODEL_NAME}" -f "${TMP_WORK_DIR}/Modelfile"
fi

# Publish endpoint details for chatbot.sh on the login node
EXEC_HOST="\$(hostname -f 2>/dev/null || hostname)"
mkdir -p "${REGISTRY_DIR}"
cat > "${REGISTRY_FILE}.tmp.\$\$" <<INNER_EOF
MODEL_NAME="${MODEL_NAME}"
OLLAMA_HOST="\${EXEC_HOST}"
OLLAMA_PORT="${OLLAMA_PORT}"
OLLAMA_URL="http://\${EXEC_HOST}:${OLLAMA_PORT}"
INNER_EOF
mv "${REGISTRY_FILE}.tmp.\$\$" "${REGISTRY_FILE}"

wait "\${OLLAMA_PID}"

EOF


##################################################################################
if command -v module >/dev/null 2>&1; then
  module load ollama/0.34.4 2>/dev/null || true
fi

if [ ! -f "${PBS_SCRIPT}" ]; then
  echo "Error: PBS script not found at ${PBS_SCRIPT}" >&2
  exit 1
fi


# Submit the PBS job
if command -v qsub >/dev/null 2>&1; then
    PBS_JOBID=$(qsub "${PBS_SCRIPT}")
    echo "Submitted PBS job: ${PBS_JOBID} (using ${PBS_SCRIPT})"
else
    echo "Warning: qsub not found; cannot submit ${PBS_SCRIPT}" >&2
fi

LOG_FILE="${LOG_DIR}/ollama_${PBS_JOBID:-local}.log"

if [ -s "${ARCHIVE_MODEL_DIR}/qwen3-14b-f16.gguf" ]; then
  MODELFILE_PATH="${TMP_WORK_DIR}/Modelfile"
  cat <<EOF > "${MODELFILE_PATH}"
FROM ${ARCHIVE_MODEL_DIR}/qwen3-14b-f16.gguf
EOF
fi

REGISTRY_FILE="${REGISTRY_DIR}/ollama_qwen3_14b.endpoint"
WAIT_TIMEOUT="${WAIT_TIMEOUT:-120}"
POLL_INTERVAL="${POLL_INTERVAL:-2}"

elapsed=0
while [ ! -s "${REGISTRY_FILE}" ]; do
  if [ "${elapsed}" -ge "${WAIT_TIMEOUT}" ]; then
    echo "Error: Timed out after ${WAIT_TIMEOUT}s waiting for registry file: ${REGISTRY_FILE}" >&2
    exit 1
  fi

  # Optional: fail fast if a submitted job ID is no longer active in qstat
  if [ -n "${JOB_ID:-}" ] && command -v qstat >/dev/null 2>&1; then
    if ! qstat "${JOB_ID}" >/dev/null 2>&1; then
      echo "Error: PBS job ${JOB_ID} is no longer active before ${REGISTRY_FILE} was created." >&2
      exit 1
    fi
  fi

  sleep "${POLL_INTERVAL}"
  elapsed=$((elapsed + POLL_INTERVAL))
done

qstat -u "$USER"
ollama ps

HPC_USER="${USER:-$(id -un)}"
SESSION_DIR="${TMPDIR}/aiesda_sessions/${HPC_USER}"
SESSION_FILE="${SESSION_DIR}/session_${HPC_USER}_default.jsonl"
mkdir -p "${SESSION_DIR}"
chmod 700 "${SESSION_DIR}" 2>/dev/null || true
ls -lrt ${SESSION_FILE}

# shellcheck disable=SC1090
source "${REGISTRY_FILE}"
OLLAMA_PORT="${OLLAMA_PORT:-11434}"
OLLAMA_HOST="${OLLAMA_HOST:-127.0.0.1}"
if [ ! -n "${OLLAMA_URL}" ]; then
  OLLAMA_URL="http://${OLLAMA_HOST}:${OLLAMA_PORT}"
fi

python3 "${PKG_HOME}/scripts/chatbot.py" --model "${MODEL_NAME}" --ollama-url "${OLLAMA_URL}" --user "${HPC_USER}" --session-file "${SESSION_FILE}"

##################################################################################
cleanup_after_session() {
  local rc=$?

  if [ -n "${PBS_JOBID:-}" ] && command -v qdel >/dev/null 2>&1; then
    qdel "${PBS_JOBID}" >/dev/null 2>&1 || true
  fi

  if [ -n "${REGISTRY_FILE:-}" ]; then
    rm -f "${REGISTRY_FILE}"
  fi

  if [ -n "${MODELFILE_PATH:-}" ]; then
    rm -f "${MODELFILE_PATH}"
  fi

  if [ -n "${SESSION_FILE:-}" ]; then
    if [ -f "${SESSION_FILE}" ]; then
      echo "Session context preserved at: ${SESSION_FILE}"
    else
      echo "Session context path configured at: ${SESSION_FILE} (but file is not created yet)"
    fi
  fi

  return "${rc}"
}

cleanup_after_session

##################################################################################


