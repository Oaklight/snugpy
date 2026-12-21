#!/bin/sh
# Run a Monty worker inside a bubblewrap kernel sandbox (tier T2).
#
# Copy this script into the same directory as the `monty` worker binary and
# name it `monty-bwrap`. Monty clears the worker environment, so the binary is
# resolved relative to this script, not via PATH or MONTY_BIN.
#
#   cp monty_bwrap_wrapper.sh /path/to/venv/bin/monty-bwrap
#   Monty(binary_path='/path/to/venv/bin/monty-bwrap')
#
# This is a research wrapper: it has no seccomp profile or cgroup limits. The
# host /usr is readable, while /etc, /home, and the host /tmp are not mounted.
set -eu
SCRIPT_DIR=$(CDPATH="" cd -- "$(dirname -- "$0")" && pwd)
MONTY_BIN="$SCRIPT_DIR/monty"
MONTY_TREE=$(CDPATH="" cd -- "$SCRIPT_DIR/.." && pwd)
if [ ! -x "$MONTY_BIN" ]; then
	echo "monty worker not found next to wrapper: $MONTY_BIN" >&2
	exit 1
fi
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
	--ro-bind "$MONTY_TREE" "$MONTY_TREE" \
	--setenv PATH /usr/bin:/bin --setenv LC_ALL C.UTF-8 \
	"$MONTY_BIN" "$@"
