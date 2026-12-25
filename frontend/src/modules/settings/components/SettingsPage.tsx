import { useCallback, useState } from "react";
import { Dialog } from "../../../shared/components/Dialog";
import { PageHeader } from "../../../shared/components/PageHeader";
import { QuestRunPanel } from "./QuestRunPanel";
import { LauncherRow, Panel, Row } from "./SettingsPrimitives";
import { UpdatesPanel } from "./UpdatesPanel";
import { Button, StatusDot } from "../../../shared/components/primitives";
import {
  ChevronDownIcon,
  RefreshIcon,
  TrashIcon,
  WrenchIcon,
} from "../../../shared/components/icons";
import {
  useDisableSilentMode,
  useEnableSilentMode,
  useQuestPrefs,
  useQuestStatus,
  useQuests,
  useSetQuestPrefs,
  useSilentMode,
} from "../../../shared/hooks/useQuests";
import { useRefresh } from "../../../shared/hooks/useRefresh";
import {
  useAppInfo,
  useInstallUpdate,
  useUpdateProgress,
  useUpdateStatus,
} from "../../../shared/hooks/useUpdates";

export function SettingsPage() {
  const silent = useSilentMode();
  const status = useQuestStatus();
  const quests = useQuests();
  const prefsQuery = useQuestPrefs();
  const appInfo = useAppInfo();
  const updateStatus = useUpdateStatus();
  const updateProgress = useUpdateProgress();
  const installUpdate = useInstallUpdate();

  const { refetch: refetchSilent } = silent;
  const { refetch: refetchQuests } = quests;
  const { refetch: refetchPrefs } = prefsQuery;
  const { checkNow: checkUpdates } = updateStatus;

  const refreshAll = useCallback(async () => {
    await Promise.allSettled([
      refetchSilent(),
      refetchPrefs(),
      refetchQuests(),
      checkUpdates(),
    ]);
  }, [refetchSilent, refetchPrefs, refetchQuests, checkUpdates]);

  const { busy: refreshing, refresh } = useRefresh(refreshAll);

  const enable = useEnableSilentMode();
  const disable = useDisableSilentMode();
  const setPrefs = useSetQuestPrefs();
  const prefs = prefsQuery.data ?? quests.data?.prefs;
  const connected = Boolean(quests.data?.connected);
  const [confirmRemoval, setConfirmRemoval] = useState(false);
  const [showLaunchers, setShowLaunchers] = useState(false);
  const [tailDraft, setTailDraft] = useState<string | null>(null);

  const commitTail = () => {
    if (tailDraft === null) return;
    const minutes = Math.round(Number(tailDraft));
    setTailDraft(null);
    if (!Number.isFinite(minutes) || prefs?.play_session_tail_min === minutes) return;
    setPrefs.mutate({ play_session_tail_min: Math.min(30, Math.max(0, minutes)) });
  };

  const state = silent.data;
  const launchers = state?.launchers ?? [];
  const patched = state?.patched ?? launchers.filter((item) => item.patched).length;
  const total = state?.total ?? launchers.length;
  const allPatched = total > 0 && patched === total;

  const clientLine =
    status?.installed === false
      ? "Not installed"
      : status
        ? `${status.channel ?? "Discord"} ${status.version ?? ""}`.trim()
        : "Checking...";

  const connectionLine = !status
    ? "Checking..."
    : status.connected
      ? `Connected (local port ${status.debug_port})`
      : status.running
        ? "Open without patch (using Game simulator mode)"
        : "Discord is closed";

  const stateTone = allPatched ? "success" : patched === 0 ? "neutral" : "warning";
  const stateLabel = allPatched
    ? `Patch on (${patched} of ${total} Discord shortcuts)`
    : patched === 0
      ? "Patch off. Discord starts normally."
      : `Partially on (${patched} of ${total} Discord shortcuts)`;

  return (
    <section aria-label="Settings" className="flex h-full min-h-0 flex-col">
      <PageHeader
        title="Settings"
        subtitle="Quest mode, app updates, and the optional Discord connection."
        actions={
          <Button
            size="sm"
            variant="ghost"
            busy={refreshing}
            icon={<RefreshIcon size={13} />}
            onClick={() => void refresh()}
          >
            Refresh
          </Button>
        }
      />

      <div className="scroll-thin min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto flex w-full max-w-[880px] flex-col gap-3 px-5 py-5">
          <QuestRunPanel
            prefs={prefs}
            connected={connected}
            onPrefs={(values) => setPrefs.mutate(values)}
            tailDraft={tailDraft}
            onTailDraft={setTailDraft}
            onCommitTail={commitTail}
          />

          <UpdatesPanel
            info={appInfo.data}
            status={updateStatus.data}
            progress={updateProgress.data}
            checking={updateStatus.isFetching}
            installing={installUpdate.isPending}
            onCheck={() => void updateStatus.checkNow()}
            onInstall={() => installUpdate.mutate()}
          />

          <Panel
            title="Discord connection (optional)"
            description="Only needed if you want automatic quest lists, background video quests, and Direct Discord mode. Adds a local-only launch flag to your Discord shortcuts and can be undone in one click."
            actions={
              <>
                {patched > 0 ? (
                  <Button
                    size="sm"
                    variant="secondary"
                    icon={<TrashIcon size={12} />}
                    onClick={() => setConfirmRemoval(true)}
                    title="Restore every Discord shortcut to its original state"
                  >
                    Remove patch
                  </Button>
                ) : null}
                {!allPatched ? (
                  <Button
                    size="sm"
                    variant="secondary"
                    icon={<WrenchIcon size={12} />}
                    busy={enable.isPending}
                    onClick={() => enable.mutate()}
                  >
                    Turn on patch
                  </Button>
                ) : null}
              </>
            }
          >
            <Row label="Discord app">{clientLine}</Row>
            <Row label="Status">{connectionLine}</Row>

            <div className="mt-2.5 flex items-center justify-between gap-2 rounded-[6px] border border-line bg-base/40 px-3 py-2">
              <div className="flex items-center gap-2">
                <StatusDot tone={stateTone} />
                <span className="text-[12px] text-muted">{stateLabel}</span>
              </div>
              {launchers.length > 0 ? (
                <button
                  type="button"
                  onClick={() => setShowLaunchers((open) => !open)}
                  aria-expanded={showLaunchers}
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-subtle transition-colors hover:text-ink"
                >
                  {showLaunchers ? "Hide details" : "Show details"}
                  <ChevronDownIcon
                    size={11}
                    className={
                      "transition-transform " + (showLaunchers ? "rotate-180" : "")
                    }
                  />
                </button>
              ) : null}
            </div>

            {state?.error ? (
              <p className="mt-2 text-[12px] leading-[18px] text-[#ff8f8f]">
                {state.error}
              </p>
            ) : null}

            {showLaunchers ? (
              launchers.length > 0 ? (
                <div className="mt-2.5 space-y-2">
                  <p className="text-[11px] text-subtle">
                    Flag added:{" "}
                    <code className="font-mono text-muted">
                      --remote-debugging-port={state?.port ?? 9223}
                    </code>{" "}
                    (local loopback only, never exposed on the network).
                  </p>
                  <ul className="flex flex-col gap-1.5">
                    {launchers.map((launcher) => (
                      <LauncherRow
                        key={launcher.kind + launcher.location}
                        launcher={launcher}
                      />
                    ))}
                  </ul>
                </div>
              ) : (
                <p className="mt-2 text-[12px] leading-[18px] text-subtle">
                  No Discord shortcut or Windows startup entry was found.
                </p>
              )
            ) : null}

            <p className="mt-2.5 text-[12px] leading-[18px] text-subtle">
              Removing the patch restores your original Discord shortcuts.{" "}
              {status?.running
                ? "Discord restarts cleanly without it, and quests fall back to Game simulator mode."
                : "Discord starts normally next time you open it."}
            </p>
          </Panel>
        </div>
      </div>

      <Dialog
        open={confirmRemoval}
        title="Remove the Discord patch?"
        danger
        onClose={() => setConfirmRemoval(false)}
        description={
          <>
            {patched === 1
              ? "One Discord shortcut goes back"
              : `${patched} Discord shortcuts go back`}{" "}
            to normal.
            <br />
            {status?.running
              ? "Discord restarts now without the patch. Quests will still work in Game simulator mode."
              : "Discord starts normally next time. Quests will still work in Game simulator mode."}
          </>
        }
        footer={
          <>
            <Button variant="ghost" onClick={() => setConfirmRemoval(false)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              busy={disable.isPending}
              onClick={() => {
                setConfirmRemoval(false);
                disable.mutate();
              }}
            >
              Remove patch
            </Button>
          </>
        }
      />
    </section>
  );
}
