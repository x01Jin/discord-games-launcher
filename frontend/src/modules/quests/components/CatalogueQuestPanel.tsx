import { useMemo, useState } from "react";
import type {
  DiscordStatus,
  LibraryGame,
  QuestGame,
  SilentModeStatus,
} from "../../../shared/api-client";
import { GameArt } from "../../../shared/components/GameArt";
import {
  AlertIcon,
  DiscordIcon,
  PlayIcon,
  RefreshIcon,
  StopIcon,
  TrashIcon,
} from "../../../shared/components/icons";
import { SearchField } from "../../../shared/components/SearchField";
import {
  Button,
  Chip,
  EmptyState,
  ProgressBar,
  Skeleton,
  StatusDot,
} from "../../../shared/components/primitives";
import { useDebouncedValue } from "../../../shared/hooks/useDebouncedValue";
import { formatDuration, formatPercent, formatProgress } from "../../../shared/lib/format";
import {
  flattenedGames,
  useCatalogueGames,
  useSyncCatalogue,
} from "../../catalogue/hooks/useCatalogue";
import { useLibraryGames } from "../../library/hooks/useLibrary";

const NO_LIBRARY: LibraryGame[] = [];

const DURATION_OPTIONS = [
  { minutes: 15, label: "15 min" },
  { minutes: 30, label: "30 min" },
  { minutes: 60, label: "60 min" },
  { minutes: 0, label: "Until stopped" },
] as const;

interface Props {
  status: DiscordStatus | undefined;
  silent: SilentModeStatus | undefined;
  error: string | null;
  activeQuests: QuestGame[];
  connecting: boolean;
  starting: boolean;
  disabling: boolean;
  startingGameId: string | null;
  stoppingQuestId: string | null;
  onConnect: () => void;
  onStartDiscord: () => void;
  onOpenDiscordQuests: () => void;
  onDisableSilent: () => void;
  onStartCatalogueQuest: (gameId: string, targetMinutes: number) => void;
  onStopQuest: (questId: string) => void;
}

export function CatalogueQuestPanel({
  status,
  silent,
  error,
  activeQuests,
  connecting,
  starting,
  disabling,
  startingGameId,
  stoppingQuestId,
  onConnect,
  onStartDiscord,
  onOpenDiscordQuests,
  onDisableSilent,
  onStartCatalogueQuest,
  onStopQuest,
}: Props) {
  const [search, setSearch] = useState("");
  const [minutes, setMinutes] = useState<number>(15);
  const debounced = useDebouncedValue(search, 200);

  const catalogue = useCatalogueGames(debounced);
  const library = useLibraryGames();
  const syncCatalogue = useSyncCatalogue();

  const catalogueGames = useMemo(
    () => flattenedGames(catalogue.data),
    [catalogue.data],
  );
  const libraryGames = library.data?.games ?? NO_LIBRARY;

  const runningByAppId = useMemo(() => {
    const map = new Map<string, QuestGame>();
    for (const quest of activeQuests) {
      if (quest.application_id) map.set(quest.application_id, quest);
    }
    return map;
  }, [activeQuests]);

  const notInstalled = status?.installed === false;
  const running = Boolean(status?.running);
  const patched = Boolean(silent?.enabled ?? status?.silent);

  const patchAction = running
    ? {
        label: patched ? "Restart Discord" : "Patch Discord (optional)",
        onClick: onConnect,
        busy: connecting,
      }
    : {
        label: patched ? "Start Discord" : "Patch & open Discord",
        onClick: onStartDiscord,
        busy: starting,
      };

  const bannerText = notInstalled
    ? "Discord desktop app was not found on this PC."
    : !running
      ? patched
        ? "Discord patch is ready. Start Discord to load quests automatically, or run any game below."
        : "Discord is closed. Open Discord, accept your quest, and run the game below."
      : patched
        ? "Discord patch is ready. Restart Discord once to load quests automatically, or run any game below."
        : "Using Game simulator mode (no Discord patch needed). Want automatic quest lists and video quests?";

  const filtered = debounced.trim().length > 0;
  const rows = useMemo(() => {
    if (filtered) {
      return catalogueGames.slice(0, 60).map((game) => ({
        id: game.id,
        name: game.name,
        icon_hash: game.icon_hash,
        process_name: game.win_exes[0] ?? "",
        in_library: game.in_library,
      }));
    }
    const seen = new Set<string>();
    const combined: {
      id: string;
      name: string;
      icon_hash: string | null;
      process_name: string;
      in_library: boolean;
    }[] = [];
    for (const game of libraryGames) {
      seen.add(game.game_id);
      combined.push({
        id: game.game_id,
        name: game.name,
        icon_hash: game.icon_hash,
        process_name: game.process_name,
        in_library: true,
      });
    }
    for (const game of catalogueGames.slice(0, 40)) {
      if (seen.has(game.id)) continue;
      combined.push({
        id: game.id,
        name: game.name,
        icon_hash: game.icon_hash,
        process_name: game.win_exes[0] ?? "",
        in_library: game.in_library,
      });
    }
    return combined;
  }, [filtered, catalogueGames, libraryGames]);

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="border-b border-line bg-raised/60 px-5 py-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <DiscordIcon size={16} className="shrink-0 text-[#5865f2]" />
          <StatusDot tone={running ? "success" : "neutral"} />
          <p className="min-w-0 flex-1 text-[12px] leading-[18px] text-muted">
            {bannerText}
          </p>
          <div className="flex flex-wrap items-center gap-1.5">
            {!notInstalled ? (
              <>
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={onOpenDiscordQuests}
                  title="Open Discord's Quests page to accept quests or claim rewards"
                >
                  Open Discord Quests
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  busy={patchAction.busy}
                  icon={<PlayIcon size={10} />}
                  onClick={patchAction.onClick}
                  title="Optional: enables automatic quest reading, video quests, and in-app claiming"
                >
                  {patchAction.label}
                </Button>
              </>
            ) : null}
            {patched ? (
              <Button
                size="sm"
                variant="ghost"
                busy={disabling}
                icon={<TrashIcon size={11} />}
                onClick={onDisableSilent}
                title="Remove the Discord patch and restore original shortcuts"
              >
                Remove patch
              </Button>
            ) : null}
          </div>
        </div>

        <ol className="mt-2.5 grid grid-cols-3 gap-2 rounded-[6px] border border-line/80 bg-base/45 px-3 py-2 text-[11px] leading-[16px] text-subtle">
          <li>
            <span className="font-semibold text-ink">1. Accept in Discord</span>
            <span className="block">
              Open Discord Quests and click Accept on the game quest.
            </span>
          </li>
          <li>
            <span className="font-semibold text-ink">2. Pick game &amp; time</span>
            <span className="block">
              Search the quest&apos;s game below (most quests need 15 min).
            </span>
          </li>
          <li>
            <span className="font-semibold text-ink">3. Click Run quest</span>
            <span className="block">
              Adds the game to Library and simulates it so Discord counts time.
            </span>
          </li>
        </ol>

        {error && !notInstalled ? (
          <div className="mt-2 flex items-start gap-2 rounded-[5px] border border-line-strong bg-base/50 px-2.5 py-1.5 text-[12px] text-muted">
            <span className="pt-0.5 text-warning">
              <AlertIcon size={13} />
            </span>
            <span className="min-w-0 flex-1 break-words">{error}</span>
          </div>
        ) : null}
      </div>

      {activeQuests.length > 0 ? (
        <div className="border-b border-line bg-base/40">
          <div className="flex items-center justify-between px-5 pt-2.5 pb-1">
            <span className="text-[11px] font-bold uppercase tracking-[0.02em] text-subtle">
              Currently running
            </span>
            <span className="text-[11px] text-subtle">
              Discord detects the game within ~15 seconds
            </span>
          </div>
          {activeQuests.map((quest) => {
            const isRunning = quest.state === "running";
            return (
              <div
                key={quest.id}
                className="flex items-center gap-3 border-t border-line/60 px-5 py-2.5"
              >
                <GameArt
                  name={quest.game_name}
                  gameId={quest.application_id}
                  iconHash={quest.icon_hash}
                  size={36}
                />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <p className="truncate-1 text-[13px] font-medium text-ink">
                      {quest.name}
                    </p>
                    {isRunning ? (
                      <Chip tone="success">Running</Chip>
                    ) : (
                      <Chip tone="accent">Queued</Chip>
                    )}
                    <Chip>Game simulator</Chip>
                  </div>
                  <p className="truncate-1 font-mono text-[11px] text-subtle">
                    {quest.process_name ?? "Simulated process"}
                  </p>
                  {isRunning ? (
                    quest.target_seconds > 0 ? (
                      <div className="mt-1.5 flex max-w-[400px] items-center gap-2">
                        <ProgressBar
                          value={quest.progress}
                          tone="accent"
                          label={quest.name + " timer"}
                        />
                        <span className="shrink-0 text-[11px] tabular-nums text-subtle">
                          {formatPercent(quest.progress)} ·{" "}
                          {formatProgress(
                            quest.progress_seconds,
                            quest.target_seconds,
                          )}
                        </span>
                      </div>
                    ) : (
                      <p className="mt-1 text-[11px] tabular-nums text-subtle">
                        Elapsed {formatDuration(quest.progress_seconds)} · runs
                        until you press Stop
                      </p>
                    )
                  ) : null}
                </div>
                <Button
                  size="sm"
                  variant="secondary"
                  busy={stoppingQuestId === quest.id}
                  icon={<StopIcon size={11} />}
                  onClick={() => onStopQuest(quest.id)}
                >
                  Stop
                </Button>
              </div>
            );
          })}
        </div>
      ) : null}

      <div className="flex flex-wrap items-center gap-3 border-b border-line bg-base/30 px-5 py-2">
        <div className="min-w-[240px] max-w-[420px] flex-1">
          <SearchField
            value={search}
            onChange={setSearch}
            placeholder="Search a game by name or .exe file"
          />
        </div>
        <div className="flex items-center gap-2">
          <span className="text-[11px] text-subtle">Run for:</span>
          <div
            role="group"
            aria-label="Quest run duration"
            className="flex shrink-0 items-center overflow-hidden rounded-[4px] border border-line-strong"
          >
            {DURATION_OPTIONS.map((option) => {
              const active = minutes === option.minutes;
              return (
                <button
                  key={option.minutes}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setMinutes(option.minutes)}
                  className={
                    "h-7 px-2.5 text-[12px] transition-colors " +
                    (active
                      ? "bg-active text-ink"
                      : "text-muted hover:bg-hover hover:text-ink")
                  }
                >
                  {option.label}
                </button>
              );
            })}
          </div>
        </div>
      </div>

      <div className="scroll-thin min-h-0 flex-1 overflow-y-auto">
        {catalogue.isLoading && rows.length === 0 ? (
          <div className="space-y-2.5 px-5 py-4">
            {[0, 1, 2, 3, 4].map((idx) => (
              <Skeleton key={idx} className="h-11 w-full" />
            ))}
          </div>
        ) : rows.length === 0 ? (
          <EmptyState
            title={
              filtered
                ? "No games match that search"
                : "Game list is not loaded yet"
            }
            description={
              filtered
                ? "Try a shorter name or the game's .exe filename."
                : "Load Discord's game list once so you can pick any quest game here."
            }
            action={
              filtered ? (
                <Button onClick={() => setSearch("")}>Clear search</Button>
              ) : (
                <Button
                  variant="primary"
                  icon={<RefreshIcon size={13} />}
                  busy={syncCatalogue.isPending}
                  onClick={() => syncCatalogue.mutate()}
                >
                  Load game list
                </Button>
              )
            }
          />
        ) : (
          <>
            {!filtered && libraryGames.length > 0 ? (
              <p className="border-b border-line/60 px-5 py-1.5 text-[11px] text-subtle">
                Your Library games appear first. Clicking Run quest adds any new
                game to your Library automatically.
              </p>
            ) : null}
            {rows.map((game) => {
              const active = runningByAppId.get(game.id);
              const isRunning = active?.state === "running";
              const isQueued = Boolean(active?.queued && !isRunning);
              return (
                <div
                  key={game.id}
                  className="row-skip flex items-center gap-3 border-b border-line px-5 py-2.5 transition-colors duration-100 hover:bg-hover"
                >
                  <GameArt
                    name={game.name}
                    gameId={game.id}
                    iconHash={game.icon_hash}
                    size={36}
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <p
                        className="truncate-1 text-[14px] font-medium text-ink"
                        title={game.name}
                      >
                        {game.name}
                      </p>
                      {game.in_library ? <Chip>In library</Chip> : null}
                      {isRunning ? <Chip tone="success">Running</Chip> : null}
                      {isQueued ? <Chip tone="accent">Queued</Chip> : null}
                    </div>
                    <p
                      className="truncate-1 font-mono text-[11px] text-subtle"
                      title={game.process_name}
                    >
                      {game.process_name || "Windows executable"}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    {isRunning && active ? (
                      <Button
                        size="sm"
                        variant="secondary"
                        busy={stoppingQuestId === active.id}
                        icon={<StopIcon size={11} />}
                        onClick={() => onStopQuest(active.id)}
                      >
                        Stop
                      </Button>
                    ) : (
                      <Button
                        size="sm"
                        variant="primary"
                        disabled={isQueued}
                        busy={startingGameId === game.id}
                        icon={<PlayIcon size={11} />}
                        onClick={() => onStartCatalogueQuest(game.id, minutes)}
                        title="Adds this game to your Library and runs the simulated exe at its expected path"
                      >
                        {isQueued ? "Queued" : "Run quest"}
                      </Button>
                    )}
                  </div>
                </div>
              );
            })}
          </>
        )}
      </div>
    </div>
  );
}
