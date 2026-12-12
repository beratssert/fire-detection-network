#!/bin/bash
# Builds node_checker.c together with the firmware of the given clone and runs it.
# Usage: bash node_checker.sh <path of a clone of the repository>
set -euo pipefail

if [ $# -ne 1 ] || [ ! -d "$1/firmware/lib" ]; then
  echo "Usage: bash node_checker.sh <path of a clone of the repository>" >&2
  exit 2
fi
here=$(cd "$(dirname "$0")" && pwd)
lib=$1/firmware/lib

echo "Commit of the clone: $(git -C "$1" rev-parse --short HEAD)"
if [ -n "$(git -C "$1" status --porcelain -- firmware)" ]; then
  echo "WARNING: the clone has uncommitted changes in firmware/." >&2
fi
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
cc -std=c11 -Wall -Wextra -I "$lib" -o "$build/node_checker" "$here/node_checker.c" \
  "$lib/node/node.c" "$lib/sensors/sensors.c" "$lib/frame/frame.c"
"$build/node_checker"
