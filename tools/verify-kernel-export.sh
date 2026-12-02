#!/usr/bin/env bash
# Run from any directory: bash tools/verify-kernel-export.sh KERNEL_REPO SCRATCH_DIR [generate args]
# SCRATCH_DIR must be a new absolute directory path outside both repositories.
set -euo pipefail
umask 077
pin=70a86a4c3291342b3bd704b6e588c9dbd4c839e3
stage="$(realpath "$(dirname "$0")/..")"
repo="$(realpath "$1")"
root="$(realpath -m "$2")"
shift 2
case "$root/" in
    /tmp/kilo/*/) ;;
    *) exit 2 ;;
esac
mkdir -m 700 "$root"
mkdir -m 700 "$root/kernel" "$root/work"
git --no-optional-locks -C "$repo" archive "$pin" src tests | tar -x -C "$root/kernel"
env -i PATH=/usr/bin:/usr/sbin:/bin LANG=C.UTF-8 \
    unshare -Urn /bin/sh -c 'ip link set lo up && exec "$@"' isolated \
    bwrap --unshare-all --share-net --die-with-parent --new-session \
    --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
    --proc /proc --dev /dev --tmpfs /tmp \
    --ro-bind "$root/kernel" /kernel --ro-bind "$stage/tools/prove_operational_local.py" /proof.py \
    --ro-bind "$stage/src" /mi --bind "$root/work" /work --chdir /work \
    --setenv HOME /tmp --setenv TMPDIR /tmp --setenv PYTHONDONTWRITEBYTECODE 1 \
    --setenv PYTHONPATH /kernel/src:/kernel/tests:/mi \
    --setenv GIT_CONFIG_NOSYSTEM 1 --setenv GIT_CONFIG_GLOBAL /dev/null \
    python3 -B /proof.py generate /work "$@"
