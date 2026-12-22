#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${VERSION:-3.14}"
TARGET="${TARGET:-linux-x86_64}"
RUNS="${RUNS:-21}"
EXISTING_ROOT="${SNUGPY_EXISTING_ROOT:-${ROOT_DIR}}"
OUTPUT="${1:-${ROOT_DIR}/results/v${VERSION}.9/jit-benchmark.json}"
REPORT="${2:-${ROOT_DIR}/results/v${VERSION}.9/jit-report.md}"

if ! command -v conda >/dev/null 2>&1; then
	# shellcheck source=/dev/null
	source "${HOME}/miniforge3/etc/profile.d/conda.sh"
fi
CONDA_BASE="$(conda info --base)"
# shellcheck source=/dev/null
source "${CONDA_BASE}/etc/profile.d/conda.sh"
conda activate snugpy-build

export PYTHONPATH="${ROOT_DIR}${PYTHONPATH:+:${PYTHONPATH}}"
extra=()
for profile in baseline size; do
	prefix="${EXISTING_ROOT}/out/v${VERSION}.9/${TARGET}/${profile}"
	if [[ -d "${prefix}" ]]; then
		extra+=(--extra-target "existing-${profile}=${prefix}")
	fi
done

"${CONDA_BASE}/envs/snugpy-build/bin/python" \
	"${ROOT_DIR}/scripts/jit_bench.py" \
	--root "${ROOT_DIR}" \
	--profiles "baseline,size,jit,jit-size" \
	--runs "${RUNS}" \
	--agent-runs "${RUNS}" \
	--output "${OUTPUT}" \
	"${extra[@]}"

"${CONDA_BASE}/envs/snugpy-build/bin/python" \
	"${ROOT_DIR}/scripts/jit_report.py" \
	"${OUTPUT}" \
	--build-root "${ROOT_DIR}" \
	--existing-root "${EXISTING_ROOT}" \
	--torch-root "${ROOT_DIR}/results/v${VERSION}.9/jit-logs" \
	--output "${REPORT}"
