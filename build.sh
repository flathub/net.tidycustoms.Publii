#!/bin/bash

set -u
cd "$(dirname "$(readlink -f "$0")")" || exit 9

# a dead mount fails stat(), so never test for existence here - just try
shopt -s nullglob
for m in .flatpak-builder/rofiles/*; do
  fusermount -uz "$m" 2>/dev/null
done
rm -rf .flatpak-builder/rofiles

flatpak run --command=flathub-build org.flatpak.Builder --install net.tidycustoms.Publii.yml
rc=$?

echo "EXITCODE=$rc"
exit $rc
