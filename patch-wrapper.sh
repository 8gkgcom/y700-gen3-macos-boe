#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# GNU patch -F0 assumes asymmetric trailing context is at EOF. Use git's
# strict context matching just for the affected Ath12kWiFi generated sources.
set -eu
if [[ "$#" = 6 && "$1 $2 $3 $4 $5" = '--batch --forward --fuzz=0 -p1 -i' &&
      "$6" = "$UNIXNU_DEVICE"/drivers/Ath12kWifi/tools/patches/ath12k-*.patch &&
      "$PWD" = "$UNIXNU_DEVICE"/drivers/Ath12kWifi/out/ath12k-src ]]; then
  export GIT_CEILING_DIRECTORIES="$(dirname "$PWD")"
  exec git apply -p1 --whitespace=nowarn "$6"
fi
exec /usr/bin/patch "$@"
