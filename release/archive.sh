#!/bin/sh
# sh release/archive.sh: builds out/release/blood-analytics-SYSTEM-PROCESSOR.tar.gz, named as by `uname -s` and `uname -m`, so that
# one command in the README fits every machine. Run `sh setup.sh` before. Unlike that one, this builds for more than this machine's processor:
# x86-64-v3 (AVX2: Intel Haswell 2013, AMD Excavator 2015 and Zen), Graviton2 or Raspberry Pi 5, and Apple M1. Those are the oldest that Blood supports by default.
set -eu
cd "$(dirname "$0")/.."; P=$(pwd)
v=$(sed -n 's/^ *version: "\(.*\)"/\1/p' db/server/package.blood); [ "$v" = "$(sed -n 's/^ *version: "\(.*\)"/\1/p' db/cli/package.blood)" ]
# Without the second, Linux programs refuse to start on glibc older than 2.36.
unset BLOOD_CPU; export BLOOD_NO_RELR=1
rm -rf out/release; d=out/release/blood-analytics-$v; mkdir -p "$d/licenses"
for x in cli:engine server:server dash:dash; do (cd db; ../b build "${x%:*}.main" -o "$P/$d/${x#*:}"); done
cp release/demo release/README.txt LICENSE "$d/"
# Parts of Blood are in the programs.
t=$(echo .tools/home/.blood/toolchains/*/); cp "$t/LICENSE" "$d/licenses/blood-LICENSE"; cp "$t/THIRD-PARTY-NOTICES.md" "$d/licenses/blood-THIRD-PARTY-NOTICES.md"; cp "$t/UNICODE-LICENSE.txt" "$d/licenses/UNICODE-LICENSE.txt"
if [ "$(uname -s)" = Linux ]; then
  # Newer systems run what was built on older ones, but not the other way round.
  need=$(for x in engine server dash; do objdump -T "$d/$x"; done | grep -o 'GLIBC_[0-9.]*' | sed s/GLIBC_// | sort -V | tail -1)
  [ "$(printf '%s\n2.34\n' "$need" | sort -V | tail -1)" = 2.34 ] || { echo "needs glibc $need; README.txt says 2.34" >&2; exit 1; }
  ! objdump -p "$d/engine" "$d/server" "$d/dash" | grep GLIBC_ABI || { echo "systems with glibc 2.34 or 2.35 refuse that" >&2; exit 1; }
fi
a=blood-analytics-$(uname -s)-$(uname -m).tar.gz
# No names of users, and nothing that only macOS understands.
COPYFILE_DISABLE=1 tar -C out/release --uid 0 --gid 0 -czf "out/release/$a" "blood-analytics-$v" 2>/dev/null || tar -C out/release --owner=0 --group=0 --numeric-owner -czf "out/release/$a" "blood-analytics-$v"
echo "$P/out/release/$a"
