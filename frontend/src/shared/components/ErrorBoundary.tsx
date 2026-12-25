import { Component, type ErrorInfo, type ReactNode } from "react";
import { AlertIcon, RefreshIcon } from "./icons";
import { Button } from "./primitives";

interface Props {
  children: ReactNode;
}

interface State {
  error: Error | null;
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("[dcgl] Render error", error, info.componentStack);
  }

  render(): ReactNode {
    if (!this.state.error) return this.props.children;
    return (
      <div className="flex flex-1 flex-col items-center justify-center gap-3 px-6 py-16 text-center">
        <div className="text-warning">
          <AlertIcon size={26} />
        </div>
        <div className="space-y-1">
          <p className="text-[15px] font-semibold text-ink">
            Something went wrong on this page
          </p>
          <p className="mx-auto max-w-md text-[13px] leading-5 text-subtle">
            You can reload this view or switch to another tab on the left. Your
            library and settings are safe.
          </p>
        </div>
        <Button
          variant="primary"
          size="sm"
          icon={<RefreshIcon size={13} />}
          onClick={() => this.setState({ error: null })}
        >
          Reload view
        </Button>
        <details className="mt-2 max-w-lg text-left text-[11px] text-subtle">
          <summary className="cursor-pointer select-none hover:text-muted">
            Technical details
          </summary>
          <pre className="mt-1.5 overflow-x-auto rounded-[6px] border border-line bg-base/60 p-2.5 font-mono text-[11px] text-muted">
            {this.state.error.message}
          </pre>
        </details>
      </div>
    );
  }
}
