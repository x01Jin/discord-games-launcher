from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
import psutil
from platformdirs import user_data_dir

from launcher import __version__

REPO_URL = "https://github.com/x01Jin/discord-games-launcher"
RELEASES_URL = REPO_URL + "/releases/latest"
RELEASE_API = (
    "https://api.github.com/repos/x01Jin/discord-games-launcher/releases/latest"
)
ASSET_NAME = "dcgl.exe"
CHECKSUM_ASSET_NAMES = ("SHA256SUMS.txt", "checksums.txt", "sha256sums.txt")
CACHE_SECONDS = 60 * 60
_CHUNK_SIZE = 64 * 1024
_TRUSTED_HOSTS = (
    "github.com",
    "api.github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
)
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")

_lock = threading.Lock()
_cache: tuple[float, dict[str, Any]] | None = None
_state_lock = threading.Lock()
_download_lock = threading.Lock()
_update_state: dict[str, Any] = {
    "stage": "idle",
    "version": None,
    "downloaded": 0,
    "total": 0,
    "percent": 0,
    "staged_path": None,
    "verified": False,
    "error": None,
}


class UpdateError(Exception):
    pass


def is_frozen_windows() -> bool:
    return bool(getattr(sys, "frozen", False)) and os.name == "nt"


def updates_dir(base_dir: Path | None = None) -> Path:
    if base_dir is not None:
        return base_dir
    override = os.environ.get("DCGL_DATA_DIR")
    root = (
        Path(override)
        if override
        else Path(user_data_dir("discord-games-launcher", appauthor=False))
    )
    return root / "updates"


def is_trusted_url(url: str) -> bool:
    try:
        parsed = urlsplit(url)
    except ValueError:
        return False
    if parsed.scheme != "https":
        return False
    host = (parsed.hostname or "").lower()
    return (
        host in _TRUSTED_HOSTS
        or host.endswith(".githubusercontent.com")
        or host.endswith(".github.com")
    )


def version_parts(value: str) -> tuple[int, ...]:
    match = re.match(r"^[vV]?(\d+(?:\.\d+)*)", value.strip())
    if match is None:
        return ()
    return tuple(int(part) for part in match.group(1).split("."))


def is_newer(latest: str, current: str) -> bool:
    left = version_parts(latest)
    right = version_parts(current)
    if not left or not right:
        return False
    width = max(len(left), len(right))
    return left + (0,) * (width - len(left)) > right + (0,) * (width - len(right))


def parse_sha256_file(text: str, filename: str = ASSET_NAME) -> str | None:
    wanted = filename.lower()
    bare: str | None = None
    for raw_line in (text or "").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) == 1 and _SHA256_RE.match(parts[0]):
            bare = parts[0].lower()
            continue
        if len(parts) >= 2 and _SHA256_RE.match(parts[0]):
            candidate = parts[1].lstrip("*").replace("\\", "/").split("/")[-1].lower()
            if candidate == wanted:
                return parts[0].lower()
    return bare


def _extract_digest(asset: dict[str, Any]) -> str | None:
    raw = str(asset.get("digest") or "").strip()
    if raw.lower().startswith("sha256:"):
        digest = raw.split(":", 1)[1].strip()
        if _SHA256_RE.match(digest):
            return digest.lower()
    return None


def _select_assets(payload: dict[str, Any]) -> dict[str, Any]:
    assets = payload.get("assets")
    if not isinstance(assets, list):
        return {
            "asset_name": None,
            "download_url": None,
            "asset_size": None,
            "sha256": None,
            "checksums_url": None,
        }

    exe_asset: dict[str, Any] | None = None
    checksum_url: str | None = None
    checksum_names = {name.lower() for name in CHECKSUM_ASSET_NAMES}

    for entry in assets:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "").strip()
        lower = name.lower()
        url = str(entry.get("browser_download_url") or "").strip()
        if not name or not url:
            continue
        if lower == ASSET_NAME.lower():
            exe_asset = entry
        elif exe_asset is None and lower.endswith(".exe"):
            exe_asset = entry
        elif lower in checksum_names or lower.endswith(".sha256"):
            checksum_url = url

    if exe_asset is None:
        return {
            "asset_name": None,
            "download_url": None,
            "asset_size": None,
            "sha256": None,
            "checksums_url": checksum_url,
        }

    size_raw = exe_asset.get("size")
    size = int(size_raw) if isinstance(size_raw, int) and size_raw >= 0 else None
    return {
        "asset_name": str(exe_asset.get("name") or ASSET_NAME),
        "download_url": str(exe_asset.get("browser_download_url") or ""),
        "asset_size": size,
        "sha256": _extract_digest(exe_asset),
        "checksums_url": checksum_url,
    }


def app_info() -> dict[str, Any]:
    return {
        "version": __version__,
        "repo_url": REPO_URL,
        "release_url": RELEASES_URL,
        "can_auto_update": is_frozen_windows(),
    }


def get_update_state() -> dict[str, Any]:
    with _state_lock:
        return dict(_update_state)


def _set_update_state(**fields: Any) -> dict[str, Any]:
    with _state_lock:
        _update_state.update(fields)
        return dict(_update_state)


def _headers() -> dict[str, str]:
    return {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"DiscordGamesLauncher/{__version__}",
    }


def _fetch(timeout: float) -> dict[str, Any]:
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        response = client.get(RELEASE_API, headers=_headers())
        response.raise_for_status()
        payload = response.json()
    if not isinstance(payload, dict):
        raise ValueError("GitHub returned an unexpected release payload")
    return payload


def _fetch_text(url: str, timeout: float = 10.0) -> str:
    if not is_trusted_url(url):
        raise UpdateError(f"Refusing to fetch checksums from untrusted URL: {url}")
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        response = client.get(url, headers={"User-Agent": f"DiscordGamesLauncher/{__version__}"})
        response.raise_for_status()
        return response.text


def check(force: bool = False, timeout: float = 5.0) -> dict[str, Any]:
    global _cache
    now = time.monotonic()
    with _lock:
        if not force and _cache is not None and now - _cache[0] < CACHE_SECONDS:
            return dict(_cache[1])

    result: dict[str, Any] = {
        **app_info(),
        "latest": None,
        "update_available": False,
        "notes": None,
        "published_at": None,
        "asset_name": None,
        "download_url": None,
        "asset_size": None,
        "sha256": None,
        "checksums_url": None,
        "error": None,
    }
    try:
        payload = _fetch(timeout)
        tag = str(payload.get("tag_name") or "").strip()
        if not tag:
            raise ValueError("GitHub returned no release tag")
        latest = tag.lstrip("vV")
        assets = _select_assets(payload)
        notes_raw = str(payload.get("body") or "").strip()
        result.update(assets)
        result["latest"] = latest
        result["release_url"] = str(payload.get("html_url") or RELEASES_URL)
        result["published_at"] = payload.get("published_at")
        result["notes"] = notes_raw[:4000] if notes_raw else None
        result["update_available"] = is_newer(latest, __version__)
        result["can_auto_update"] = bool(
            is_frozen_windows() and assets.get("download_url")
        )
    except (httpx.HTTPError, ValueError) as exc:
        result["error"] = str(exc)

    with _lock:
        _cache = (time.monotonic(), dict(result))
    return result


def _expected_sha256(release: dict[str, Any]) -> str | None:
    direct = release.get("sha256")
    if isinstance(direct, str) and _SHA256_RE.match(direct):
        return direct.lower()
    checksums_url = release.get("checksums_url")
    if isinstance(checksums_url, str) and checksums_url:
        text = _fetch_text(checksums_url)
        asset_name = str(release.get("asset_name") or ASSET_NAME)
        parsed = parse_sha256_file(text, filename=asset_name)
        if parsed is None:
            raise UpdateError(f"Checksum file did not contain an entry for {asset_name}")
        return parsed
    return None


def download_update(
    release: dict[str, Any] | None = None,
    on_progress: Callable[[dict[str, Any]], None] | None = None,
    target_dir: Path | None = None,
    timeout: float = 120.0,
) -> dict[str, Any]:
    if not _download_lock.acquire(blocking=False):
        raise UpdateError("An update download is already in progress.")
    try:
        return _download_update_locked(
            release=release,
            on_progress=on_progress,
            target_dir=target_dir,
            timeout=timeout,
        )
    finally:
        _download_lock.release()


def _download_update_locked(
    release: dict[str, Any] | None = None,
    on_progress: Callable[[dict[str, Any]], None] | None = None,
    target_dir: Path | None = None,
    timeout: float = 120.0,
) -> dict[str, Any]:
    info = release if release is not None else check(force=True)
    if info.get("error"):
        raise UpdateError(f"Could not check for updates: {info['error']}")
    if not info.get("update_available"):
        raise UpdateError("Already on the latest version.")

    download_url = str(info.get("download_url") or "")
    latest = str(info.get("latest") or "").strip()
    if not download_url or not latest:
        raise UpdateError("The latest release has no Windows executable attached.")
    if not is_trusted_url(download_url):
        raise UpdateError(f"Refusing to download update from untrusted host: {download_url}")

    dest_dir = updates_dir(target_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    safe_ver = re.sub(r"[^0-9A-Za-z._-]", "_", latest)
    part_path = dest_dir / f"dcgl-{safe_ver}.exe.part"
    final_path = dest_dir / f"dcgl-{safe_ver}.exe"

    def emit(payload: dict[str, Any]) -> None:
        state = _set_update_state(**payload)
        if on_progress is not None:
            try:
                on_progress(state)
            except Exception:
                pass

    expected_hash = _expected_sha256(info)
    total = int(info.get("asset_size") or 0)
    emit(
        {
            "stage": "downloading",
            "version": latest,
            "downloaded": 0,
            "total": total,
            "percent": 0,
            "staged_path": None,
            "verified": False,
            "error": None,
        }
    )

    hasher = hashlib.sha256()
    downloaded = 0
    header_checked = False
    last_emit = 0.0
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            with client.stream(
                "GET",
                download_url,
                headers={"User-Agent": f"DiscordGamesLauncher/{__version__}"},
            ) as response:
                response.raise_for_status()
                content_length = response.headers.get("content-length")
                if content_length and content_length.isdigit():
                    total = int(content_length)
                with part_path.open("wb") as handle:
                    for chunk in response.iter_bytes(chunk_size=_CHUNK_SIZE):
                        if not chunk:
                            continue
                        if not header_checked:
                            header_checked = True
                            if not chunk.startswith(b"MZ"):
                                raise UpdateError(
                                    "Downloaded file is not a valid Windows executable."
                                )
                        handle.write(chunk)
                        hasher.update(chunk)
                        downloaded += len(chunk)
                        now = time.monotonic()
                        if now - last_emit >= 0.1 or (total > 0 and downloaded >= total):
                            last_emit = now
                            pct = (
                                min(100, int((downloaded * 100) / total))
                                if total > 0
                                else 0
                            )
                            emit(
                                {
                                    "stage": "downloading",
                                    "downloaded": downloaded,
                                    "total": total,
                                    "percent": pct,
                                }
                            )
        if downloaded == 0:
            raise UpdateError("Downloaded update file was empty.")

        emit({"stage": "verifying", "downloaded": downloaded, "total": total or downloaded, "percent": 100})
        actual_hash = hasher.hexdigest().lower()
        verified = False
        if expected_hash is not None:
            if actual_hash != expected_hash:
                raise UpdateError(
                    "SHA-256 checksum mismatch. The download was discarded."
                )
            verified = True

        os.replace(part_path, final_path)
    except Exception as exc:
        try:
            if part_path.exists():
                part_path.unlink()
        except OSError:
            pass
        message = str(exc) if isinstance(exc, UpdateError) else f"Update download failed: {exc}"
        emit({"stage": "error", "error": message})
        if isinstance(exc, UpdateError):
            raise
        raise UpdateError(message) from exc

    emit(
        {
            "stage": "ready",
            "version": latest,
            "downloaded": downloaded,
            "total": total or downloaded,
            "percent": 100,
            "staged_path": str(final_path),
            "verified": verified,
            "error": None,
        }
    )
    return {
        "ok": True,
        "version": latest,
        "path": str(final_path),
        "sha256": actual_hash,
        "verified": verified,
        "size": downloaded,
    }


def _pids_to_wait(target_exe: Path) -> list[int]:
    pids = [os.getpid()]
    target_norm = os.path.normcase(str(target_exe.resolve()))
    try:
        parent_pid = os.getppid()
        if parent_pid and parent_pid not in pids:
            parent = psutil.Process(parent_pid)
            parent_exe = Path(parent.exe())
            if os.path.normcase(parent_exe.name) == os.path.normcase(target_exe.name):
                pids.append(parent_pid)
    except (psutil.Error, OSError, ValueError):
        pass
    try:
        for proc in psutil.process_iter(["pid", "exe"]):
            pid = proc.info.get("pid")
            exe = proc.info.get("exe")
            if not pid or not exe or pid in pids:
                continue
            if os.path.normcase(str(Path(exe).resolve())) == target_norm:
                pids.append(int(pid))
    except (psutil.Error, OSError, ValueError):
        pass
    return pids


def _clean_spawn_env() -> dict[str, str]:
    """Return an environment stripped of PyInstaller onefile temp paths."""
    env = os.environ.copy()
    for key in (
        "_MEIPASS2",
        "TCL_LIBRARY",
        "TK_LIBRARY",
        "PYTHONHOME",
        "PYTHONPATH",
    ):
        env.pop(key, None)
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass and "PATH" in env:
        mei_norm = os.path.normcase(str(Path(meipass).resolve()))
        parts = [
            part
            for part in env["PATH"].split(os.pathsep)
            if part and os.path.normcase(part.rstrip("\\/")) != mei_norm
        ]
        env["PATH"] = os.pathsep.join(parts)
    return env


_SWAP_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$target = $env:DCGL_UPDATE_TARGET
$staged = $env:DCGL_UPDATE_STAGED
$logFile = $env:DCGL_UPDATE_LOG
$skipLaunch = ($env:DCGL_UPDATE_SKIP_LAUNCH -eq '1')
$backup = $target + '.old'
$waitPids = ($env:DCGL_UPDATE_PIDS -split ',') | Where-Object { $_ -match '^\d+$' } | ForEach-Object { [int]$_ }

function Write-UpdateLog([string]$msg) {
    if (-not $logFile) { return }
    try {
        $dir = Split-Path -Parent $logFile
        if ($dir -and -not (Test-Path -LiteralPath $dir)) {
            New-Item -ItemType Directory -Path $dir -Force | Out-Null
        }
        $ts = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
        Add-Content -LiteralPath $logFile -Value "$ts - $msg" -Encoding utf8
    } catch { }
}

Write-UpdateLog "Updater started (target=$target, staged=$staged, pids=$($waitPids -join ','))"

$deadline = (Get-Date).AddSeconds(30)
while ((Get-Date) -lt $deadline) {
    $alive = @()
    foreach ($p in $waitPids) {
        if (Get-Process -Id $p -ErrorAction SilentlyContinue) {
            $alive += $p
        }
    }
    if ($alive.Count -eq 0) { break }
    Start-Sleep -Milliseconds 200
}

$swapped = $false
$lastError = ''
for ($attempt = 0; $attempt -lt 40; $attempt++) {
    try {
        if (Test-Path -LiteralPath $backup) {
            Remove-Item -LiteralPath $backup -Force -ErrorAction SilentlyContinue
        }
        if (Test-Path -LiteralPath $target) {
            Move-Item -LiteralPath $target -Destination $backup -Force
        }
        try {
            Move-Item -LiteralPath $staged -Destination $target -Force
            $swapped = $true
            break
        } catch {
            $lastError = $_.Exception.Message
            if ((Test-Path -LiteralPath $backup) -and -not (Test-Path -LiteralPath $target)) {
                Move-Item -LiteralPath $backup -Destination $target -Force -ErrorAction SilentlyContinue
            }
            throw
        }
    } catch {
        $lastError = $_.Exception.Message
        Start-Sleep -Milliseconds 250
    }
}

if ($swapped) {
    Write-UpdateLog "Update swapped successfully"
    try {
        if (Test-Path -LiteralPath $backup) {
            Remove-Item -LiteralPath $backup -Force -ErrorAction SilentlyContinue
        }
    } catch { }
} else {
    Write-UpdateLog "Update swap failed after retries: $lastError"
}

foreach ($var in @('DCGL_UPDATE_TARGET','DCGL_UPDATE_STAGED','DCGL_UPDATE_PIDS','DCGL_UPDATE_LOG','DCGL_UPDATE_SKIP_LAUNCH')) {
    Remove-Item -Path "Env:$var" -ErrorAction SilentlyContinue
}

if (-not $skipLaunch -and (Test-Path -LiteralPath $target)) {
    try {
        Start-Process -FilePath $target -WorkingDirectory (Split-Path -Parent $target)
        Write-UpdateLog "Relaunched $target"
    } catch {
        Write-UpdateLog "Failed to relaunch ${target}: $($_.Exception.Message)"
    }
}

try {
    Remove-Item -LiteralPath $MyInvocation.MyCommand.Path -Force -ErrorAction SilentlyContinue
} catch { }
"""


def _check_writable(directory: Path) -> None:
    try:
        probe = directory / f".dcgl-write-test-{os.getpid()}"
        probe.write_bytes(b"")
        probe.unlink()
    except OSError as exc:
        raise UpdateError(
            f"Cannot write to {directory}. Move dcgl.exe to a user-writable folder or run as administrator."
        ) from exc


def apply_update(
    staged_path: str | Path,
    current_exe: str | Path | None = None,
    pids: list[int] | None = None,
    spawner: Callable[..., Any] | None = None,
    log_path: str | Path | None = None,
) -> dict[str, Any]:
    staged = Path(staged_path).resolve()
    if not staged.is_file():
        raise UpdateError("Staged update file is missing. Download the update again.")
    with staged.open("rb") as handle:
        if handle.read(2) != b"MZ":
            raise UpdateError("Staged update file is not a valid Windows executable.")

    if current_exe is None:
        if not is_frozen_windows():
            raise UpdateError(
                "Self-update only runs in the packaged Windows dcgl.exe build."
            )
        target = Path(sys.executable).resolve()
    else:
        target = Path(current_exe).resolve()

    _check_writable(target.parent)

    script_dir = Path(tempfile.gettempdir())
    script_path = script_dir / f"dcgl-update-{os.getpid()}.ps1"
    script_path.write_text(_SWAP_SCRIPT, encoding="utf-8")

    wait_pids = pids if pids is not None else _pids_to_wait(target)
    updater_log = (
        Path(log_path).resolve()
        if log_path is not None
        else updates_dir().parent / "logs" / "updater.log"
    )
    env = _clean_spawn_env()
    env["DCGL_UPDATE_TARGET"] = str(target)
    env["DCGL_UPDATE_STAGED"] = str(staged)
    env["DCGL_UPDATE_PIDS"] = ",".join(str(p) for p in wait_pids)
    env["DCGL_UPDATE_LOG"] = str(updater_log)

    # IMPORTANT: Never combine CREATE_NO_WINDOW with DETACHED_PROCESS on Windows;
    # the two flags are mutually exclusive and cause powershell.exe to exit
    # immediately without executing the script.
    flags = 0
    if os.name == "nt":
        flags = (
            getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
        )

    runner = spawner or subprocess.Popen
    runner(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-WindowStyle",
            "Hidden",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script_path),
        ],
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=flags,
        close_fds=True,
    )
    _set_update_state(stage="restarting")
    return {
        "ok": True,
        "message": "Installing update and restarting...",
        "target": str(target),
        "staged": str(staged),
        "script": str(script_path),
    }


def cleanup_old_binary(
    current_exe: str | Path | None = None,
    target_dir: Path | None = None,
) -> int:
    removed = 0
    if current_exe is not None or is_frozen_windows():
        target = Path(current_exe or sys.executable).resolve()
        backup = target.with_name(target.name + ".old")
        if backup.is_file():
            try:
                backup.unlink()
                removed += 1
            except OSError:
                pass

    folder = updates_dir(target_dir)
    if folder.is_dir():
        for entry in folder.iterdir():
            if not entry.is_file():
                continue
            if entry.suffix == ".part" or entry.name.startswith("dcgl-"):
                try:
                    entry.unlink()
                    removed += 1
                except OSError:
                    pass

    cutoff = time.time() - 300
    try:
        for entry in Path(tempfile.gettempdir()).glob("dcgl-update-*.ps1"):
            try:
                if entry.is_file() and entry.stat().st_mtime < cutoff:
                    entry.unlink()
            except OSError:
                pass
    except OSError:
        pass
    return removed
