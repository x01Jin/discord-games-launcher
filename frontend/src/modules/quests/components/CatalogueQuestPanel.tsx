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
  const trimmed = debounced.trim();
  const searching = trimmed.length > 0;

  const catalogue = useCatalogueGames(trimmed);
  const library = useLibraryGames();
  const syncCatalogue = useSyncCatalogue();

  const catalogueGames = useMemo(
    () => (searching ? flattenedGames(catalogue.data) : []),
    [searching, catalogue.data],
  );
  const libraryGames = library.data?.games ?? NO_LIBRARY;
  const catalogueEmpty =
    !catalogue.isLoading && (catalogue.data?.pages[0]?.total ?? 0) === 0;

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
        label: patched ? "Restart Discord" : "Patch & restart Discord",
        onClick: onConnect,
        busy: connecting,
      }
    : {
        label: patched ? "Start Discord" : "Patch & open Discord",
        onClick: onStartDiscord,
        busy: starting,
      };

  const title = notInstalled
    ? "Discord desktop app was not found"
    : !running
      ? patched
        ? "Start Discord to list your active quests"
        : "Connect Discord to auto-list your quests"
      : patched
        ? "Restart Discord once to finish setup"
        : "Auto-list your active Discord quests";

  const description = notInstalled
    ? "Install and sign in to the Discord desktop app to complete quests."
    : patched
      ? "The launch flag is already in place. Restart Discord once so this page can read your active quests, timers, and rewards automatically."
      : "Discord only shows your active quests to the signed-in client. Adding the optional launch flag lets this app read your live quest list automatically, and you can still run every quest using Game simulator mode.";

  const searchRows = useMemo(
    () =>
      catalogueGames.slice(0, 40).map((game) => ({
        id: game.id,
        name: game.name,
        icon_hash: game.icon_hash,
        process_name: game.win_exes[0] ?? "",
        in_library: game.in_library,
      })),
    [catalogueGames],
  );

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="border-b border-line bg-raised/60 px-5 py-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2">
              <DiscordIcon size={17} className="shrink-0 text-[#5865f2]" />
              <h2 className="text-[14px] font-semibold text-ink">{title}</h2>
              <StatusDot tone={running ? "success" : "neutral"} />
            </div>
            <p className="mt-1 text-[12px] leading-[18px] text-muted">
              {description}
            </p>
          </div>
          <div className="flex shrink-0 flex-wrap items-center gap-2">
            {!notInstalled ? (
              <>
                <Button
                  size="sm"
                  variant="primary"
                  busy={patchAction.busy}
                  icon={<PlayIcon size={10} />}
                  onClick={patchAction.onClick}
                  title="Adds the local-only launch flag so your active quests appear automatically (works with Game simulator too)"
                >
                  {patchAction.label}
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={onOpenDiscordQuests}
                  title="Open Discord's Quests page to accept quests or claim rewards"
                >
                  Open Discord Quests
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
                title="Remove the launch flag and restore original Discord shortcuts"
              >
                Remove patch
              </Button>
            ) : null}
          </div>
        </div>

        {error && !notInstalled ? (
          <div className="mt-3 flex items-start gap-2 rounded-[5px] border border-line-strong bg-base/50 px-2.5 py-1.5 text-[12px] text-muted">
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
              Discord detects the simulated game within ~15 seconds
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
                      <div className="mt-1.5 flex max-w-[420px] items-center gap-2">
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
                        until stopped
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

      <div className="flex flex-wrap items-center gap-3 border-b border-line bg-base/30 px-5 py-2.5">
        <div className="min-w-[240px] max-w-[440px] flex-1">
          <SearchField
            value={search}
            onChange={setSearch}
            placeholder="Quick-run a quest game without patching (type name or .exe)"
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
        {searching ? (
          catalogue.isLoading && searchRows.length === 0 ? (
            <div className="space-y-2.5 px-5 py-4">
              {[0, 1, 2, 3].map((idx) => (
                <Skeleton key={idx} className="h-11 w-full" />
              ))}
            </div>
          ) : searchRows.length === 0 ? (
            <EmptyState
              title="No matching games found"
              description="Try a shorter game title or its .exe filename."
              action={
                <Button onClick={() => setSearch("")}>Clear search</Button>
              }
            />
          ) : (
            searchRows.map((game) => {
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
                        title="Adds this game to Library and simulates it for the chosen duration"
                      >
                        {isQueued ? "Queued" : "Run quest"}
                      </Button>
                    )}
                  </div>
                </div>
              );
            })
          )
        ) : (
          <div className="flex flex-col gap-4 px-5 py-5">
            {catalogueEmpty ? (
              <div className="flex items-center justify-between gap-3 rounded-[6px] border border-line bg-raised/40 px-4 py-3">
                <p className="text-[12px] text-muted">
                  Discord&apos;s game list has not been loaded yet. Load it once
                  to search quest games here.
                </p>
                <Button
                  size="sm"
                  variant="secondary"
                  icon={<RefreshIcon size={12} />}
                  busy={syncCatalogue.isPending}
                  onClick={() => syncCatalogue.mutate()}
                >
                  Load game list
                </Button>
              </div>
            ) : null}

            <div className="rounded-[6px] border border-line bg-raised/30 px-4 py-3">
              <p className="text-[12px] font-semibold text-ink">
                Running a quest without patching Discord
              </p>
              <ol className="mt-2 grid grid-cols-1 gap-2 text-[12px] leading-[18px] text-subtle md:grid-cols-3">
                <li>
                  <span className="font-medium text-muted">1. Accept in Discord</span>
                  <span className="block">
                    Click Open Discord Quests above and accept the game quest.
                  </span>
                </li>
                <li>
                  <span className="font-medium text-muted">2. Search the game</span>
                  <span className="block">
                    Type the quest game&apos;s name in the search box above and pick a timer.
                  </span>
                </li>
                <li>
                  <span className="font-medium text-muted">3. Run quest</span>
                  <span className="block">
                    Adds the game to Library and runs its simulated exe until the timer finishes.
                  </span>
                </li>
              </ol>
            </div>

            {libraryGames.length > 0 ? (
              <div>
                <p className="mb-2 text-[11px] font-bold uppercase tracking-[0.02em] text-subtle">
                  Quick-run from your Library
                </p>
                <div className="overflow-hidden rounded-[6px] border border-line">
                  {libraryGames.map((game) => {
                    const active = runningByAppId.get(game.game_id);
                    const isRunning = active?.state === "running";
                    const isQueued = Boolean(active?.queued && !isRunning);
                    return (
                      <div
                        key={game.game_id}
                        className="flex items-center gap-3 border-t border-line px-4 py-2 transition-colors first:border-t-0 hover:bg-hover"
                      >
                        <GameArt
                          name={game.name}
                          gameId={game.game_id}
                          iconHash={game.icon_hash}
                          size={32}
                        />
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-2">
                            <p className="truncate-1 text-[13px] font-medium text-ink">
                              {game.name}
                            </p>
                            {isRunning ? (
                              <Chip tone="success">Running</Chip>
                            ) : null}
                            {isQueued ? (
                              <Chip tone="accent">Queued</Chip>
                            ) : null}
                          </div>
                          <p className="truncate-1 font-mono text-[11px] text-subtle">
                            {game.process_name}
                          </p>
                        </div>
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
                            variant="secondary"
                            disabled={isQueued}
                            busy={startingGameId === game.game_id}
                            icon={<PlayIcon size={10} />}
                            onClick={() =>
                              onStartCatalogueQuest(game.game_id, minutes)
                            }
                          >
                            {isQueued ? "Queued" : "Run quest"}
                          </Button>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            ) : null}
          </div>
        )}
      </div>
    </div>
  );
}
