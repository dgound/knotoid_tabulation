#!/bin/sh
set -eu

HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
TARGET=${1:-all}
OUT=${2:-"$HERE/results"}
case "$TARGET" in all|four_pairs|primeness) ;; *) echo "usage: $0 [all|four_pairs|primeness] [output-dir]" >&2; exit 2 ;; esac
OUT=$(python3 -c 'from pathlib import Path; import sys; print(Path(sys.argv[1]).resolve())' "$OUT")

if [ "$(uname -s)" = Linux ]; then
    exec python3 "$HERE/verify.py" "$TARGET" --output "$OUT"
fi
if [ "$(uname -s)" != Darwin ]; then
    echo "REFUSED: Linux or macOS with Podman is required" >&2
    exit 125
fi
command -v podman >/dev/null 2>&1 || { echo "REFUSED: install Podman and initialize its VM first" >&2; exit 125; }
command -v python3 >/dev/null 2>&1 || { echo "REFUSED: host python3 is required to inspect Podman settings" >&2; exit 125; }
VM=${KNTOID_VM:-podman-machine-default}
INSPECT=$(podman machine inspect "$VM" 2>/dev/null) || {
    echo "REFUSED: cannot inspect Podman VM '$VM'; initialize it manually (no image or network setup is attempted)" >&2; exit 125;
}
MEMORY_MIB=$(printf '%s' "$INSPECT" | python3 -c 'import json,sys; x=json.load(sys.stdin); x=x[0] if isinstance(x,list) else x; v=x.get("Resources",{}).get("Memory");
if not isinstance(v,(int,float)) or v <= 0: print(0)
elif v > 2097152: print((int(v)+1048575)//1048576)
else: print(int(v))')
if [ "$MEMORY_MIB" -le 0 ]; then echo "REFUSED: Podman VM memory setting is unknown" >&2; exit 125; fi
if [ "$MEMORY_MIB" -gt 2048 ]; then echo "REFUSED: Podman VM memory exceeds 2 GiB" >&2; exit 125; fi
VM_ROOT=${KNTOID_VM_ROOT:-}
VM_HERE=$HERE
if [ -n "$VM_ROOT" ]; then VM_HERE="$VM_ROOT/$(basename -- "$HERE")"; fi
RUNNING=$(printf '%s' "$INSPECT" | python3 -c 'import json,sys; x=json.load(sys.stdin); x=x[0] if isinstance(x,list) else x; print(str(x.get("State","")).lower())')
STARTED_HERE=0
cleanup() { if [ "$STARTED_HERE" = 1 ]; then podman machine stop "$VM" >/dev/null 2>&1 || true; fi; }
on_int() { exit 130; }
on_term() { exit 143; }
trap cleanup EXIT
trap on_int INT
trap on_term TERM
if [ "$RUNNING" != running ]; then
    STARTED_HERE=1
    podman machine start "$VM" >/dev/null
fi
REMOTE_TEST=$(python3 -c 'import shlex,sys; print(shlex.join(sys.argv[1:]))' test -f "$VM_HERE/verify.py")
podman machine ssh "$VM" "$REMOTE_TEST" >/dev/null 2>&1 || {
    echo "REFUSED: workspace is not shared at the same path in Podman VM: $VM_HERE (set KNTOID_VM_ROOT to its mounted parent)" >&2; exit 125;
}
REMOTE_RUN=$(python3 -c 'import shlex,sys; print(shlex.join(sys.argv[1:]))' python3 "$VM_HERE/verify.py" "$TARGET" --output "$OUT")
podman machine ssh "$VM" "$REMOTE_RUN"
