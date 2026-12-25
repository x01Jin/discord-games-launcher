# Features

Discord Games Launcher simulates games for your Discord status and completes Discord quests using either a simulated game window or a local connection to Discord.

## Quests

You can choose how play quests run in **Settings -> Quest runs**:

### Game simulator mode (no Discord patch required)

- Works out of the box with an unpatched Discord client, and can also be selected when Discord is patched.
- Adds the quest's game to your **Library**, copies a small blank executable (`DummyGame.exe`) into the exact folder path and filename Discord scans for, and runs it.
- Because Discord detects the running `.exe` normally, your profile follows Discord's own Activity Privacy setting.
- **When Discord is unpatched**: Search any game from the synced Discord Catalogue (your Library games appear at the top), pick a run duration (`15 min`, `30 min`, `60 min`, or `Until stopped`), and click **Run quest**. Accept and claim the quest in Discord using the **Open Discord Quests** button.
- **When Discord is patched**: Accepts the quest automatically if needed, launches the simulated `.exe`, reads real progress from Discord, stops the window when the quest finishes, and moves to the next queued quest.

### Direct Discord mode (optional patch)

- Connects over localhost to your running Discord client without launching a game window.
- Lists desktop play quests, desktop video quests, and mobile video quests alongside your Orb balance.
- **Run** accepts the quest if needed and posts play-time heartbeats.
- **Watch** accepts video quests (desktop and mobile) and reports video progress in the background without opening a player window.
- **+ Library** on any detected play quest lets you save that quest's game straight into your Library.
- **Claim** claims finished rewards through Discord. If Discord asks for a captcha, the app brings Discord to the front so you can solve it there.
- If Discord flags your account with a quest restriction (`questAccessSuspendedUntil`), a warning banner appears and Direct Discord runs pause automatically.

### Queues and Running view

- Tick multiple quests on the Quests page and click **Start selected** to run them in order.
- Play quests and video quests run in separate lanes, so a video quest can run alongside a game quest.
- Open **Running** to see what is active right now, move queued items up or down, remove an item, or clear the queue. Active Game simulator runs also appear here even when Discord is unpatched.
- Finished runs post a Windows toast notification with the quest name and reward.

### Quest settings

Found under **Settings -> Quest runs**:

- **How quests run**: Switch between **Game simulator** and **Direct Discord**.
- **Profile status** (Direct Discord mode): **Show on profile** displays `Playing <game>` while the quest runs; **Private** earns the same time without showing a game on your profile.
- **Pause between quests**: Wait a random time between 10 seconds and `0..30` minutes before starting the next queued quest. Setting `0` starts immediately.
- **Test mode**: Stops a quest as soon as Discord confirms progress so you can test without finishing or claiming it.

## Catalogue

Browse every Windows game Discord can recognize:

- Search by game title or `.exe` filename (filtered in SQL as you type).
- Loads 200 rows per page as you scroll, mounting only visible rows.
- Select multiple games and add them together; games already in your Library are marked and skipped.
- Click **Refresh** or **Sync catalogue** to pull the latest game list from Discord.

## Library

Stores every game added from Catalogue or Quests, along with its running state and executable name:

- **Start** and **Stop** directly on each row, or **Stop all** from the header.
- Select multiple rows to remove them together, or use the row menu to remove a single game. Removal stops the process, deletes the copied files, and clears the database entry.
- **Repair** rebuilds missing dummy files, refreshes updated executable names from Discord's catalogue, and cleans up stale entries.

## Updates

Under **Settings -> Updates** (or via the **Update available** badge in the sidebar):

- Checks GitHub Releases on launch and once an hour, or on demand with **Check now**.
- Downloads `dcgl.exe` over HTTPS with a live progress bar, checks its SHA-256 hash against `SHA256SUMS.txt`, replaces the running binary safely, and restarts the app.

## Limits

- Windows 10 and 11 (64-bit) only.
- Requires the Discord desktop app.
- Only games listed in Discord's detectable games database can be simulated.
- Displays basic `Playing <game>` status without Rich Presence details.
