import json
import os
import sys
import threading
from pathlib import Path

project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

import webview
from platformdirs import user_data_dir
from screeninfo import get_monitors

from launcher import __version__ as APP_VERSION
from launcher import updates
from launcher.api import CATALOGUE_REFRESH_SECONDS, DiscordAPIClient
from launcher.bridge import Bridge
from launcher.database import Database
from launcher.discord_native import DiscordNative
from launcher.dummy_generator import DummyGenerator
from launcher.game_manager import GameManager
from launcher.logger import GameLauncherLogger
from launcher.notifications import Notifier
from launcher.process_manager import ProcessManager
from launcher.quests import QuestService

APP_TITLE = "Discord Games Launcher"

_DWMWA_USE_IMMERSIVE_DARK_MODE = 20
_DWMWA_USE_IMMERSIVE_DARK_MODE_WIN10 = 19
_DWMWA_WINDOW_CORNER_PREFERENCE = 33
_DWMWA_BORDER_COLOR = 34
_DWMWA_CAPTION_COLOR = 35
_DWMWA_TEXT_COLOR = 36

_FRAME_BG = 0x0014151C
_FRAME_TEXT = 0x00FFFFFF

_INSTANCE_HANDLE = None


def _focus_existing_window() -> None:
    try:
        import ctypes

        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW(None, APP_TITLE)
        if hwnd:
            user32.ShowWindow(hwnd, 9)
            user32.SetForegroundWindow(hwnd)
    except (AttributeError, OSError):
        pass


def _claim_single_instance() -> bool:
    global _INSTANCE_HANDLE
    if os.name != "nt":
        return True
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype = wintypes.HANDLE
        kernel32.CreateMutexW.argtypes = [
            wintypes.LPVOID,
            wintypes.BOOL,
            wintypes.LPCWSTR,
        ]
        handle = kernel32.CreateMutexW(None, False, "Local\\DiscordGamesLauncher")
        if not handle:
            return True
        if ctypes.get_last_error() == 183:
            kernel32.CloseHandle(handle)
            _focus_existing_window()
            return False
        _INSTANCE_HANDLE = handle
        return True
    except (AttributeError, OSError):
        return True


def _release_single_instance() -> None:
    global _INSTANCE_HANDLE
    handle, _INSTANCE_HANDLE = _INSTANCE_HANDLE, None
    if handle is None or os.name != "nt":
        return
    try:
        import ctypes

        ctypes.WinDLL("kernel32", use_last_error=True).CloseHandle(handle)
    except (AttributeError, OSError):
        pass


def _report_fatal(message: str) -> None:
    if not getattr(sys, "frozen", False) or os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(
            None,
            f"The app could not start.\n\n{message}",
            APP_TITLE,
            0x10,
        )
    except (AttributeError, OSError):
        pass


def _dwm_set(hwnd: int, attr: int, value: int) -> bool:
    try:
        import ctypes

        v = ctypes.c_int(value)
        return (
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), 4)
            == 0
        )
    except (AttributeError, OSError):
        return False


def _apply_native_frame_style(window: webview.Window) -> None:
    if os.name != "nt":
        return
    native = window.native
    if native is None:
        return
    try:
        hwnd = int(native.Handle.ToInt32())
    except (AttributeError, ValueError, TypeError):
        return
    if not _dwm_set(hwnd, _DWMWA_USE_IMMERSIVE_DARK_MODE, 1):
        _dwm_set(hwnd, _DWMWA_USE_IMMERSIVE_DARK_MODE_WIN10, 1)
    _dwm_set(hwnd, _DWMWA_CAPTION_COLOR, _FRAME_BG)
    _dwm_set(hwnd, _DWMWA_TEXT_COLOR, _FRAME_TEXT)
    _dwm_set(hwnd, _DWMWA_BORDER_COLOR, _FRAME_BG)
    _dwm_set(hwnd, _DWMWA_WINDOW_CORNER_PREFERENCE, 2)


def _resolve_frontend_url() -> str:
    dev_url = os.environ.get("DCGL_FRONTEND_URL")
    if dev_url:
        return dev_url
    base = Path(getattr(sys, "_MEIPASS", project_root))
    entry = base / "frontend-dist" / "index.html"
    if not entry.is_file():
        raise FileNotFoundError(
            f"Frontend build not found at {entry}. "
            "Run 'npm run build' in frontend/ or set DCGL_FRONTEND_URL."
        )
    return str(entry)


def initialize_components():
    app_data_dir = Path(user_data_dir("discord-games-launcher", appauthor=False))
    db_path = app_data_dir / "launcher.db"
    cache_dir = app_data_dir / "cache"
    games_dir = app_data_dir / "games"

    app_data_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)
    games_dir.mkdir(parents=True, exist_ok=True)

    print(f"Data directory: {app_data_dir}")

    logger = GameLauncherLogger()
    logger.app_start()

    database = Database(db_path, logger=logger)
    api_client = DiscordAPIClient(database, cache_dir, logger=logger)
    dummy_generator = DummyGenerator(games_dir)
    process_manager = ProcessManager(database, dummy_generator, logger=logger)
    game_manager = GameManager(
        database=database,
        api_client=api_client,
        dummy_generator=dummy_generator,
        process_manager=process_manager,
        logger=logger,
    )

    try:
        repair = game_manager.repair_library(startup=True)
        print(f"Library repair: {repair}")
    except Exception as e:
        print(f"Library repair skipped: {e}")

    quest_service = QuestService(
        game_manager,
        native=DiscordNative(logger=logger),
        logger=logger,
        notifier=Notifier(logger=logger),
    )

    return game_manager, quest_service, logger


def _calculate_window_geometry() -> tuple[int, int, int, int]:
    try:
        monitors = get_monitors()
        primary = next((m for m in monitors if m.is_primary), monitors[0])
        screen_w, screen_h = primary.width, primary.height
    except (StopIteration, IndexError, OSError):
        screen_w, screen_h = 1920, 1080

    w = int(screen_w * 0.75)
    h = int(screen_h * 0.75)
    x = (screen_w - w) // 2
    y = (screen_h - h) // 2

    w = max(w, 900)
    h = max(h, 600)
    return w, h, x, y


def main():
    print(f"Discord Games Launcher v{APP_VERSION}")
    print("=" * 40)

    if not _claim_single_instance():
        print("Another copy is already running; brought it to the front.")
        return

    try:
        updates.cleanup_old_binary()
    except OSError:
        pass

    game_manager = None
    logger = None
    quest_service = None

    try:
        print("Initializing components...")
        game_manager, quest_service, logger = initialize_components()
        bridge = Bridge(game_manager, quest_service=quest_service)

        url = _resolve_frontend_url()
        print(f"Frontend: {url}")

        w, h, x, y = _calculate_window_geometry()
        print(f"Window: {w}x{h} at ({x}, {y})")

        window = webview.create_window(
            APP_TITLE,
            url=url,
            width=w,
            height=h,
            x=x,
            y=y,
            min_size=(900, 600),
            resizable=True,
            frameless=False,
            shadow=True,
            focus=True,
            background_color="#14151c",
            js_api=bridge,
        )
        if window is None:
            raise RuntimeError("Failed to create application window")

        closing = threading.Event()

        def _push(event: dict) -> None:
            if closing.is_set():
                return
            payload = json.dumps(event, separators=(",", ":"))
            try:
                window.evaluate_js(
                    f"window.dispatchEvent(new CustomEvent('dcgl',{{detail:{payload}}}))"
                )
            except Exception:
                pass

        def _catalogue_sync_loop() -> None:
            while not closing.is_set():
                try:
                    stats = game_manager.get_cache_stats()
                    empty = stats.get("cached_games", 0) == 0
                    synced, count, _skipped = game_manager.sync_games(
                        force=empty, check_remote=True
                    )
                    if synced and count > 0:
                        if logger:
                            logger.info(
                                f"Background catalogue sync updated {count:,} games"
                            )
                        _push({"type": "library_changed"})
                except Exception as exc:
                    if logger:
                        logger.warning(f"Background catalogue sync skipped: {exc}")
                if closing.wait(CATALOGUE_REFRESH_SECONDS):
                    break

        bridge.push = _push
        bridge.on_restart_requested = window.destroy
        window.events.closing += lambda *a: closing.set()
        window.events.shown += lambda *a: _apply_native_frame_style(window)
        threading.Thread(
            target=_catalogue_sync_loop,
            name="dcgl-catalogue-sync",
            daemon=True,
        ).start()

        print("Ready!")
        webview.start(debug=bool(os.environ.get("DCGL_DEBUG")))

    except Exception as e:
        print(f"Fatal error: {e}")
        import traceback

        traceback.print_exc()

        if logger:
            logger.critical(f"Fatal error: {e}")

        _report_fatal(str(e))
        sys.exit(1)
    finally:
        if quest_service:
            quest_service.shutdown()
        if game_manager:
            game_manager.process_mgr.force_cleanup_all()
        if logger:
            logger.app_exit()
        _release_single_instance()

if __name__ == "__main__":
    main()
