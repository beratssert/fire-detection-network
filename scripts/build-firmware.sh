#!/usr/bin/env bash
# Build the firmware for the board with the tools installed by scripts/setup.sh (Linux, macOS, Git Bash on Windows).
#   bash scripts/build-firmware.sh [Debug|Release]     output: firmware/build/<preset>/firmware.elf
set -euo pipefail
cd "$(dirname "$0")/.."
preset="${1:-Debug}"

# Git Bash on Windows: PATH entries must be POSIX paths (/c/...), not C:\...
posix() { if command -v cygpath > /dev/null; then cygpath -u "$1"; else printf '%s\n' "$1"; fi; }

PY="$(bash scripts/find-python.sh)"
toolchain_bin="$("$PY" scripts/install_arm_toolchain.py --print-bin-dir)"
if [[ ! -d "$toolchain_bin" ]]; then
    echo "The Arm GNU Toolchain is not installed. Run: bash scripts/setup.sh" >&2
    exit 1
fi
# The toolchain of setup.sh and the CMake and Ninja of .venv come first, so that the versions of firmware/README.md
# are used even if other versions are installed.
PATH="$(posix "$toolchain_bin"):$(posix "$(dirname "$PY")"):$PATH"
export PATH

cd firmware
cmake --preset "$preset"
cmake --build --preset "$preset"
