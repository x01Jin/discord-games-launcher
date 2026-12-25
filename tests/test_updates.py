import hashlib
from pathlib import Path

import httpx
import pytest

from launcher import updates
from launcher.bridge import Bridge


@pytest.fixture(autouse=True)
def clear_cache():
    updates._cache = None
    updates._set_update_state(
        stage="idle",
        version=None,
        downloaded=0,
        total=0,
        percent=0,
        staged_path=None,
        verified=False,
        error=None,
    )
    yield
    updates._cache = None


def test_version_parts_accepts_the_v_prefix():
    assert updates.version_parts("v3.7.1") == (3, 7, 1)
    assert updates.version_parts("3.7") == (3, 7)
    assert updates.version_parts("release") == ()


def test_is_newer_compares_each_part():
    assert updates.is_newer("3.7.1", "3.7.0") is True
    assert updates.is_newer("v3.8", "3.7.9") is True
    assert updates.is_newer("3.7.0", "3.7.0") is False
    assert updates.is_newer("3.7.0.0", "3.7") is False
    assert updates.is_newer("nightly", "3.7.0") is False


def test_parse_sha256_file_matches_named_asset_or_bare_hash():
    digest = "a" * 64
    other = "b" * 64
    text = f"{other}  other.zip\n{digest}  dcgl.exe\n"
    assert updates.parse_sha256_file(text, "dcgl.exe") == digest
    assert updates.parse_sha256_file(f"{digest} *dist/dcgl.exe\n", "dcgl.exe") == digest
    assert updates.parse_sha256_file(digest + "\n", "dcgl.exe") == digest
    assert updates.parse_sha256_file("not-a-hash  dcgl.exe\n", "dcgl.exe") is None


def test_is_trusted_url_restricts_to_github_https():
    assert updates.is_trusted_url("https://github.com/x01Jin/discord-games-launcher/releases/download/v3.8.0/dcgl.exe") is True
    assert updates.is_trusted_url("https://objects.githubusercontent.com/file") is True
    assert updates.is_trusted_url("http://github.com/x01Jin/discord-games-launcher") is False
    assert updates.is_trusted_url("https://evil.example/dcgl.exe") is False


def test_check_reports_an_available_update_with_assets(monkeypatch):
    digest = "c" * 64
    monkeypatch.setattr(
        updates,
        "_fetch",
        lambda timeout: {
            "tag_name": "v99.0.0",
            "html_url": "https://github.com/x01Jin/discord-games-launcher/releases/tag/v99.0.0",
            "body": "Fixes and improvements",
            "published_at": "2026-12-25T00:00:00Z",
            "assets": [
                {
                    "name": "dcgl.exe",
                    "size": 123456,
                    "digest": f"sha256:{digest}",
                    "browser_download_url": "https://github.com/x01Jin/discord-games-launcher/releases/download/v99.0.0/dcgl.exe",
                },
                {
                    "name": "SHA256SUMS.txt",
                    "browser_download_url": "https://github.com/x01Jin/discord-games-launcher/releases/download/v99.0.0/SHA256SUMS.txt",
                },
            ],
        },
    )

    result = updates.check(force=True)

    assert result["update_available"] is True
    assert result["latest"] == "99.0.0"
    assert result["version"] == updates.__version__
    assert result["release_url"].endswith("/v99.0.0")
    assert result["asset_name"] == "dcgl.exe"
    assert result["asset_size"] == 123456
    assert result["sha256"] == digest
    assert result["checksums_url"].endswith("/SHA256SUMS.txt")
    assert result["notes"] == "Fixes and improvements"


def test_check_keeps_the_current_version_when_github_fails(monkeypatch):
    def fail(timeout):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(updates, "_fetch", fail)

    result = updates.check(force=True)

    assert result["update_available"] is False
    assert result["version"] == updates.__version__
    assert "offline" in result["error"]


class _FakeStreamResponse:
    def __init__(self, content: bytes):
        self._content = content
        self.headers = {"content-length": str(len(content))}

    def raise_for_status(self):
        return None

    def iter_bytes(self, chunk_size=65536):
        yield self._content

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None


class _FakeClient:
    def __init__(self, content: bytes):
        self._content = content

    def stream(self, method, url, headers=None):
        return _FakeStreamResponse(self._content)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None


def test_download_update_verifies_sha256_and_stages_binary(tmp_path, monkeypatch):
    payload_bytes = b"MZ" + b"\x00" * 1024
    digest = hashlib.sha256(payload_bytes).hexdigest()
    release = {
        "update_available": True,
        "latest": "9.9.9",
        "asset_name": "dcgl.exe",
        "asset_size": len(payload_bytes),
        "download_url": "https://github.com/x01Jin/discord-games-launcher/releases/download/v9.9.9/dcgl.exe",
        "sha256": digest,
        "checksums_url": None,
        "error": None,
    }
    monkeypatch.setattr(
        updates.httpx, "Client", lambda *a, **k: _FakeClient(payload_bytes)
    )
    events = []
    result = updates.download_update(
        release=release, on_progress=events.append, target_dir=tmp_path
    )

    assert result["ok"] is True
    assert result["verified"] is True
    assert result["sha256"] == digest
    staged = Path(result["path"])
    assert staged.is_file()
    assert staged.read_bytes() == payload_bytes
    assert events[-1]["stage"] == "ready"


def test_download_update_rejects_checksum_mismatch(tmp_path, monkeypatch):
    payload_bytes = b"MZ" + b"tampered" * 64
    release = {
        "update_available": True,
        "latest": "9.9.9",
        "asset_name": "dcgl.exe",
        "asset_size": len(payload_bytes),
        "download_url": "https://github.com/x01Jin/discord-games-launcher/releases/download/v9.9.9/dcgl.exe",
        "sha256": "0" * 64,
        "checksums_url": None,
        "error": None,
    }
    monkeypatch.setattr(
        updates.httpx, "Client", lambda *a, **k: _FakeClient(payload_bytes)
    )

    with pytest.raises(updates.UpdateError, match="SHA-256"):
        updates.download_update(release=release, target_dir=tmp_path)

    assert list(tmp_path.glob("*.part")) == []
    assert list(tmp_path.glob("*.exe")) == []


def test_download_update_rejects_non_pe_payload(tmp_path, monkeypatch):
    payload_bytes = b"<html>Not Found</html>"
    release = {
        "update_available": True,
        "latest": "9.9.9",
        "asset_name": "dcgl.exe",
        "asset_size": len(payload_bytes),
        "download_url": "https://github.com/x01Jin/discord-games-launcher/releases/download/v9.9.9/dcgl.exe",
        "sha256": None,
        "checksums_url": None,
        "error": None,
    }
    monkeypatch.setattr(
        updates.httpx, "Client", lambda *a, **k: _FakeClient(payload_bytes)
    )

    with pytest.raises(updates.UpdateError, match="Windows executable"):
        updates.download_update(release=release, target_dir=tmp_path)


def test_apply_update_spawns_swap_script_with_env_vars(tmp_path, monkeypatch):
    import os

    current = tmp_path / "dcgl.exe"
    staged = tmp_path / "updates" / "dcgl-9.9.9.exe"
    staged.parent.mkdir(parents=True)
    current.write_bytes(b"MZold")
    staged.write_bytes(b"MZnew")
    monkeypatch.setenv("_MEIPASS2", "C:\\stale\\_MEI12345")

    spawned = []

    def fake_spawner(cmd, **kwargs):
        spawned.append((cmd, kwargs))

    result = updates.apply_update(
        staged, current_exe=current, pids=[1234, 5678], spawner=fake_spawner
    )

    assert result["ok"] is True
    assert len(spawned) == 1
    cmd, kwargs = spawned[0]
    assert cmd[0] == "powershell.exe"
    assert kwargs["env"]["DCGL_UPDATE_TARGET"] == str(current.resolve())
    assert kwargs["env"]["DCGL_UPDATE_STAGED"] == str(staged.resolve())
    assert kwargs["env"]["DCGL_UPDATE_PIDS"] == "1234,5678"
    assert "_MEIPASS2" not in kwargs["env"]
    if os.name == "nt":
        # CREATE_NO_WINDOW (0x08000000) and DETACHED_PROCESS (0x00000008) must
        # never be combined or powershell.exe exits without running the script.
        assert (kwargs["creationflags"] & 0x00000008) == 0
        assert (kwargs["creationflags"] & 0x08000000) != 0
    script_file = Path(cmd[-1])
    assert script_file.is_file()
    script_file.unlink(missing_ok=True)


def test_apply_update_real_powershell_swaps_binary_and_cleans_script(
    tmp_path, monkeypatch
):
    import os
    import time

    if os.name != "nt":
        pytest.skip("Windows-only PowerShell swap test")

    current = tmp_path / "dcgl.exe"
    staged = tmp_path / "updates" / "dcgl-9.9.9.exe"
    log_file = tmp_path / "logs" / "updater.log"
    staged.parent.mkdir(parents=True)
    current.write_bytes(b"MZold-version")
    staged.write_bytes(b"MZnew-version")
    monkeypatch.setenv("DCGL_UPDATE_SKIP_LAUNCH", "1")

    result = updates.apply_update(
        staged,
        current_exe=current,
        pids=[],
        log_path=log_file,
    )
    script_file = Path(result["script"])

    deadline = time.monotonic() + 15.0
    while time.monotonic() < deadline:
        if current.read_bytes() == b"MZnew-version" and not script_file.exists():
            break
        time.sleep(0.1)

    assert current.read_bytes() == b"MZnew-version"
    assert not staged.exists()
    assert not script_file.exists()
    assert log_file.is_file()
    assert "Update swapped successfully" in log_file.read_text(encoding="utf-8")


def test_cleanup_old_binary_removes_backup_and_staged_files(tmp_path):
    current = tmp_path / "dcgl.exe"
    backup = tmp_path / "dcgl.exe.old"
    up_dir = tmp_path / "updates"
    up_dir.mkdir()
    staged = up_dir / "dcgl-3.8.0.exe"
    partial = up_dir / "dcgl-3.8.0.exe.part"
    current.write_bytes(b"MZ")
    backup.write_bytes(b"MZ")
    staged.write_bytes(b"MZ")
    partial.write_bytes(b"MZ")

    removed = updates.cleanup_old_binary(current_exe=current, target_dir=up_dir)

    assert removed == 3
    assert current.exists()
    assert not backup.exists()
    assert not staged.exists()
    assert not partial.exists()


def test_bridge_exposes_the_running_version():
    info = Bridge(None).get_app_info()

    assert info["version"] == updates.__version__
    assert info["repo_url"] == updates.REPO_URL


def test_bridge_opens_the_release_or_repository(monkeypatch):
    opened = []
    monkeypatch.setattr(
        "launcher.bridge.webbrowser.open",
        lambda url, new=0: opened.append(url) or True,
    )
    bridge = Bridge(None)

    release = bridge.open_project_page("latest")
    repository = bridge.open_project_page("repo")

    assert release["ok"] is True
    assert repository["ok"] is True
    assert opened == [updates.RELEASES_URL, updates.REPO_URL]


def test_download_update_rejects_concurrent_run(tmp_path):
    assert updates._download_lock.acquire(blocking=False) is True
    try:
        with pytest.raises(updates.UpdateError, match="already in progress"):
            updates.download_update(release={"update_available": True}, target_dir=tmp_path)
    finally:
        updates._download_lock.release()
