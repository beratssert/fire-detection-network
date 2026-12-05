"""Tests for scripts/install_arm_toolchain.py (no network: the download is replaced by a local archive)."""

import hashlib
import io
import tarfile
import zipfile
from pathlib import Path

import install_arm_toolchain as tool
import pytest

TOP = "arm-gnu-toolchain-test"


def make_archive(path, kind, with_bin=True):
    """Write an archive like Arm's: one top folder with bin/arm-none-eabi-gcc."""
    name = f"{TOP}/bin/arm-none-eabi-gcc" if with_bin else f"{TOP}/share/readme.txt"
    if kind == "zip":
        with zipfile.ZipFile(path, "w") as z:
            z.writestr(name, "compiler")
    else:
        with tarfile.open(path, "w:xz") as t:
            data = b"compiler"
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o755
            t.addfile(info, io.BytesIO(data))
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def package(tmp_path, monkeypatch):
    """Register a local archive as the package of a test system and return a fetch function that copies it."""

    def register(kind, with_bin=True, checksum=None):
        archive = tmp_path / f"package.{kind}"
        digest = make_archive(archive, kind, with_bin)
        monkeypatch.setitem(tool.PACKAGES, ("TestOS", "testcpu"), (f"pkg.{kind}", checksum or digest))
        calls = []

        def fetch(url, target):
            calls.append(url)
            target.write_bytes(archive.read_bytes())

        return fetch, calls

    return register


@pytest.mark.parametrize("kind", ["tar.xz", "zip"])
def test_installs_the_package_into_tools(tmp_path, package, kind):
    root = tmp_path / "repo"
    root.mkdir()
    fetch, calls = package(kind)
    result = tool.install(root, "TestOS", "testcpu", fetch)
    assert result == root / ".tools" / f"arm-gnu-toolchain-{tool.VERSION}" / "bin"
    assert (result / "arm-none-eabi-gcc").read_text() == "compiler"
    assert calls == [f"{tool.BASE_URL}/pkg.{kind}"]


def test_does_nothing_if_already_installed(tmp_path, package):
    tool.bin_dir(tmp_path).mkdir(parents=True)
    fetch, calls = package("tar.xz")
    assert tool.install(tmp_path, "TestOS", "testcpu", fetch) == tool.bin_dir(tmp_path)
    assert calls == []


def test_rejects_a_download_with_a_wrong_checksum(tmp_path, package):
    fetch, _ = package("tar.xz", checksum="0" * 64)
    with pytest.raises(SystemExit, match="SHA-256"):
        tool.install(tmp_path, "TestOS", "testcpu", fetch)
    assert not tool.install_dir(tmp_path).exists()


def test_rejects_a_package_without_bin_folder(tmp_path, package):
    fetch, _ = package("tar.xz", with_bin=False)
    with pytest.raises(SystemExit, match="bin folder"):
        tool.install(tmp_path, "TestOS", "testcpu", fetch)


def test_every_supported_system_has_a_package_and_checksum():
    for system, machine in [("Linux", "x86_64"), ("Linux", "aarch64"), ("Darwin", "arm64"), ("Windows", "AMD64")]:
        name, digest = tool.package_for(system, machine)
        assert tool.VERSION in name
        assert len(digest) == 64


def test_system_without_package_uses_a_toolchain_on_the_path(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(tool.shutil, "which", lambda name: "/opt/arm/bin/arm-none-eabi-gcc")
    fetched = []
    assert tool.install(tmp_path, "Darwin", "x86_64", lambda url, target: fetched.append(url)) is None
    assert "using /opt/arm/bin/arm-none-eabi-gcc" in capsys.readouterr().out
    assert fetched == []
    assert not tool.install_dir(tmp_path).exists()


def test_system_without_package_explains_the_manual_installation(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(tool.shutil, "which", lambda name: None)
    assert tool.install(tmp_path, "Darwin", "x86_64", lambda url, target: None) is None
    assert "Install it by hand" in capsys.readouterr().err


def test_download_accepts_only_https(tmp_path):
    with pytest.raises(ValueError, match="HTTPS"):
        tool.download("http://example.org/pkg.zip", tmp_path / "pkg.zip")


def test_download_uses_curl_with_https_only(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(tool.shutil, "which", lambda name: "/usr/bin/curl")
    monkeypatch.setattr(tool.subprocess, "run", lambda cmd, check: calls.append(cmd))
    tool.download("https://example.org/pkg.zip", tmp_path / "pkg.zip")
    assert calls == [
        [
            "/usr/bin/curl",
            "--proto",
            "=https",
            "--tlsv1.2",
            "-fSL",
            "--progress-bar",
            "-o",
            str(tmp_path / "pkg.zip"),
            "https://example.org/pkg.zip",
        ]
    ]


def test_download_needs_curl(tmp_path, monkeypatch):
    monkeypatch.setattr(tool.shutil, "which", lambda name: None)
    with pytest.raises(SystemExit, match="curl"):
        tool.download("https://example.org/pkg.zip", tmp_path / "pkg.zip")


def test_main_prints_the_bin_folder(capsys):
    tool.main(["--print-bin-dir"])
    root = Path(tool.__file__).resolve().parent.parent
    assert Path(capsys.readouterr().out.strip()) == tool.bin_dir(root)


def test_main_installs(monkeypatch, capsys):
    monkeypatch.setattr(tool, "install", lambda root: root / "bin")
    tool.main([])
    assert "Arm GNU Toolchain" in capsys.readouterr().out


def test_main_finishes_without_a_package(monkeypatch, capsys):
    monkeypatch.setattr(tool, "install", lambda root: None)
    tool.main([])
    assert capsys.readouterr().out == ""


def test_main_rejects_unknown_arguments():
    with pytest.raises(SystemExit):
        tool.main(["--unknown"])
