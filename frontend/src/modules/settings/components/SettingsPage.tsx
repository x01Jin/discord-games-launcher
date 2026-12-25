import { useCallback, useState } from "react";
import { Dialog } from "../../../shared/components/Dialog";
import { PageHeader } from "../../../shared/components/PageHeader";
import { QuestRunPanel } from "./QuestRunPanel";
import { LauncherRow, Panel, Row } from "./SettingsPrimitives";
import { UpdatesPanel } from "./UpdatesPanel";
import { Button, StatusDot } from "../../../shared/components/primitives";
import {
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
        : "Checking…";

  const endpointLine = !status
    ? "Checking…"
    : status.connected
      ? `Port ${status.debug_port}`
      : status.running
        ? "Running without it (Dummy exe mode active)"
        : "Discord is closed";

  const stateTone = allPatched ? "success" : patched === 0 ? "neutral" : "warning";
  const stateLabel = allPatched
    ? `On for ${patched} of ${total} launch entries`
    : patched === 0
      ? "Off. Discord starts normally."
      : `On for ${patched} of ${total} launch entries`;

  return (
    <section aria-label="Settings" className="flex h-full min-h-0 flex-col">
      <PageHeader
        title="Settings"
        subtitle="Quest runner mode, app updates, and the Discord launch patch."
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
          <Panel
            title="Discord client"
            description="Patching opens a local loopback endpoint so quests can be read automatically. Without the patch, quests still run through Dummy exe mode."
          >
            <Row label="Client">{clientLine}</Row>
            <Row label="Endpoint">{endpointLine}</Row>
          </Panel>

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
            title="Launch patch"
            description={
              <>
                Adds{" "}
                <code className="font-mono text-[11px] text-muted">
                  --remote-debugging-port={state?.port ?? 9223}
                </code>{" "}
                to every entry Windows starts Discord from. The endpoint is
                loopback only and takes effect on the next start.
              </>
            }
            actions={
              <>
                {patched > 0 ? (
                  <Button
                    size="sm"
                    variant="secondary"
                    icon={<TrashIcon size={12} />}
                    onClick={() => setConfirmRemoval(true)}
                    title="Restore every Discord launch entry"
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
                    Turn on
                  </Button>
                ) : null}
              </>
            }
          >
            <div className="flex items-center gap-2 rounded-[6px] border border-line bg-base/40 px-3 py-2">
              <StatusDot tone={stateTone} />
              <span className="text-[12px] text-muted">{stateLabel}</span>
            </div>

            {state?.error ? (
              <p className="mt-2 text-[12px] leading-[18px] text-[#ff8f8f]">
                {state.error}
              </p>
            ) : null}

            {launchers.length > 0 ? (
              <ul className="mt-2 flex flex-col gap-1.5">
                {launchers.map((launcher) => (
                  <LauncherRow
                    key={launcher.kind + launcher.location}
                    launcher={launcher}
                  />
                ))}
              </ul>
            ) : (
              <p className="mt-2 text-[12px] leading-[18px] text-subtle">
                No Discord shortcut, startup entry or Run value was found.
              </p>
            )}

            <p className="mt-2.5 text-[12px] leading-[18px] text-subtle">
              Removing the patch restores the previous command lines.{" "}
              {status?.running
                ? "Discord restarts without the endpoint, so the removal takes effect right away."
                : "Discord starts normally on its next launch."}
            </p>
          </Panel>
        </div>
      </div>

      <Dialog
        open={confirmRemoval}
        title="Remove the launch patch?"
        danger
        onClose={() => setConfirmRemoval(false)}
        description={
          <>
            {patched === 1
              ? "One launch entry goes back"
              : `${patched} launch entries go back`}{" "}
            to the previous command line.
            <br />
            {status?.running
              ? "Discord restarts now without the endpoint. Quests fall back to Dummy exe mode until you turn the patch back on."
              : "Discord starts normally again. Quests fall back to Dummy exe mode until you turn the patch back on."}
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
