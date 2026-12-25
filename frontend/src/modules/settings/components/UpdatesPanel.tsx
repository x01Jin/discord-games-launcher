import { bridge } from "../../../shared/api-client";
import type {
  AppInfo,
  UpdateProgressState,
  UpdateStatus,
} from "../../../shared/api-client";
import { GithubIcon, RefreshIcon } from "../../../shared/components/icons";
import {
  Button,
  ProgressBar,
  StatusDot,
} from "../../../shared/components/primitives";
import { Panel, Row } from "./SettingsPrimitives";

function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 MB";
  return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}

export function UpdatesPanel({
  info,
  status,
  progress,
  checking,
  installing,
  onCheck,
  onInstall,
}: {
  info: AppInfo | undefined;
  status: UpdateStatus | undefined;
  progress: UpdateProgressState | undefined;
  checking: boolean;
  installing: boolean;
  onCheck: () => void;
  onInstall: () => void;
}) {
  const version = status?.version ?? info?.version ?? "-";
  const latest = status?.latest ?? null;
  const available = Boolean(status?.update_available);
  const canAuto = Boolean(status?.can_auto_update ?? info?.can_auto_update);
  const stage = progress?.stage ?? "idle";
  const activeStage =
    stage === "downloading" ||
    stage === "verifying" ||
    stage === "restarting";

  const tone = status?.error
    ? "warning"
    : available
      ? "warning"
      : latest
        ? "success"
        : "neutral";

  const summary = status?.error
    ? "Could not check GitHub: " + status.error
    : stage === "downloading"
      ? `Downloading v${progress?.version ?? latest ?? ""} (${progress?.percent ?? 0}%)`
      : stage === "verifying"
        ? "Verifying SHA-256 checksum..."
        : stage === "restarting"
          ? "Swapping binary and restarting..."
          : available && latest
            ? `Version v${latest} is ready to install.`
            : latest
              ? `Up to date (v${version}).`
              : "Check GitHub Releases for a newer build.";

  return (
    <Panel
      title="Updates"
      description="Downloads new releases directly from GitHub, checks their SHA-256 hash, and restarts the app."
      actions={
        <>
          <Button
            size="sm"
            variant="ghost"
            busy={checking}
            disabled={activeStage || installing}
            icon={<RefreshIcon size={12} />}
            onClick={onCheck}
          >
            Check now
          </Button>
          {available && canAuto ? (
            <Button
              size="sm"
              variant="primary"
              busy={installing || activeStage}
              onClick={onInstall}
            >
              Download &amp; install
            </Button>
          ) : (
            <Button
              size="sm"
              variant="secondary"
              icon={<GithubIcon size={12} />}
              onClick={() =>
                void bridge.open_project_page(available ? "latest" : "repo")
              }
            >
              {available ? "Open release" : "GitHub"}
            </Button>
          )}
        </>
      }
    >
      <div className="flex items-center gap-2 rounded-[6px] border border-line bg-base/40 px-3 py-2">
        <StatusDot tone={tone} pulse={activeStage} />
        <span className="text-[12px] text-muted">{summary}</span>
      </div>

      {activeStage && progress ? (
        <div className="mt-2.5 space-y-1.5">
          <ProgressBar
            value={Math.max(0, Math.min(1, (progress.percent || 0) / 100))}
            tone={stage === "restarting" ? "success" : "accent"}
            label="Update progress"
          />
          <div className="flex justify-between text-[11px] tabular-nums text-subtle">
            <span>
              {stage === "downloading" && progress.total > 0
                ? `${formatBytes(progress.downloaded)} / ${formatBytes(progress.total)}`
                : stage === "verifying"
                  ? "Checking file integrity"
                  : "Restarting"}
            </span>
            <span>{progress.percent}%</span>
          </div>
        </div>
      ) : null}

      {progress?.stage === "error" && progress.error ? (
        <p className="mt-2 text-[12px] leading-[18px] text-[#ff8f8f]">
          {progress.error}
        </p>
      ) : null}

      <div className="mt-2">
        <Row label="Current version">v{version}</Row>
        <Row label="Latest release">{latest ? `v${latest}` : "Not checked"}</Row>
        {available && !canAuto ? (
          <Row label="Self-update">
            Packaged Windows exe only (running from source)
          </Row>
        ) : null}
      </div>

      {available && status?.notes ? (
        <pre className="mt-2 max-h-36 overflow-y-auto whitespace-pre-wrap rounded-[6px] border border-line bg-base/40 px-3 py-2 font-sans text-[12px] leading-[18px] text-subtle">
          {status.notes}
        </pre>
      ) : null}
    </Panel>
  );
}
