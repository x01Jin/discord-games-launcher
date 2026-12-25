# Download and setup

## Requirements

- Windows 10 or 11 (64-bit)
- 4 GB of RAM (8 GB is comfortable)
- 500 MB of free disk space
- Internet on first launch to download Discord's game list
- The Discord desktop app (the browser version cannot detect running games)

## Download

Get the latest `dcgl.exe` from the [GitHub Releases page](https://github.com/x01Jin/discord-games-launcher/releases).

Put `dcgl.exe` in a normal user folder such as `Downloads` or `Documents\DiscordGamesLauncher`. Avoid `C:\Program Files` so the in-app updater can replace `dcgl.exe` without asking for administrator permission. There is no installer.

## First launch

Double-click `dcgl.exe`. It creates its data folder at `%LOCALAPPDATA%\discord-games-launcher\` and downloads Discord's game list (~20,000 games) in the background.

If the Catalogue still looks empty after a few seconds, click **Sync catalogue** in the Catalogue toolbar (or **Load game list** on the Quests page).

## Updating

The app checks GitHub Releases on launch and once an hour. When a new version is out:

1. Click the **Update available** badge at the bottom of the sidebar, or open **Settings -> Updates**.
2. Click **Download & install**.
3. The app downloads the new `dcgl.exe` over HTTPS, checks its SHA-256 hash against `SHA256SUMS.txt`, swaps the binary cleanly, and restarts on the new version.

Your Library, game database, and settings stay intact. If you prefer updating by hand, download the new `dcgl.exe` from GitHub Releases and replace your old file.

## Uninstalling

1. If you turned on the optional Discord patch, open **Settings -> Discord connection** and click **Remove patch** first so your Discord shortcuts return to normal.
2. Delete `dcgl.exe`.
3. Delete the data folder:

```cmd
rmdir /s "%LOCALAPPDATA%\discord-games-launcher"
```

Next: [Getting started](./getting-started.md), [Features](./features.md), [Troubleshooting](./troubleshooting.md).
