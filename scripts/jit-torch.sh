#!/usr/bin/env bash
set -uo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROFILE="${1:?usage: jit-torch.sh PROFILE [WORKDIR]}"
WORKDIR="${2:-/tmp/snugpy-jit-torch-${PROFILE}}"
GPU="${GPU:-0}"
WHEELHOUSE="${SNUGPY_WHEELHOUSE:-/tmp/snugpy-wheelhouse}"
CUDA_SITE="${SNUGPY_CUDA_SITE:-}"
PYTHON="${ROOT_DIR}/out/v3.14.9/linux-x86_64/${PROFILE}/bin/python3.14"

if [[ ! -x "${PYTHON}" ]]; then
	echo "missing interpreter: ${PYTHON}" >&2
	exit 1
fi
if [[ ! -d "${WHEELHOUSE}" ]]; then
	echo "missing wheelhouse: ${WHEELHOUSE}" >&2
	exit 1
fi
if [[ ! -d "${CUDA_SITE}" ]]; then
	echo "set SNUGPY_CUDA_SITE to a site-packages with the cu12 nvidia wheels" >&2
	exit 1
fi
if ! command -v nvidia-smi >/dev/null 2>&1; then
	echo "nvidia-smi not found; CUDA check skipped"
	exit 0
fi

mkdir -p "${WORKDIR}"
rm -rf "${WORKDIR}/venv"
status=0

echo "=== pip and venv: ${PROFILE} ==="
"${PYTHON}" -m pip --version || status=1
"${PYTHON}" -m venv "${WORKDIR}/venv" || status=1
"${WORKDIR}/venv/bin/python" -m pip install --disable-pip-version-check \
	six markupsafe >"${WORKDIR}/pip-install.log" 2>&1 || status=1
"${WORKDIR}/venv/bin/python" -c \
	'import six, markupsafe; print("venv imports ok", six.__version__, markupsafe.__version__)' ||
	status=1

echo "=== install cached torch wheel: ${PROFILE} ==="
"${WORKDIR}/venv/bin/python" -m pip install --disable-pip-version-check \
	--no-index --no-deps \
	"${WHEELHOUSE}/torch-2.11.0+cu128-cp314-cp314-manylinux_2_28_x86_64.whl" \
	"${WHEELHOUSE}/triton-3.6.0-cp314-cp314-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl" \
	"${WHEELHOUSE}/cuda_bindings-12.9.7-cp314-cp314-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl" \
	>"${WORKDIR}/torch-install.log" 2>&1 || status=1

SITE_PACKAGES="$("${WORKDIR}/venv/bin/python" -c \
	'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
cp -a "${CUDA_SITE}/nvidia" "${SITE_PACKAGES}/" || status=1
for directory in "${CUDA_SITE}"/nvidia_*_cu12-*.dist-info; do
	cp -a "${directory}" "${SITE_PACKAGES}/" || status=1
done
for pattern in \
	filelock filelock-*.dist-info \
	typing_extensions.py typing_extensions-*.dist-info \
	setuptools setuptools-*.dist-info \
	sympy sympy-*.dist-info \
	networkx networkx-*.dist-info \
	jinja2 jinja2-*.dist-info \
	fsspec fsspec-*.dist-info \
	mpmath mpmath-*.dist-info \
	cuda_pathfinder-1.6.0.dist-info \
	cuda_toolkit-12.8.1.dist-info; do
	for path in ${CUDA_SITE}/${pattern}; do
		if [[ -e "${path}" ]]; then
			cp -a "${path}" "${SITE_PACKAGES}/" || status=1
		fi
	done
done

"${WORKDIR}/venv/bin/python" -m pip check >"${WORKDIR}/pip-check.log" 2>&1 || status=1

echo "=== torch CUDA: ${PROFILE} on GPU ${GPU} ==="
nvidia-smi -i "${GPU}" \
	--query-gpu=index,name,memory.used,utilization.gpu --format=csv \
	>"${WORKDIR}/gpu-before.log" 2>&1
CUDA_VISIBLE_DEVICES="${GPU}" PYTHON_JIT=1 \
	"${WORKDIR}/venv/bin/python" \
	"${ROOT_DIR}/benchmarks/workloads/torch_cuda_check.py" \
	>"${WORKDIR}/torch-cuda.log" 2>"${WORKDIR}/torch-cuda.err" &
pid=$!
echo "${pid}" >"${WORKDIR}/torch.pid"
: >"${WORKDIR}/gpu-samples.log"
for _ in $(seq 1 20); do
	if kill -0 "${pid}" 2>/dev/null; then
		{
			echo "sample $(date -u +%T)"
			nvidia-smi -i "${GPU}" \
				--query-gpu=memory.used,utilization.gpu --format=csv,noheader 2>&1
			nvidia-smi -i "${GPU}" \
				--query-compute-apps=pid,used_memory --format=csv,noheader \
				2>/dev/null | grep "^${pid},"
		} >>"${WORKDIR}/gpu-samples.log" 2>&1
		sleep 1
	else
		break
	fi
done
wait "${pid}"
torch_rc=$?
if ((torch_rc != 0)); then
	status=1
fi
cat "${WORKDIR}/torch-cuda.log"
if [[ -s "${WORKDIR}/torch-cuda.err" ]]; then
	cat "${WORKDIR}/torch-cuda.err"
fi
echo "torch_cuda_exit=${torch_rc}"
echo "TORCH_CHECK_RC:${status}"
exit "${status}"
