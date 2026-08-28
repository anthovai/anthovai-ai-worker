import { useEffect, useState } from "react";
import {
  createAutomation,
  deleteAutomation,
  getAutomation,
  getAutomations,
  getConnectors,
  getPersonas,
  markAutomationSeen,
  announceAutomationsChanged,
  updateAutomation,
  type Automation,
  type AutomationRun,
  type Persona,
} from "../api";
import { Icon } from "./Icon";
import { PanelHead } from "./IntegrationsView";
// Anthovai: ONE template system — the original quickstart, with our department
// templates added to its list (owner ask 2026-08-26: "theirs, plus ours").
import { AutomationQuickstart, TEMPLATE_BY_TITLE } from "./AutomationQuickstart";
import { ConnectorBadge } from "../connectors/ConnectorIcon";

// Shared utility strings (the §28 page shell — mirrors IntegrationsView's constants).
const CARD = "rounded-xl2 border border-line bg-panel";

// Parse a simple "min hour * * dow" cron back into the time + frequency the editor uses.
// Falls back to 09:00 / daily for anything it doesn't recognize (e.g. agent-written crons).
function fromCron(cron?: string | null): { time: string; freq: string } {
  const parts = (cron || "").trim().split(/\s+/);
  if (parts.length !== 5) return { time: "09:00", freq: "daily" };
  const [m, h, , , dow] = parts;
  const hh = String(Math.min(23, Math.max(0, parseInt(h, 10) || 9))).padStart(2, "0");
  const mm = String(Math.min(59, Math.max(0, parseInt(m, 10) || 0))).padStart(2, "0");
  const freq = dow === "1-5" ? "weekdays" : dow === "0,6" || dow === "6,0" ? "weekends" : "daily";
  return { time: `${hh}:${mm}`, freq };
}

const fmt = (t: number | null) =>
  t ? new Date(t * 1000).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "—";

// Map a simple time-of-day + frequency selection to a 5-field cron string.
function toCron(time: string, freq: string): string {
  const [h, m] = (time || "09:00").split(":").map((x) => parseInt(x, 10) || 0);
  const dow = freq === "weekdays" ? "1-5" : freq === "weekends" ? "0,6" : "*";
  return `${m} ${h} * * ${dow}`;
}

// The §28 page shell: full-bleed main, centered ≤4xl column — same as Connectors/Activity/Inbox.
function Shell({ children }: { children: React.ReactNode }) {
  return (
    <main className="flex-1 min-w-0 flex bg-paper">
      <div className="flex-1 min-w-0 overflow-y-auto hairline-scroll">
        <div className="max-w-4xl mx-auto px-7 py-6">{children}</div>
      </div>
    </main>
  );
}

interface Props {
  // `task` gives the opened run session its context (banner + "Back to runs"; owner ask 2026-07-04).
  onOpenRun: (
    sessionId: string,
    workspace: string,
    agent: string,
    task?: { id: string; title: string },
  ) => void;
  onRunNow: (taskId: string, title?: string) => void;
  // Open directly on a task's detail (set by the run banner's "Back to runs").
  initialOpenId?: string | null;
  // Anthovai: the department cards' "Set up ›" rows jump to the Connectors surface.
  onOpenIntegrations?: () => void;
}

export function ScheduledView({ onOpenRun, onRunNow, initialOpenId, onOpenIntegrations }: Props) {
  const [tasks, setTasks] = useState<Automation[]>([]);
  const [openId, setOpenId] = useState<string | null>(initialOpenId ?? null);
  const [showForm, setShowForm] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);

  // The sidebar's Scheduled band can retarget an ALREADY-open Automations surface —
  // initial state alone would ignore the change (UX-023).
  useEffect(() => {
    if (initialOpenId) setOpenId(initialOpenId);
  }, [initialOpenId]);

  const refresh = () => getAutomations().then(setTasks).catch(() => setTasks([]));
  useEffect(() => {
    refresh();
    const h = setInterval(refresh, 5000);
    return () => clearInterval(h);
  }, []);

  // Worker display names for the job cards ("Anthovai HR Worker" -> "Anthovai HR").
  const [personaNames, setPersonaNames] = useState<Record<string, string>>({});
  useEffect(() => {
    getPersonas()
      .then((all) => {
        const map: Record<string, string> = {};
        // \s+ not \s*: 'Anthovai HR Worker' -> 'Anthovai HR', but 'Coworker' must
        // stay whole — the lazier regex chopped it to 'Co'.
        for (const p of all) map[p.id] = p.name.replace(/\s+worker$/i, "").trim() || p.name;
        setPersonaNames(map);
      })
      .catch(() => {});
  }, []);
  const workerName = (agent?: string) =>
    (agent && personaNames[agent]) || (agent === "cowork" || !agent ? "Coworker" : agent);
  // The chip drops the brand prefix — the card is inside our app, "HR" says it all.
  const workerChip = (agent?: string) => workerName(agent).replace(/^Anthovai\s+/i, "");

  // Connector state drives the job cards' dots (brand = connected, gray = not).
  const [connectors, setConnectors] = useState<{ name: string; title: string; connected: boolean }[]>([]);
  useEffect(() => {
    getConnectors().then((c) => setConnectors(c as any)).catch(() => {});
  }, []);
  const connState = (name: string) => connectors.find((c) => c.name === name);

  // Arm/pause straight from the card — seven freshly installed paused jobs should not
  // need seven trips into the detail page to switch on.
  const toggle = async (t: Automation) => {
    await updateAutomation(t.id, { enabled: !t.enabled });
    announceAutomationsChanged();
    refresh();
  };

  // Create from a payload, refresh the list, and open the new task's detail. `permissions`
  // rides through for quickstart recipes (§25 write grants).
  const create = async (payload: {
    title: string;
    instructions: string;
    agent?: string;
    cron?: string;
    permissions?: { tool: string; target: string; access: "read" | "write" }[];
    workspace?: string;
  }) => {
    setBusy(payload.title);
    try {
      const res = await createAutomation(payload);
      announceAutomationsChanged(); // new entry shows in the sidebar band right away
      await refresh();
      if (res.ok && res.task) {
        setShowForm(false);
        setOpenId(res.task.id);
      } else if (res.error) {
        alert(res.error);
      }
    } finally {
      setBusy(null);
    }
  };

  if (openId) {
    return (
      <TaskDetail
        id={openId}
        onBack={() => { setOpenId(null); refresh(); }}
        onOpenRun={onOpenRun}
        onRunNow={onRunNow}
      />
    );
  }

  const empty = tasks.length === 0;

  return (
    <Shell>
      <div className="flex items-start gap-3">
        <div className="flex-1 min-w-0">
          <PanelHead title="Automations" sub="Recurring jobs your workers run on a schedule." />
        </div>
        <button
          className="text-[13px] px-3 py-1.5 rounded-lg border border-lineStrong bg-panel hover:border-accent hover:text-accent shrink-0"
          onClick={() => setShowForm((v) => !v)}
        >
          + New automation
        </button>
      </div>

      <div className="text-[12px] text-faint flex gap-1.5 mb-4">
        <span aria-hidden>ⓘ</span>
        <span>
          Runs only while openworker-server is up — a missed schedule catches up once when it next
          starts.
        </span>
      </div>

      {showForm && (
        <NewAutomationForm
          busy={busy !== null}
          onCancel={() => setShowForm(false)}
          onCreate={create}
        />
      )}

      {empty ? (
        !showForm && (
          <div className={CARD + " p-4 text-[13px] text-muted mb-4"}>
            No scheduled tasks yet — pick a template below, click <strong>+ New automation</strong>,
            or just ask a worker in a session.
          </div>
        )
      ) : (
        /* Anthovai: installed jobs wear the same card vocabulary as the template grid —
           title, a line of what it does, and a footer of who runs it + when — instead of
           the flat "Paused · next — · 0 runs" rows. Arm/pause lives on the card. */
        <div className="grid grid-cols-3 auto-rows-fr gap-3 max-md:grid-cols-2">
          {tasks.map((t) => (
            <div
              className={
                "h-full rounded-xl2 border bg-panel p-4 flex flex-col gap-1.5 cursor-pointer transition-colors " +
                (t.enabled ? "border-line hover:border-lineStrong" : "border-line opacity-70 hover:opacity-100 hover:border-lineStrong")
              }
              key={t.id}
              data-testid={`sched-card-${t.id}`}
              onClick={() => setOpenId(t.id)}
            >
              {/* Template-matched jobs (by title, the setup_automations.py key) dress in
                  the template's short name, human blurb, cadence, and connector dots —
                  never raw instruction text cut mid-sentence. Custom jobs fall back to
                  their own title/instructions/schedule. */}
              {(() => {
                const tpl = TEMPLATE_BY_TITLE[t.title];
                // Template-matched: drop the "Dept:" prefix from the card heading —
                // the worker chip in the footer already names the department.
                const short = tpl ? t.title.replace(/^[^:]+:\s*/, "") : t.title;
                const heading = short.charAt(0).toUpperCase() + short.slice(1);
                const blurb = tpl?.blurb || t.instructions;
                const cadence = tpl ? (tpl.time ? tpl.cadence + " " + tpl.time : tpl.cadence) : t.schedule;
                const conns = tpl?.conns || [];
                return (
                  <>
                    <div className="flex items-start justify-between gap-2">
                      <span className="text-[13px] font-semibold">{heading}</span>
                      <button
                        className="sched-card-del shrink-0"
                        title="Delete automation"
                        aria-label={`Delete ${t.title}`}
                        onClick={async (e) => {
                          e.stopPropagation();
                          await deleteAutomation(t.id);
                          refresh();
                        }}
                      >
                        <Icon name="trash" size={14} />
                      </button>
                    </div>
                    <span className="text-[12px] text-muted leading-relaxed flex-1 line-clamp-2">
                      {blurb}
                    </span>
                    <div className="flex items-center gap-1.5 mt-1 min-w-0">
                      {conns.map(({ name }) => {
                        const cs = connState(name);
                        const on = !!cs?.connected;
                        return (
                          <span
                            key={name}
                            title={`${cs?.title || name} — ${on ? "connected" : "not connected yet"}`}
                            style={on ? undefined : { filter: "grayscale(1)", opacity: 0.55 }}
                          >
                            {cs ? (
                              <ConnectorBadge connector={cs as any} size={16} title={cs.title} />
                            ) : (
                              <span className="inline-block w-4 h-4 rounded-full border border-line2" />
                            )}
                          </span>
                        );
                      })}
                      <span className="text-[11px] text-faint truncate">
                        {workerChip(t.agent)} · {cadence}
                        {t.run_count > 0 ? ` · ${t.run_count} run${t.run_count === 1 ? "" : "s"}` : ""}
                      </span>
                      <button
                        className={
                          "ml-auto shrink-0 text-[11px] px-2 py-0.5 rounded-full border " +
                          (t.enabled
                            ? "border-line text-muted hover:text-ink hover:border-lineStrong"
                            : "border-accent text-accent hover:bg-accentSoft")
                        }
                        data-testid={`sched-toggle-${t.id}`}
                        onClick={(e) => {
                          e.stopPropagation();
                          void toggle(t);
                        }}
                      >
                        {t.enabled ? "Pause" : "Enable"}
                      </button>
                    </div>
                  </>
                );
              })()}
            </div>
          ))}
        </div>
      )}

      {/* The template sections are ALWAYS visible below the jobs (owner ask 2026-08-26:
          they were gated behind "+ New automation" and effectively invisible). Installed
          department cards render as "Installed"; upstream's generic templates keep their
          full configure/connect flows. */}
      <div className="mt-6">
        <AutomationQuickstart
          busy={busy !== null}
          onCreate={create}
          existingTitles={new Set(tasks.map((t) => t.title))}
          onOpenIntegrations={onOpenIntegrations}
        />
      </div>
    </Shell>
  );
}

function NewAutomationForm({
  busy,
  onCancel,
  onCreate,
}: {
  busy: boolean;
  onCancel: () => void;
  onCreate: (p: { title: string; instructions: string; agent?: string; cron?: string }) => void;
}) {
  const [title, setTitle] = useState("");
  const [instructions, setInstructions] = useState("");
  const [time, setTime] = useState("09:00");
  const [freq, setFreq] = useState("daily");
  // Anthovai: a standing job belongs to a worker. Only workers that can carry a
  // schedule are offered — the server refuses scheduling:false personas (Red Team),
  // and a picker that offers what the submit will reject is a trap.
  const [agent, setAgent] = useState("cowork");
  const [workers, setWorkers] = useState<Persona[]>([]);
  useEffect(() => {
    getPersonas()
      .then((all) => setWorkers(all.filter((p) => p.enabled && p.surfaced && p.scheduling !== false)))
      .catch(() => {});
  }, []);

  const valid = title.trim() && instructions.trim();

  return (
    <div className={CARD + " tmpl-form p-4 mb-4"}>
      <div className="text-[11px] uppercase tracking-[0.05em] text-faint mb-2.5">
        New automation
      </div>
      <input
        className="tmpl-input"
        placeholder="Title (e.g. Daily standup notes)"
        value={title}
        onChange={(e) => setTitle(e.target.value)}
      />
      <textarea
        className="tmpl-input tmpl-textarea"
        placeholder="What should it do each run? (e.g. Summarize today's calendar and open tasks.)"
        value={instructions}
        onChange={(e) => setInstructions(e.target.value)}
      />
      <div className="tmpl-sched">
        <label className="tmpl-field">
          <span>Run as</span>
          <select
            className="tmpl-input tmpl-select"
            data-testid="automation-agent"
            value={agent}
            onChange={(e) => setAgent(e.target.value)}
          >
            {workers.map((w) => (
              <option key={w.id} value={w.id}>
                {w.name}
              </option>
            ))}
            {workers.length === 0 && <option value="cowork">Coworker</option>}
          </select>
        </label>
        <label className="tmpl-field">
          <span>At</span>
          <input
            type="time"
            className="tmpl-input tmpl-time"
            value={time}
            onChange={(e) => setTime(e.target.value)}
          />
        </label>
        <label className="tmpl-field">
          <span>Repeat</span>
          <select
            className="tmpl-input tmpl-select"
            value={freq}
            onChange={(e) => setFreq(e.target.value)}
          >
            <option value="daily">Every day</option>
            <option value="weekdays">Weekdays</option>
            <option value="weekends">Weekends</option>
          </select>
        </label>
      </div>
      <div className="tmpl-form-actions">
        <button
          className="btn-primary sm"
          disabled={!valid || busy}
          onClick={() =>
            onCreate({
              title: title.trim(),
              instructions: instructions.trim(),
              agent,
              cron: toCron(time, freq),
            })
          }
        >
          {busy ? "Creating…" : "Create automation"}
        </button>
        <button className="link" onClick={onCancel}>cancel</button>
      </div>
    </div>
  );
}

function TaskDetail({
  id,
  onBack,
  onOpenRun,
  onRunNow,
}: {
  id: string;
  onBack: () => void;
  onOpenRun: (
    sessionId: string,
    workspace: string,
    agent: string,
    task?: { id: string; title: string },
  ) => void;
  onRunNow: (taskId: string, title?: string) => void;
}) {
  const [task, setTask] = useState<Automation | null>(null);
  const [runs, setRuns] = useState<AutomationRun[]>([]);
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState("");
  const [instructions, setInstructions] = useState("");
  const [time, setTime] = useState("09:00");
  const [freq, setFreq] = useState("daily");
  const [saving, setSaving] = useState(false);

  // The seen mark AS OF opening — the "new" pills compare against this frozen value
  // while mark-seen advances the stored one (badge clears; highlights survive).
  const [seenMark, setSeenMark] = useState<number | null>(null);

  const refresh = () =>
    getAutomation(id)
      .then((d) => {
        if (!d.task) {
          // Deleted (or a stale reopen target): "Loading…" forever is a trap —
          // fall back to the overview (owner-hit 2026-07-20).
          onBack();
          return;
        }
        setTask(d.task);
        setRuns(d.runs || []);
        setSeenMark((cur) => (cur === null ? d.task?.seen_runs_at ?? 0 : cur));
      })
      .catch(() => {});
  useEffect(() => {
    setSeenMark(null);
    refresh();
    // Opening the detail IS reading it: advance the seen mark and nudge the
    // sidebar so the badge clears immediately (UX-023).
    markAutomationSeen(id)
      .then(() => announceAutomationsChanged())
      .catch(() => {});
  }, [id]);

  if (!task)
    return (
      <Shell>
        <div className="text-[13px] text-muted">Loading…</div>
      </Shell>
    );

  const startEdit = () => {
    setTitle(task.title);
    setInstructions(task.instructions);
    const { time: t, freq: f } = fromCron(task.schedule_raw?.cron);
    setTime(t);
    setFreq(f);
    setEditing(true);
  };
  const saveEdit = async () => {
    setSaving(true);
    try {
      await updateAutomation(id, {
        title: title.trim(),
        instructions: instructions.trim(),
        cron: toCron(time, freq),
      });
      await refresh();
      setEditing(false);
    } finally {
      setSaving(false);
    }
  };
  const toggle = async () => {
    await updateAutomation(id, { enabled: !task.enabled });
    refresh();
  };
  const remove = async () => {
    await deleteAutomation(id);
    announceAutomationsChanged(); // the sidebar band must not wait out its poll
    onBack();
  };

  return (
    <Shell>
      <button className="text-[13px] text-muted hover:text-ink mb-3" onClick={onBack}>
        ← Automations
      </button>
      <div className="sched-detail">
        <div className="sched-detail-head">
          {editing ? (
            <input
              className="tmpl-input sched-edit-title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Title"
            />
          ) : (
            <h2 className="text-[20px] font-semibold tracking-tight">{task.title}</h2>
          )}
          <div className="sched-actions">
            {editing ? (
              <>
                <button className="btn-primary sm" disabled={saving || !title.trim() || !instructions.trim()} onClick={saveEdit}>
                  {saving ? "Saving…" : "Save"}
                </button>
                <button className="link" onClick={() => setEditing(false)}>cancel</button>
              </>
            ) : (
              <>
                <button className="btn-primary sm" onClick={() => onRunNow(id, task.title)}>
                  ▶ Run now
                </button>
                <button className="btn sm" onClick={startEdit}>Edit</button>
                <button className="btn sm danger-btn" onClick={remove}>
                  <Icon name="trash" size={14} /> Delete
                </button>
              </>
            )}
          </div>
        </div>

        {editing ? (
          <div className="tmpl-sched sched-edit-sched">
            <label className="tmpl-field">
              <span>At</span>
              <input type="time" className="tmpl-input tmpl-time" value={time} onChange={(e) => setTime(e.target.value)} />
            </label>
            <label className="tmpl-field">
              <span>Repeat</span>
              <select className="tmpl-input tmpl-select" value={freq} onChange={(e) => setFreq(e.target.value)}>
                <option value="daily">Every day</option>
                <option value="weekdays">Weekdays</option>
                <option value="weekends">Weekends</option>
              </select>
            </label>
          </div>
        ) : (
          <div className="conn-meta">
            <label className="switch">
              <input type="checkbox" checked={task.enabled} onChange={toggle} />
              <span className="slider" />
            </label>{" "}
            {task.enabled ? `Active · next ${fmt(task.next_run)}` : "Paused"} · {task.schedule}
          </div>
        )}

        <div className="sa-sub">Instructions</div>
        {editing ? (
          <textarea
            className="tmpl-input tmpl-textarea sched-edit-instr"
            value={instructions}
            onChange={(e) => setInstructions(e.target.value)}
          />
        ) : (
          <div className="sched-instructions">{task.instructions}</div>
        )}

        {(task.always_allowed || []).length > 0 && (
          <>
            <div className="sa-sub">Allowed without asking</div>
            <div className="dim" style={{ marginBottom: 8, fontSize: 12.5 }}>
              Standing approvals this automation may use — everything else still asks first.
            </div>
            <div className="sched-grants" data-testid="task-grants">
              {(task.always_allowed || []).map((rule) => (
                <div className="sched-grant" key={rule.entry}>
                  <span className="sched-grant-rule">
                    <code>{rule.tool}</code>
                    {rule.target && <span className="sched-grant-target"> → {rule.target}</span>}
                  </span>
                  <button
                    className="link"
                    title="This automation will ask for approval again"
                    onClick={async () => {
                      await updateAutomation(id, { revoke: rule.entry });
                      refresh();
                    }}
                  >
                    Revoke
                  </button>
                </div>
              ))}
            </div>
          </>
        )}

        <div className="sa-sub">Runs</div>
        <div className="dim" style={{ marginBottom: 8, fontSize: 12.5 }}>
          Each run is a live conversation — open one to see what the agent did and ask a follow-up.
        </div>
        {runs.length === 0 && <div className="dim">No runs yet.</div>}
        {runs.map((r) => (
          <div
            className="sched-run open"
            key={r.run_id}
            onClick={() =>
              r.session_id &&
              onOpenRun(r.session_id, task.workspace, task.agent, {
                id: task.id,
                title: task.title,
              })
            }
            title="Open this run's conversation"
          >
            <div className="sched-run-row">
              <span>
                {seenMark !== null && r.started_at > seenMark && (
                  <span className="run-new-pill" data-testid="run-new">new</span>
                )}
                {fmt(r.started_at)} · <span className={"run-" + r.status}>{r.status}</span> · {r.trigger}
                {r.artifacts.length > 0 && <span className="dim"> · {r.artifacts.length} file(s)</span>}
              </span>
              <span className="sched-run-go" aria-hidden>
                Open ›
              </span>
            </div>
            {r.result_text && <div className="sched-run-peek">{r.result_text}</div>}
            {r.error && <div className="mcp-error">{r.error}</div>}
          </div>
        ))}
      </div>
    </Shell>
  );
}
