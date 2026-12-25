<div align="center">

# Discord Games Launcher

<img src="assets/dcgl.png" alt="Discord Games Launcher" width="256">

A Windows app that shows a game as playing on Discord without owning it, and finishes Discord quests either through a dummy executable at the game's expected path or through the running Discord client.

</div>

## Screenshots

| [![Quests view with desktop and video quests, their state, and the action that fits](docs/images/quests.png)](docs/images/quests.png) | [![Catalogue search results showing the Windows executable for each game](docs/images/catalogue.png)](docs/images/catalogue.png) |
| --- | --- |
| [![Library listing games and whether their dummy process is running](docs/images/library.png)](docs/images/library.png) | [![Settings showing the Discord client state and the launch patch entries](docs/images/settings.png)](docs/images/settings.png) |

[![Running view with the video being credited, a running game, and the queue of what runs next](docs/images/running.png)](docs/images/running.png)

## How it works

Discord scans running processes about every 15 seconds and matches executable paths against its game database. For library games (and for quests in Dummy exe mode), the launcher copies a prebuilt dummy executable to the path and filename Discord expects and starts it, so Discord shows "Playing <game>" while it runs. Stopping ends child processes first, then the parent.

Quests can run in two ways, controlled from **Settings -> Quest runs**:

- **Dummy exe (Library)**: Adds the quest's game to your Library, places the dummy executable at the expected directory path, and runs it so Discord detects the game naturally. Works even if you never patch Discord.
- **Patched (Heartbeat)**: Reads quests directly from the running Discord client over loopback and posts play-time heartbeats or video progress without launching an extra process.

If you choose not to patch Discord, the Quests page stays usable and automatically defaults to **Dummy exe** mode: search or pick any game from the synced Discord catalogue or your Library, choose a duration (15 min, 30 min, 60 min, or no limit), and run it directly.

> [!CAUTION]
> Discord has been enforcing against quest automation since April 2026 and can place temporary quest restrictions on accounts. Patched heartbeat runs pause automatically if Discord flags your account with a quest restriction. Use quest automation at your own risk.

## Quests

- **With Discord patched**: Lists desktop play quests and video quests (including mobile video quests) from your client, shows your Orb balance, lets you sort/filter/queue quests, adds any detected play quest game to your Library on click (or automatically when running in Dummy exe mode), and claims finished rewards.
- **Without Discord patched**: Defaults to Dummy exe mode. Pick any game from your Library or the Discord Catalogue, launch the dummy exe at its expected path, track the timer live on the Quests and Running pages, and open Discord's Quests page to accept or claim rewards.
- Finished runs post a Windows notification naming the quest and reward so queues can run in the background.

Read [docs/dev/quests.md](docs/dev/quests.md) for how the Discord client reader works.

## Catalogue

Browse every game Discord can detect as activity.

- Search by game name or Windows executable path, filtered in SQL as you type.
- 200 games per page, loaded as you scroll, with only visible rows mounted.
- Select multiple games and add them together; games already in your Library are marked and skipped.
- Only games with a Windows executable are listed.

## Library

Your saved games, including any game added from Catalogue or from Quests.

- Each row shows running or stopped and the exact executable name.
- Start and Stop per row, or Stop all from the header.
- Select rows to remove them together; removal stops the process, deletes the copied dummy files, and drops the database row.
- Repair recreates missing dummy files and refreshes outdated executable paths.

## Download and Auto-Update

Get `dcgl.exe` from [GitHub Releases](https://github.com/x01Jin/discord-games-launcher/releases). There is no installer; the executable is self-contained and fills the game database on first launch.

When a newer release is published on GitHub, the sidebar shows an **Update available** badge and **Settings -> Updates** lets you download it in-app, verify its SHA-256 hash against `SHA256SUMS.txt`, swap `dcgl.exe`, and restart automatically.

## Quick start

1. Start `dcgl.exe`. First launch syncs the game database from Discord.
2. Open **Quests**. Either pick a game right away in **Dummy exe** mode, or patch Discord once if you want automatic quest detection, video quests, and in-app claiming.
3. Switch between **Patched** and **Dummy exe** quest runs anytime under **Settings -> Quest runs**.
4. To show any other game on your profile, find it in **Catalogue**, add it to **Library**, and press **Start**.

## Requirements

- Windows 10 or 11, 64-bit
- The Discord desktop app
- 500 MB free disk space
- Internet for the initial game catalogue sync (~20,000 games)

## Limits

- Windows only. Discord's game detection works differently on macOS and Linux.
- Only games Discord already knows can be simulated.
- Shows basic "Playing" status without custom Rich Presence text.
- The catalogue comes from Discord's public detectable-applications endpoint. Cached data keeps working if the endpoint is unreachable.

## Documentation

[Documentation index](docs/index.md) covers installation, architecture, the bridge, the database, and the quest reader. See [CONTRIBUTING.md](CONTRIBUTING.md) if you want to build from source or open a pull request, and [SECURITY.md](SECURITY.md) for reporting vulnerabilities.
