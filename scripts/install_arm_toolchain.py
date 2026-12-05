"""Install the Arm GNU Toolchain of firmware/README.md into .tools/ of this clone.

Called by scripts/setup.sh. Downloads Arm's package for this system, checks its SHA-256 and unpacks it; does nothing
if the toolchain is already installed. On a system without an Arm package it only reports whether a toolchain installed
by hand is on the PATH, so that the set-up can finish. With --print-bin-dir it only prints the folder of the compiler
programs.

Usage (from the repository root):
    python scripts/install_arm_toolchain.py [--print-bin-dir]
"""

import hashlib
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

VERSION = "15.3.rel2"
BASE_URL = (
    "https://gitlab.arm.com/api/v4/projects/tooling%2Fgnu-toolchains-for-arm/packages/generic/gnu-toolchain/" + VERSION
)
# (system, machine) as reported by platform.system() and platform.machine() -> (package, SHA-256 from Arm)
PACKAGES = {
    ("Linux", "x86_64"): (
        f"arm-gnu-toolchain-{VERSION}-x86_64-arm-none-eabi.tar.xz",
        "463df9665c246fa13bab2102115bbf83440661b6eb70b44f3dfd4712ca30037a",
    ),
    ("Linux", "aarch64"): (
        f"arm-gnu-toolchain-{VERSION}-aarch64-arm-none-eabi.tar.xz",
        "a0dc18893171d39dec82fd8d57eeab3da836fd3df4b61978db3eccbf4a6bb948",
    ),
    ("Darwin", "arm64"): (
        f"arm-gnu-toolchain-{VERSION}-darwin-arm64-arm-none-eabi.tar.xz",
        "f011e4832046155f06408dda6b252b21b139a8159c8529802227371f06656c60",
    ),
    ("Windows", "AMD64"): (
        f"arm-gnu-toolchain-{VERSION}-mingw-w64-x86_64-arm-none-eabi.zip",
        "0daff4141d4f62ad1e9794ca8bd430ef730f07fd78f6d71d2ffdffc21db8cb9e",
    ),
}


def install_dir(root: Path) -> Path:
    return root / ".tools" / f"arm-gnu-toolchain-{VERSION}"


def bin_dir(root: Path) -> Path:
    return install_dir(root) / "bin"


def package_for(system: str, machine: str) -> tuple[str, str] | None:
    """Return (package name, SHA-256) for a system, or None if Arm has no package for it."""
    return PACKAGES.get((system, machine))


def report_manual_toolchain(system: str, machine: str) -> None:
    """Without an Arm package the toolchain is installed by hand; say whether one is on the PATH."""
    compiler = shutil.which("arm-none-eabi-gcc")
    if compiler:
        print(f"Arm has no package of the Arm GNU Toolchain {VERSION} for {system} {machine}; using {compiler}.")
    else:
        print(
            f"warning: Arm GNU Toolchain {VERSION} has no package for {system} {machine}. Install it by hand from "
            "https://developer.arm.com/downloads/-/arm-gnu-toolchain-downloads and put its bin folder on the PATH.",
            file=sys.stderr,
        )


def download(url: str, target: Path) -> None:
    """Download with curl, which uses the certificates of the operating system (also behind TLS-inspecting proxies)."""
    if not url.startswith("https://"):
        raise ValueError(f"only HTTPS downloads are allowed: {url}")
    curl = shutil.which("curl")
    if curl is None:
        sys.exit("curl is needed to download the Arm GNU Toolchain and was not found.")
    subprocess.run(
        [curl, "--proto", "=https", "--tlsv1.2", "-fSL", "--progress-bar", "-o", str(target), url], check=True
    )


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def unpack(archive: Path, target: Path) -> None:
    """Unpack the archive, whose content lies in one top folder, so that this content ends up in target."""
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        if archive.name.endswith(".zip"):
            with zipfile.ZipFile(archive) as z:
                z.extractall(tmp)
        else:
            with tarfile.open(archive) as t:
                t.extractall(tmp, filter="data")
        entries = list(Path(tmp).iterdir())
        top = entries[0] if len(entries) == 1 and entries[0].is_dir() else Path(tmp)
        shutil.move(str(top), str(target))


def install(root: Path, system: str | None = None, machine: str | None = None, fetch=download) -> Path | None:
    """Install the toolchain into root/.tools if it is missing; return the folder of the compiler programs, or None
    on a system without an Arm package."""
    system = system or platform.system()
    machine = machine or platform.machine()
    target = install_dir(root)
    if bin_dir(root).is_dir():
        return bin_dir(root)
    found = package_for(system, machine)
    if found is None:
        report_manual_toolchain(system, machine)
        return None
    package, expected = found
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        archive = Path(tmp) / package
        print(f"downloading {package} (about 150 MB)")
        fetch(f"{BASE_URL}/{package}", archive)
        actual = sha256(archive)
        if actual != expected:
            sys.exit(f"SHA-256 of {package} is {actual}, expected {expected}; the download is not used.")
        unpack(archive, target)
    if not bin_dir(root).is_dir():
        sys.exit(f"{package} did not contain a bin folder.")
    return bin_dir(root)


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    root = Path(__file__).resolve().parent.parent
    if argv == ["--print-bin-dir"]:
        print(bin_dir(root))
        return
    if argv:
        sys.exit(__doc__)
    installed = install(root)
    if installed is not None:
        print(f"Arm GNU Toolchain {VERSION}: {installed}")


if __name__ == "__main__":
    main()
