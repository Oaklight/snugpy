#!/usr/bin/env bash
set -uo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${VERSION:-3.14}"
TARGET="${TARGET:-linux-x86_64}"
RUNS="${RUNS:-21}"
PROFILES=(baseline size jit jit-size)
SKIP_BUILD=false
SKIP_EXISTING=false

usage() {
	cat <<'EOF'
Usage: scripts/jit-matrix.sh [--runs 21] [--jobs 32] [--skip-build] [--skip-existing]

Builds baseline, size, jit, and jit-size with at most 32 jobs. JIT builds
use an isolated LLVM 19 toolchain. Then runs smoke checks, JIT regression
tests, headless/nano packaging, standard metrics, and the JIT benchmark.
EOF
}

while [[ $# -gt 0 ]]; do
	case "$1" in
	--runs)
		RUNS="$2"
		shift 2
		;;
	--jobs)
		JOBS="$2"
		shift 2
		;;
	--skip-build)
		SKIP_BUILD=true
		shift
		;;
	--skip-existing)
		SKIP_EXISTING=true
		shift
		;;
	-h | --help)
		usage
		exit 0
		;;
	*)
		echo "unknown argument: $1" >&2
		usage >&2
		exit 2
		;;
	esac
done

if [[ -z "${JOBS:-}" ]]; then
	JOBS="$(nproc 2>/dev/null || echo 1)"
fi
if ((JOBS > 32)); then
	JOBS=32
fi
if ((JOBS < 1)); then
	JOBS=1
fi

if ! command -v conda >/dev/null 2>&1; then
	# shellcheck source=/dev/null
	source "${HOME}/miniforge3/etc/profile.d/conda.sh"
fi
CONDA_BASE="$(conda info --base)"
# shellcheck source=/dev/null
source "${CONDA_BASE}/etc/profile.d/conda.sh"
conda activate snugpy-build

export SNUGPY_JIT_TOOLS_PREFIX="${SNUGPY_JIT_TOOLS_PREFIX:-/tmp/snugpy-jit-tools}"
if ! "${ROOT_DIR}/scripts/jit-toolchain.sh" "${SNUGPY_JIT_TOOLS_PREFIX}"; then
	exit 1
fi
export PYTHONPATH="${ROOT_DIR}${PYTHONPATH:+:${PYTHONPATH}}"

LOG_DIR="${ROOT_DIR}/results/v${VERSION}.9/jit-logs"
mkdir -p "${LOG_DIR}"
status=0

for profile in "${PROFILES[@]}"; do
	prefix="${ROOT_DIR}/out/v${VERSION}.9/${TARGET}/${profile}"
	echo "=== ${VERSION} ${profile} ${TARGET} ==="
	if [[ "${SKIP_BUILD}" != true ]]; then
		if [[ "${SKIP_EXISTING}" == true && -x "${prefix}/bin/python3.14" ]]; then
			echo "build skipped: ${prefix} already exists"
		else
			if ! PATH="${SNUGPY_JIT_TOOLS_PREFIX}/bin:${CONDA_BASE}/envs/snugpy-build/bin:${PATH}" \
				"${CONDA_BASE}/envs/snugpy-build/bin/python" \
				-m snugpy_build.cli build "${VERSION}" "${profile}" "${TARGET}" \
				--jobs "${JOBS}" >"${LOG_DIR}/${profile}-build.log" 2>&1; then
				echo "build failed: ${profile}" >&2
				status=1
				continue
			fi
		fi
	fi
	if [[ ! -x "${prefix}/bin/python3.14" ]]; then
		echo "missing interpreter: ${prefix}/bin/python3.14" >&2
		status=1
		continue
	fi

	if ! "${CONDA_BASE}/envs/snugpy-build/bin/python" \
		-m snugpy_build.cli test "${VERSION}" "${profile}" "${TARGET}" \
		--smoke --no-zerodep >"${LOG_DIR}/${profile}-test.log" 2>&1; then
		echo "smoke test reported failure: ${profile} (see ${LOG_DIR}/${profile}-test.log)"
		status=1
	fi

	if [[ "${profile}" == jit || "${profile}" == jit-size ]]; then
		if ! PYTHON_JIT=1 "${prefix}/bin/python3.14" -c \
			'import sys; assert sys._jit.is_available(); assert sys._jit.is_enabled(); print("jit available and enabled")' \
			>"${LOG_DIR}/${profile}-jit-activation.log" 2>&1; then
			echo "JIT activation failed: ${profile}" >&2
			status=1
		fi
		if ! PYTHON_JIT=0 "${prefix}/bin/python3.14" -c \
			'import sys; assert sys._jit.is_available(); assert not sys._jit.is_enabled(); print("jit disabled by PYTHON_JIT=0")' \
			>>"${LOG_DIR}/${profile}-jit-activation.log" 2>&1; then
			echo "JIT disable control failed: ${profile}" >&2
			status=1
		fi
		if ! PYTHON_JIT=1 "${prefix}/bin/python3.14" -m test test_sys \
			-m TestSysJIT -v >"${LOG_DIR}/${profile}-test-sys-jit.log" 2>&1; then
			echo "CPython TestSysJIT failed: ${profile}" >&2
			status=1
		fi
		if ! PYTHON_JIT=1 "${prefix}/bin/python3.14" -m test test_optimizer \
			-j2 >"${LOG_DIR}/${profile}-test-optimizer.log" 2>&1; then
			echo "CPython test_optimizer failed: ${profile}" >&2
			status=1
		fi
	fi

	if ! "${CONDA_BASE}/envs/snugpy-build/bin/python" \
		-m snugpy_build.cli package "${VERSION}" "${profile}" "${TARGET}" \
		--distribution headless --distribution nano \
		>"${LOG_DIR}/${profile}-package.log" 2>&1; then
		echo "packaging reported failure: ${profile} (see ${LOG_DIR}/${profile}-package.log)"
		status=1
	fi
	if ! "${CONDA_BASE}/envs/snugpy-build/bin/python" \
		-m snugpy_build.cli measure "${VERSION}" "${profile}" "${TARGET}" \
		--runs "${RUNS}" >"${LOG_DIR}/${profile}-measure.log" 2>&1; then
		echo "measurement failed: ${profile}" >&2
		status=1
	fi
done

if ! "${CONDA_BASE}/envs/snugpy-build/bin/python" \
	"${ROOT_DIR}/scripts/jit_bench.py" \
	--root "${ROOT_DIR}" \
	--profiles "$(
		IFS=,
		echo "${PROFILES[*]}"
	)" \
	--runs "${RUNS}" \
	--agent-runs "${RUNS}" \
	--output "${ROOT_DIR}/results/v${VERSION}.9/jit-benchmark.json"; then
	echo "JIT benchmark failed" >&2
	status=1
fi

echo "JIT_MATRIX_RC:${status}"
exit "${status}"
