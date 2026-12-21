#!/bin/sh
# Run a SnugPy CPython 3.14 runtime inside a bubblewrap kernel sandbox (tier T2).
# Usage: SNUGPY_HOME=/path/to/snugpy-runtime ./snugpy_bwrap.sh -c 'print(1+1)'
# The runtime tree and host /usr are read-only, /tmp is a private tmpfs, network
# is an empty namespace, and the environment is empty. This is a research
# wrapper, not a complete production sandbox policy (no seccomp, no cgroups).
set -eu
: "${SNUGPY_HOME:?set SNUGPY_HOME to the extracted SnugPy runtime}"
if [ -x /usr/bin/bwrap ]; then
	BWRAP_BIN=/usr/bin/bwrap
elif [ -x /usr/local/bin/bwrap ]; then
	BWRAP_BIN=/usr/local/bin/bwrap
else
	echo "bwrap not found" >&2
	exit 1
fi
exec "$BWRAP_BIN" \
	--unshare-all --die-with-parent --new-session --cap-drop ALL --clearenv \
	--tmpfs /tmp --proc /proc --dev /dev \
	--ro-bind /usr /usr \
	--ro-bind-try /lib /lib --ro-bind-try /lib64 /lib64 --ro-bind-try /lib32 /lib32 \
	--symlink usr/bin /bin \
	--ro-bind "$SNUGPY_HOME" "$SNUGPY_HOME" \
	--setenv PATH /usr/bin:/bin --setenv LC_ALL C.UTF-8 \
	"$SNUGPY_HOME/bin/python3" -s "$@"
