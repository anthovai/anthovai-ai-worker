import { useEffect, useMemo, useState } from "react";
import { getAutomations, getPersonas, type Automation, type Persona } from "../api";
import type { SessionInfo } from "../types";

// The home surface for a workforce product. Upstream's empty state asks "what should we
// produce?" and hands you a text box — the shape of a chat app, where the unit is the
// conversation. Here the unit is the worker: who you employ, what each one is doing right
// now, and what is waiting on you. A conversation is something that happens inside one of
// them, not the top level of the product.
//
// Every number on this screen comes from live state (sessions, their attention counts, the
// automation schedule). Nothing is illustrative — a workforce console that shows a number
// nobody can act on is worse than one that shows nothing.

type WorkerState = "waiting" | "working" | "scheduled" | "idle";

interface WorkerRow {
  id: string;
  name: string;
  tagline: string;
  sessions: SessionInfo[];
  awaiting: number;
  working: number;
  nextRun: number | null;
  lastActivity: number | null;
  state: WorkerState;
}

const STATE_LABEL: Record<WorkerState, string> = {
  waiting: "Waiting on you",
  working: "Working now",
  scheduled: "Scheduled",
  idle: "Idle",
};

function relative(ts: number | null): string {
  if (!ts) return "—";
  const secs = Math.round((ts - Date.now()) / 1000);
  const ahead = secs > 0;
  const n = Math.abs(secs);
  if (n < 45) return ahead ? "in a moment" : "just now";
  // Promote on the ROUNDED value, not the raw one: 3,599 seconds rounds to 60 minutes,
  // and "in 60m" is a stamp no clock would ever print.
  const mins = Math.round(n / 60);
  const hrs = Math.round(n / 3600);
  const stamp = mins < 60 ? `${mins}m` : hrs < 24 ? `${hrs}h` : `${Math.round(n / 86400)}d`;
  return ahead ? `in ${stamp}` : `${stamp} ago`;
}

export function WorkforceHome({
  sessions,
  onStart,
  onOpenSession,
  onOpenApprovals,
}: {
  sessions: SessionInfo[];
  onStart: (workerId: string) => void;
  onOpenSession: (s: SessionInfo) => void;
  onOpenApprovals: () => void;
}) {
  const [personas, setPersonas] = useState<Persona[]>([]);
  const [automations, setAutomations] = useState<Automation[]>([]);

  useEffect(() => {
    getPersonas().then(setPersonas).catch(() => {});
    getAutomations().then(setAutomations).catch(() => {});
  }, []);

  const workers = useMemo<WorkerRow[]>(() => {
    const live = sessions.filter((s) => !s.archived);
    return personas
      .filter((p) => p.surfaced && p.enabled)
      .map((p) => {
        const mine = live.filter((s) => s.agent === p.id);
        const awaiting = mine.reduce((n, s) => n + (s.attention || 0), 0);
        const working = mine.filter((s) => s.liveness === "working").length;
        const runs = automations.filter((a) => a.agent === p.id && a.enabled && a.next_run);
        const nextRun = runs.length ? Math.min(...runs.map((a) => (a.next_run as number) * 1000)) : null;
        const stamps = mine
          .map((s) => (s.updated_at ? Date.parse(s.updated_at) : NaN))
          .filter((n) => !Number.isNaN(n));
        const lastActivity = stamps.length ? Math.max(...stamps) : null;
        const state: WorkerState = awaiting
          ? "waiting"
          : working
            ? "working"
            : nextRun
              ? "scheduled"
              : "idle";
        return {
          id: p.id,
          name: p.name,
          tagline: p.tagline,
          sessions: mine,
          awaiting,
          working,
          nextRun,
          lastActivity,
          state,
        };
      })
      // What needs a person first, then what is running, then the rest.
      .sort((a, b) => b.awaiting - a.awaiting || b.working - a.working || a.name.localeCompare(b.name));
  }, [personas, sessions, automations]);

  const totalAwaiting = workers.reduce((n, w) => n + w.awaiting, 0);
  const totalWorking = workers.reduce((n, w) => n + w.working, 0);

  return (
    <div className="wf">
      <header className="wf-head">
        <h1 className="wf-title">Workforce</h1>
        <div className="brand-tagline">Intelligence engineered.</div>
      </header>

      <div className="wf-summary">
        <div className="wf-stat">
          <span className="wf-stat-n">{workers.length}</span>
          <span className="wf-stat-l">{workers.length === 1 ? "worker" : "workers"}</span>
        </div>
        <div className="wf-stat">
          <span className="wf-stat-n">{totalWorking}</span>
          <span className="wf-stat-l">working now</span>
        </div>
        <button
          className={"wf-stat wf-stat-act" + (totalAwaiting ? " on" : "")}
          onClick={onOpenApprovals}
          disabled={!totalAwaiting}
        >
          <span className="wf-stat-n">{totalAwaiting}</span>
          <span className="wf-stat-l">awaiting you</span>
        </button>
      </div>

      {workers.length === 0 ? (
        <p className="wf-empty">No workers are enabled yet. Add one from Manage → Coworkers.</p>
      ) : (
        <div className="wf-grid">
          {workers.map((w) => (
            <article key={w.id} className="wf-card" data-state={w.state}>
              <div className="wf-card-head">
                <h2 className="wf-card-name">{w.name}</h2>
                <span className={"wf-pill wf-pill-" + w.state}>{STATE_LABEL[w.state]}</span>
              </div>
              <p className="wf-card-tagline">{w.tagline}</p>

              <dl className="wf-facts">
                <div>
                  <dt>Awaiting you</dt>
                  <dd className={w.awaiting ? "on" : ""}>{w.awaiting || "—"}</dd>
                </div>
                <div>
                  <dt>Open work</dt>
                  <dd>{w.sessions.length || "—"}</dd>
                </div>
                <div>
                  <dt>Last active</dt>
                  <dd>{relative(w.lastActivity)}</dd>
                </div>
                <div>
                  <dt>Next run</dt>
                  <dd>{w.nextRun ? relative(w.nextRun) : "not scheduled"}</dd>
                </div>
              </dl>

              {w.sessions.length > 0 && (
                <ul className="wf-work">
                  {w.sessions.slice(0, 3).map((s) => (
                    <li key={s.session_id}>
                      <button onClick={() => onOpenSession(s)} title={s.title || s.session_id}>
                        <span className="wf-work-title">{s.title || "Untitled"}</span>
                        {!!s.attention && <span className="wf-work-attn">{s.attention}</span>}
                      </button>
                    </li>
                  ))}
                </ul>
              )}

              <button className="wf-assign" onClick={() => onStart(w.id)}>
                Assign work →
              </button>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
