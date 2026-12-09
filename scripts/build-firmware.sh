#!/usr/bin/env bash
# Build the firmware for the board with the tools installed by scripts/setup.sh (Linux, macOS, Git Bash on Windows).
#   bash scripts/build-firmware.sh [Debug|Release] [gateway|node] [node id]
# Output: firmware/build/<preset>/firmware.elf for the gateway (the default), firmware/build/<preset>-node<id>/
# firmware.elf for a node (node id 1 if not given). The role and the node id are passed at every run, so that a value
# left in the CMake cache by an earlier build is never used.
set -euo pipefail
cd "$(dirname "$0")/.."
preset="${1:-Debug}"
role="${2:-gateway}"
node_id="${3:-1}"
case "$role" in
    gateway) build_dir="build/$preset" ;;
    node) build_dir="build/$preset-node$node_id" ;;
    *) echo "Unknown role '$role': use gateway or node." >&2; exit 1 ;;
esac
if ! [[ "$node_id" =~ ^[1-9][0-9]*$ ]] || (( node_id > 65535 )); then
    echo "The node id must be 1 to 65535, not '$node_id'." >&2
    exit 1
fi

# Git Bash on Windows: PATH entries must be POSIX paths (/c/...), not C:\...
posix() { if command -v cygpath > /dev/null; then cygpath -u "$1"; else printf '%s\n' "$1"; fi; }

PY="$(bash scripts/find-python.sh)"
# The CMake and Ninja of .venv and the toolchain of setup.sh come first, so that the versions of firmware/README.md are
# used even if other versions are installed. .venv is taken directly, not from the Python found above, which may be
# another environment. Without .venv (CI) the tools on the PATH are used.
for venv_bin in .venv/bin .venv/Scripts; do
    if [[ -d "$venv_bin" ]]; then PATH="$(posix "$PWD/$venv_bin"):$PATH"; fi
done
toolchain_bin="$("$PY" scripts/install_arm_toolchain.py --print-bin-dir)"
if [[ -d "$toolchain_bin" ]]; then
    PATH="$(posix "$toolchain_bin"):$PATH"
elif command -v arm-none-eabi-gcc > /dev/null; then
    # installed by hand on a system without an Arm package (firmware/README.md, Installation)
    echo "Using the Arm GNU Toolchain on the PATH: $(arm-none-eabi-gcc --version | head -n 1)"
else
    echo "The Arm GNU Toolchain was not found. Run: bash scripts/setup.sh" >&2
    exit 1
fi
export PATH

cd firmware
cmake --preset "$preset" -B "$build_dir" -DFIRMWARE_ROLE="$role" -DNODE_ID="$node_id"
cmake --build "$build_dir"
echo "Built the $role firmware: firmware/$build_dir/firmware.elf"
