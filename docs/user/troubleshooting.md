# Troubleshooting

## Discord does not show a playing status

When running a game from Library or in Game simulator mode, Discord decides when to show your status. Check these in order:

1. Use the Discord desktop app, not the browser version.
2. In Discord, open **Settings -> Activity Privacy** and turn on **Share my activity** (older clients call it "Display current activity as a status message").
3. Confirm your Discord status is not set to Invisible if you want others to see it.
4. Make sure the row in Library or Quests shows **Running**.
5. Wait 15 to 30 seconds for Discord's next process scan.
6. Try a common title such as Minecraft or VALORANT to confirm detection works at all.

If it still does not appear, antivirus software may be blocking the dummy window, or Discord may be running as Administrator while the launcher is not.

## Quests are not listed automatically

You can always use **Game simulator** mode without patching Discord. If you want automatic quest lists and video quests instead:

1. Make sure the Discord desktop app is installed and signed in.
2. Click **Patch Discord (optional)** on the Quests page (or **Turn on patch** under **Settings -> Discord connection**).
3. Wait for Discord to restart once. You stay signed in, though active voice calls will disconnect during the restart.
4. Open Discord's own Quests page to confirm Discord is actually offering quests to your account right now.
5. Click **Refresh** on the Quests page.

To undo the patch anytime, open **Settings -> Discord connection** and click **Remove patch**.

## Discord flagged quest access as restricted

If the Quests page shows a yellow warning that Discord restricted quest access on your account:

- Direct Discord runs are paused automatically to avoid sending more requests while the restriction is active.
- Wait until the date shown in the banner lifts, or switch to **Game simulator** mode if you are playing normally.

## In-app update fails

- **"Cannot write to folder"**: Windows blocks normal apps from replacing files inside `C:\Program Files`. Move `dcgl.exe` to a user folder such as `Documents` or `Downloads`, or run once as Administrator.
- **"SHA-256 checksum mismatch"**: The download was interrupted or modified in transit and was discarded automatically. Try clicking **Download & install** again.
- **"Packaged Windows exe only"**: You are running from Python source rather than the packaged `dcgl.exe`. Pull the latest git changes instead.

## The launcher does not start or files go missing

Antivirus tools sometimes flag PyInstaller executables (`dcgl.exe` or `DummyGame.exe`). The entire source code and GitHub Actions build scripts are public.

1. Allow `dcgl.exe` and `%LOCALAPPDATA%\discord-games-launcher\` in Windows Security or your antivirus.
2. Open **Library** and click **Repair** to recreate any dummy executables that were quarantined.
3. If `dcgl.exe` itself will not launch, re-download it from [GitHub Releases](https://github.com/x01Jin/discord-games-launcher/releases).

## Catalogue is empty or sync fails

1. Check your internet connection. Some school or office networks block `discord.com`.
2. Click **Sync catalogue** in Catalogue (or **Load game list** on Quests).
3. Once synced once, the saved game list keeps working offline.

## Full reset

To wipe the local database, library files, settings, and logs:

1. If you turned on the Discord patch, remove it in **Settings -> Discord connection** first.
2. Delete the data folder:

```cmd
rmdir /s "%LOCALAPPDATA%\discord-games-launcher"
```

3. Start `dcgl.exe` again to start fresh.

## Reporting a bug

Open a bug report on [GitHub Issues](https://github.com/x01Jin/discord-games-launcher/issues/new/choose) and attach your app version, Windows version, quest mode, and the relevant lines from `%LOCALAPPDATA%\discord-games-launcher\logs\` (strip any personal account info first).
