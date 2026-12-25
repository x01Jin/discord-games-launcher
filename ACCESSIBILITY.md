# Accessibility

Discord Games Launcher aims to stay usable with a keyboard, clear contrast, and assistive tools on Windows 10 and 11.

## Supported environments

- Windows 10 and Windows 11 (64-bit) using Microsoft Edge WebView2 (via `pywebview`).
- Keyboard-only navigation across all pages, toolbars, menus, and confirmation dialogs.

## What is built in

- **Keyboard focus and dialogs**: Modal dialogs trap Tab focus inside the dialog, close on `Escape`, and restore focus to the control that opened them.
- **Semantic controls and labels**: Navigation uses `aria-current="page"`, toggles use `role="switch"` with `aria-checked`, checkboxes use `role="checkbox"`, progress bars expose `role="progressbar"` with current percentage, and icon-only buttons carry accessible labels.
- **High-contrast dark palette**: Primary text, status chips, and focus outlines are tuned for readability against the dark background.

## Known limitations

- The Catalogue uses virtualized rows to stay fast with 20,000+ games. Screen readers may announce only the currently rendered window of rows until you scroll or filter with search.
- The dummy game helper window (`DummyGame.exe`) is a small Tkinter window that starts minimized to the taskbar and is not intended for direct interaction.
- In-app Discord captcha challenges happen inside Discord's own desktop window, outside this app's UI.

## Reporting an accessibility barrier

If something is hard to reach by keyboard, unclear with a screen reader, or has poor contrast, please open a bug report in [GitHub Issues](https://github.com/x01Jin/discord-games-launcher/issues/new/choose) and mention:

- Which page or dialog you were on.
- Your Windows version and any assistive software you used (such as NVDA or Narrator).
- What you expected to happen versus what actually happened.
