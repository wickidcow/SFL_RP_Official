#!/usr/bin/env bash
# Offline, source-pinned Geyser API check. No server or client session is started.
set -euo pipefail

if [[ $# != 1 ]]; then
  echo 'Usage: bash tools/check_v84_native_mapping.sh <exact Geyser ZIP>' >&2
  exit 64
fi
test -f "$1"
PROBE_DIR="$RUNNER_TEMP/v84-geyser-reader"
mkdir -p "$PROBE_DIR"
curl --fail --location --retry 3 --max-time 180 \
  https://download.geysermc.org/v2/projects/geyser/versions/2.12.2/builds/1333/downloads/standalone \
  --output "$PROBE_DIR/geyser.jar"
printf '%s  %s\n' d4175b4346180deab0a5d2dce6a51d0844f3f82c39f3e4158dff353c089cb310 \
  "$PROBE_DIR/geyser.jar" | sha256sum --check -
sha256sum tools/runtime/NativeGeyserMappingProbe.java
javac -proc:none -cp "$PROBE_DIR/geyser.jar" -d "$PROBE_DIR" \
  tools/runtime/NativeGeyserMappingProbe.java
java -Xmx240m -cp "$PROBE_DIR/geyser.jar:$PROBE_DIR" NativeGeyserMappingProbe "$1"
