"""Behavior checks of release artifacts without build tools or hardware."""

import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from release_artifacts import (  # noqa: E402
    REQUIRED_BUNDLE_FILES,
    REQUIRED_EXES,
    create_windows_zip,
    extract_windows_zip,
    release_names,
    verify_assets,
    write_checksums,
)

VERSION = "4.0.0"


def test_release_hashes_bind_original_acceptance(tmp_path):
    release = tmp_path / "release"
    release.mkdir()
    for name in release_names(VERSION)[:-1]:
        (release / name).write_bytes(name.encode())
    accepted = write_checksums(release, VERSION)
    assert len(accepted) == 4
    assert verify_assets(release, VERSION, accepted_hashes=accepted) == accepted
    asset = release / release_names(VERSION)[0]
    asset.write_bytes(b"replacement")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        verify_assets(release, VERSION)
    (release / "checksums.txt").unlink()
    write_checksums(release, VERSION)
    with pytest.raises(ValueError, match="acceptance report"):
        verify_assets(release, VERSION, accepted_hashes=accepted)
    (release / "extra.txt").touch()
    with pytest.raises(ValueError, match="exactly"):
        verify_assets(release, VERSION)


METADATA_RELATIVE = f"_internal/powers_tool-{VERSION}.dist-info/METADATA"


def make_bundle(root):
    root.mkdir()
    for relative in REQUIRED_BUNDLE_FILES:
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(relative.encode())
    metadata = root / METADATA_RELATIVE
    metadata.parent.mkdir(parents=True, exist_ok=True)
    metadata.write_text(
        f"Metadata-Version: 2.1\nName: powers-tool\nVersion: {VERSION}\n",
        encoding="utf-8",
    )
    (root / "_internal" / "測試 data.txt").write_bytes(b"data")
    (root / "resources").mkdir(exist_ok=True)
    (root / "resources" / "app.asar").write_bytes(b"app")


def test_zip_matches_built_and_extracted_files(tmp_path):
    source = tmp_path / "build"
    make_bundle(source)
    archive = tmp_path / "bundle.zip"
    create_windows_zip(source, archive, VERSION)
    root = extract_windows_zip(archive, tmp_path / "中文 path", VERSION)
    assert (root / "_internal" / "測試 data.txt").read_bytes() == b"data"
    assert set(p.name for p in root.iterdir()) == set(p.name for p in source.iterdir())
    with pytest.raises(FileExistsError):
        create_windows_zip(source, archive, VERSION)


def test_zip_rejects_missing_license_notice(tmp_path):
    source = tmp_path / "build"
    make_bundle(source)
    (source / "third_party/licenses/zeroconf-COPYING").unlink()
    with pytest.raises(ValueError, match="Missing required Windows bundle file"):
        create_windows_zip(source, tmp_path / "bundle.zip", VERSION)


def test_zip_rejects_missing_or_duplicate_distribution_metadata(tmp_path):
    source = tmp_path / "build"
    make_bundle(source)
    (source / METADATA_RELATIVE).unlink()
    with pytest.raises(ValueError, match="Missing required Windows bundle file"):
        create_windows_zip(source, tmp_path / "bundle.zip", VERSION)

    make_bundle(tmp_path / "duplicate")
    duplicate = (
        tmp_path / "duplicate/_internal/powers_tool-9.0.0.dist-info/METADATA"
    )
    duplicate.parent.mkdir(parents=True)
    duplicate.write_text(
        "Metadata-Version: 2.1\nName: powers-tool\nVersion: 9.0.0\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="exactly one bundled distribution"):
        create_windows_zip(tmp_path / "duplicate", tmp_path / "dup.zip", VERSION)


@pytest.mark.parametrize("member", [
    "../outside.txt",
    "_internal/../escape.txt",
    "_internal/CON.txt",
    "_internal/stream:ads",
    "_INTERNAL/alias.txt",
    "resources/backend/duplicate.exe",
    "extra-portable.exe",
    "powers-tool.exe/child",
    "powers-tool.exe",
    "_internal/powers_tool_cli/help/webui.html",
    "powers_tool_cli/help/cli.html",
])
def test_bad_zip_is_rejected_before_extraction(tmp_path, member):
    archive = tmp_path / "bad.zip"
    prefix = f"powers-tool-{VERSION}/"
    with zipfile.ZipFile(archive, "w") as zipped:
        for relative in sorted(REQUIRED_BUNDLE_FILES):
            if member != relative:
                zipped.writestr(prefix + relative, b"file")
        zipped.writestr(prefix + "resources/app.asar", b"app")
        zipped.writestr(prefix + METADATA_RELATIVE, b"metadata")
        zipped.writestr(prefix + member, b"bad")
        if member in REQUIRED_EXES:
            with pytest.warns(UserWarning, match="Duplicate name"):
                zipped.writestr(prefix + member, b"duplicate")
    destination = tmp_path / "extract"
    with pytest.raises(ValueError):
        extract_windows_zip(archive, destination, VERSION)
    assert not destination.exists()


def test_checksums_reject_bom_empty_and_bad_coverage(tmp_path):
    release = tmp_path / "release"
    release.mkdir()
    for name in release_names(VERSION)[:-1]:
        (release / name).write_bytes(name.encode())
    write_checksums(release, VERSION)
    checksums = release / "checksums.txt"
    original = checksums.read_bytes()
    assert not original.startswith(b"\xef\xbb\xbf")
    assert len(original.decode("utf-8").splitlines()) == 3

    checksums.write_bytes(b"\xef\xbb\xbf" + original)
    with pytest.raises(ValueError, match="without BOM"):
        verify_assets(release, VERSION)

    checksums.write_bytes(original)
    (release / release_names(VERSION)[1]).write_bytes(b"")
    with pytest.raises(ValueError, match="exactly"):
        verify_assets(release, VERSION)


def test_zip_rejects_second_root_and_missing_internal(tmp_path):
    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w") as zipped:
        for relative in sorted(REQUIRED_BUNDLE_FILES):
            zipped.writestr(f"powers-tool-{VERSION}/{relative}", b"file")
        zipped.writestr(f"powers-tool-{VERSION}/resources/app.asar", b"app")
        zipped.writestr(f"powers-tool-{VERSION}/{METADATA_RELATIVE}", b"metadata")
        zipped.writestr("other-root/file.txt", b"bad")
    with pytest.raises(ValueError, match="only the versioned root"):
        extract_windows_zip(archive, tmp_path / "extract", VERSION)
    assert not (tmp_path / "extract").exists()
