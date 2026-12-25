import type { QuestPrefs } from "../../../shared/api-client";
import { Switch } from "../../../shared/components/primitives";
import { Panel } from "./SettingsPrimitives";

export function QuestRunPanel({
  prefs,
  connected,
  onPrefs,
  tailDraft,
  onTailDraft,
  onCommitTail,
}: {
  prefs: QuestPrefs | undefined;
  connected: boolean;
  onPrefs: (values: Partial<QuestPrefs>) => void;
  tailDraft: string | null;
  onTailDraft: (value: string) => void;
  onCommitTail: () => void;
}) {
  const method = prefs?.quest_method ?? "heartbeat";
  const effectiveSimulator = !connected || method === "dummy";

  return (
    <Panel
      title="Quest runs"
      description="Pick how game quests run, whether they show on your profile, and how long to pause between queued quests."
    >
      <div className="flex items-center justify-between gap-4 border-t border-line/70 py-2.5 first:border-t-0">
        <div className="min-w-0 flex-1">
          <p className="text-[12px] font-medium text-ink">How quests run</p>
          <p className="mt-0.5 text-[12px] leading-[18px] text-subtle">
            <strong className="font-medium text-muted">Game simulator</strong>{" "}
            adds the quest game to your Library and runs a tiny blank window
            with the game&apos;s filename so Discord counts play time naturally.
            Works without patching Discord.
          </p>
          <p className="mt-1 text-[12px] leading-[18px] text-subtle">
            <strong className="font-medium text-muted">Direct Discord</strong>{" "}
            talks directly to your running Discord app to finish play and video
            quests without opening a game window. Needs the optional Discord
            patch below.
          </p>
          {!connected ? (
            <p className="mt-1.5 text-[11px] leading-[16px] text-[#b8bdff]">
              Discord is not patched right now, so quests automatically use Game
              simulator mode.
            </p>
          ) : null}
        </div>
        <div
          role="group"
          aria-label="How quests run"
          className="flex shrink-0 overflow-hidden rounded-[4px] border border-line-strong"
        >
          {(
            [
              ["dummy", "Game simulator"],
              ["heartbeat", "Direct Discord"],
            ] as const
          ).map(([value, label]) => {
            const active = method === value;
            return (
              <button
                key={value}
                type="button"
                aria-pressed={active}
                onClick={() => {
                  if (!active) onPrefs({ quest_method: value });
                }}
                className={
                  "h-7 px-2.5 text-[12px] transition-colors " +
                  (active
                    ? "bg-active text-ink"
                    : "text-muted hover:bg-hover hover:text-ink")
                }
              >
                {label}
              </button>
            );
          })}
        </div>
      </div>

      <div className="flex items-center justify-between gap-4 border-t border-line/70 py-2.5">
        <div className="min-w-0 flex-1">
          <p className="text-[12px] font-medium text-ink">Profile status</p>
          <p className="mt-0.5 text-[12px] leading-[18px] text-subtle">
            {!connected
              ? "Show on profile displays \"Playing <game>\" normally. To pause Discord's \"Share my activity\" automatically during private quest runs, connect Discord below or toggle Activity Privacy in Discord."
              : effectiveSimulator
                ? "Show on profile displays \"Playing <game>\" normally. Private temporarily pauses Discord's \"Share my activity\" setting while the simulated game runs so Discord still counts the quest without showing it on your profile, then restores it automatically."
                : "Show on profile displays \"Playing <game>\" while the quest runs. Private temporarily pauses Discord's \"Share my activity\" setting while letting Discord detect the game locally for quest credit, then restores it automatically."}
          </p>
        </div>
        <div
          role="group"
          aria-label="Profile status"
          className="flex shrink-0 overflow-hidden rounded-[4px] border border-line-strong"
        >
          {(
            [
              ["activity", "Show on profile"],
              ["silent", "Private"],
            ] as const
          ).map(([mode, label]) => {
            const active = (prefs?.run_mode ?? "activity") === mode;
            return (
              <button
                key={mode}
                type="button"
                aria-pressed={active}
                onClick={() => {
                  if (!active) onPrefs({ run_mode: mode });
                }}
                className={
                  "h-7 px-2.5 text-[12px] transition-colors " +
                  (active
                    ? "bg-active text-ink"
                    : "text-muted hover:bg-hover hover:text-ink")
                }
              >
                {label}
              </button>
            );
          })}
        </div>
      </div>

      <div className="flex items-center justify-between gap-4 border-t border-line/70 py-2.5">
        <div className="min-w-0 flex-1">
          <p className="text-[12px] font-medium text-ink">Post-quest session tail</p>
          <p className="mt-0.5 text-[12px] leading-[18px] text-subtle">
            Keeps a finished game&apos;s Playing status (or simulated window)
            open for a random 40% to 100% of this duration before closing and
            moving to the next quest, so sessions do not end on the exact target
            second. Set 0 to stop immediately.
          </p>
        </div>
        <label className="flex shrink-0 items-center gap-1.5">
          <input
            type="number"
            min={0}
            max={30}
            value={tailDraft ?? String(prefs?.play_session_tail_min ?? 2)}
            onChange={(event) => onTailDraft(event.target.value)}
            onBlur={onCommitTail}
            onKeyDown={(event) => {
              if (event.key === "Enter") event.currentTarget.blur();
            }}
            className="h-7 w-14 rounded-[4px] border border-line-strong bg-base px-2 text-right text-[12px] tabular-nums text-ink outline-none focus:border-accent"
            aria-label="Pause between quests in minutes"
          />
          <span className="text-[12px] text-subtle">min</span>
        </label>
      </div>

      <div className="flex items-center justify-between gap-4 border-t border-line/70 py-2.5">
        <div className="min-w-0 flex-1">
          <p className="text-[12px] font-medium text-ink">Test mode</p>
          <p className="mt-0.5 text-[12px] leading-[18px] text-subtle">
            Runs a quest just long enough to confirm Discord counts progress,
            then stops early. The quest stays unfinished so you can test safely.
          </p>
        </div>
        <Switch
          checked={prefs?.test_mode ?? false}
          onChange={(next) => onPrefs({ test_mode: next })}
          label="Test mode"
          hideLabel
        />
      </div>
    </Panel>
  );
}
