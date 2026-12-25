<div align="center">

# Discord Games Launcher

<img src="assets/dcgl.png" alt="Discord Games Launcher" width="256">

A Windows app that shows a game as playing on Discord without owning it, and finishes Discord quests either by running a tiny game simulator window or by talking to your running Discord app.

</div>

## Screenshots

| [![Quests view with desktop and video quests, their state, and the action that fits](docs/images/quests.png)](docs/images/quests.png) | [![Catalogue search results showing the Windows executable for each game](docs/images/catalogue.png)](docs/images/catalogue.png) |
| --- | --- |
| [![Library listing games and whether their dummy process is running](docs/images/library.png)](docs/images/library.png) | [![Settings showing the Discord client state and the launch patch entries](docs/images/settings.png)](docs/images/settings.png) |

[![Running view with the video being credited, a running game, and the queue of what runs next](docs/images/running.png)](docs/images/running.png)

## How it works

Discord scans your running Windows processes every 15 seconds and matches `.exe` paths against its game list. When you run a game from your Library (or run a quest in **Game simulator** mode), the app copies a tiny blank template window to the exact path and filename Discord expects and launches it. Discord then shows `Playing <game>` for as long as that window stays open.

Quests support two modes that you can switch anytime in **Settings -> Quest runs**:

- **Game simulator (works without patching Discord)**: Adds the quest game to your Library, places a tiny blank `.exe` at the path Discord looks for, and runs it so Discord counts your play time normally. If you never patch Discord, the Quests page defaults to this mode automatically.
- **Direct Discord (optional patch)**: Connects locally to your running Discord app to list your active quests, finish play and video quests without opening a game window, and claim finished rewards.

> [!CAUTION]
> Discord has been enforcing against quest automation since April 2026 and can place temporary quest restrictions on accounts. Direct Discord runs pause automatically if Discord flags your account with a quest restriction. Use quest automation at your own risk.

## Quests

- **Without patching Discord (Game simulator mode)**: Accept the quest inside Discord, search or pick the game on the Quests page, set the duration (15 min, 30 min, 60 min, or until stopped), and press **Run quest**. The game is added to your Library and simulated automatically.
- **With the optional Discord patch**: Lists your active desktop play and video quests (including mobile videos), shows your Orb balance, lets you filter, sort, and queue quests, adds detected quest games to your Library in one click (or automatically in Game simulator mode), and claims finished rewards.
- Finished quests post a Windows notification so a queue can run in the background.

## Catalogue and Library

- **Catalogue**: Browse or search over 20,000 Windows games Discord can detect by game name or `.exe` filename. Add one game or select several at once.
- **Library**: Holds every game you added from Catalogue or Quests. Start and Stop individual games, Stop all at once, remove games and their files cleanly, or run Repair if files went missing.

## Download and updates

Download `dcgl.exe` from [GitHub Releases](https://github.com/x01Jin/discord-games-launcher/releases). There is no installer. Put `dcgl.exe` in any normal folder (outside `Program Files`) and run it.

When a new version comes out, the sidebar shows an **Update available** badge. Open **Settings -> Updates** to download the new build in-app, verify its SHA-256 checksum against `SHA256SUMS.txt`, swap `dcgl.exe`, and restart automatically.

## Quick start

1. Run `dcgl.exe`. On first launch it loads Discord's game list automatically in the background.
2. Open **Quests**. Use **Game simulator** mode right away without touching Discord, or turn on the optional Discord patch if you want automatic quest lists and video quests.
3. Switch between **Game simulator** and **Direct Discord** anytime in **Settings -> Quest runs**.
4. To display any other game on your profile, find it in **Catalogue**, add it to **Library**, and press **Start**.

## Requirements

- Windows 10 or 11 (64-bit)
- The Discord desktop app (not the browser version)
- About 500 MB of free disk space
- Internet on first launch to download Discord's game list

## Limits

- Windows only. Discord detects running games differently on macOS and Linux.
- Only games in Discord's detectable games list can be simulated.
- Shows basic `Playing <game>` status without custom Rich Presence text.
- Does not launch real games.

## Documentation

Read the [documentation index](docs/index.md) for user guides, troubleshooting, architecture, and build instructions. See [CONTRIBUTING.md](CONTRIBUTING.md) for local setup and PR checks, and [SECURITY.md](SECURITY.md) for reporting vulnerabilities.
