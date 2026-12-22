#!/usr/bin/env bash
set -euo pipefail

PREFIX="${1:-${SNUGPY_JIT_TOOLS_PREFIX:-/tmp/snugpy-jit-tools}}"
LLVM_VERSION="19.1.7"

if ! command -v conda >/dev/null 2>&1; then
	if [[ -f "${HOME}/miniforge3/etc/profile.d/conda.sh" ]]; then
		# shellcheck source=/dev/null
		source "${HOME}/miniforge3/etc/profile.d/conda.sh"
	else
		echo "conda is required to create the LLVM 19 toolchain" >&2
		exit 1
	fi
fi

have_toolchain=false
if [[ -x "${PREFIX}/bin/clang" && -x "${PREFIX}/bin/llvm-readobj" ]]; then
	if grep -q "clang version 19\." <<<"$("${PREFIX}/bin/clang" --version)" &&
		grep -q "LLVM version 19\." <<<"$("${PREFIX}/bin/llvm-readobj" --version)"; then
		have_toolchain=true
	fi
fi

if [[ "${have_toolchain}" != true ]]; then
	conda create --yes --prefix "${PREFIX}" \
		--override-channels -c conda-forge \
		python=3.11 \
		"llvm=${LLVM_VERSION}" \
		"llvm-tools=${LLVM_VERSION}" \
		"clang=${LLVM_VERSION}" \
		"clang-tools=${LLVM_VERSION}"
fi

for tool in clang llvm-readobj llvm-objdump llvm-ar; do
	path="${PREFIX}/bin/${tool}"
	if [[ ! -x "${path}" ]]; then
		echo "missing required JIT tool: ${path}" >&2
		exit 1
	fi
	"${path}" --version | head -1
done
