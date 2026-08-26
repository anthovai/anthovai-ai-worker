import React from "react";

// Anthovai: the app-level error boundary. Without one, any uncaught render error
// unmounts the whole tree and the user gets a silent black screen — which is exactly
// what happened when a stale sidecar token made /v1/health answer without a model and
// a downstream `.includes` threw. A crash should read as a crash, with enough detail
// to report and a way back that doesn't require knowing what a dev console is.
interface State {
  error: Error | null;
}

export class ErrorBoundary extends React.Component<{ children: React.ReactNode }, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: React.ErrorInfo) {
    // The console still gets the full stack for a developer; the screen gets prose.
    console.error("App crashed:", error, info.componentStack);
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div
        role="alert"
        style={{
          minHeight: "100vh",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          gap: 12,
          padding: 24,
          background: "var(--paper)",
          color: "var(--ink)",
          fontFamily: "var(--sans)",
          textAlign: "center",
        }}
      >
        <div className="brand-wordmark" style={{ fontSize: 18 }}>
          Anthovai Workforce
        </div>
        <h1 style={{ fontSize: 20, fontWeight: 600, margin: 0 }}>Something broke.</h1>
        <p style={{ fontSize: 14, color: "var(--muted)", maxWidth: "48ch", margin: 0 }}>
          The app hit an error it couldn't recover from. Reloading usually clears it; if
          it keeps happening, the message below is what to report.
        </p>
        <code
          style={{
            fontFamily: "var(--mono)",
            fontSize: 12,
            color: "var(--danger)",
            background: "var(--panel)",
            border: "1px solid var(--line)",
            borderRadius: 8,
            padding: "8px 12px",
            maxWidth: "min(90vw, 640px)",
            maxHeight: "40vh",
            overflow: "auto",
            overflowWrap: "anywhere",
            textAlign: "left",
          }}
        >
          {String(this.state.error?.stack || this.state.error?.message || this.state.error)}
        </code>
        <button
          onClick={() => window.location.reload()}
          style={{
            marginTop: 8,
            padding: "8px 18px",
            borderRadius: 999,
            border: "1px solid var(--accent)",
            background: "var(--accent)",
            color: "var(--paper)",
            font: "inherit",
            fontSize: 13,
            fontWeight: 600,
            cursor: "pointer",
          }}
        >
          Reload
        </button>
      </div>
    );
  }
}
