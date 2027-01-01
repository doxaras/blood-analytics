#!/bin/sh
# Project-local Blood 0.0.28: keeps the toolchain and cache in .tools, not in your real home.
P=$(cd "$(dirname "$0")" && pwd)
exec env HOME="$P/.tools/home" TMPDIR="$P/.tools/home/tmp" PATH="$P/.tools/home/.blood/bin:/usr/bin:/bin:/usr/sbin:/sbin" BLOOD_TOOLCHAIN=local blood "$@"
