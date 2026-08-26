import { useEffect, useState } from "react";
import { getConnectors, type Connector } from "../api";
import { ConnectorBadge } from "../connectors/ConnectorIcon";

// Anthovai's "Start from a template" grid — same card vocabulary as upstream's
// quickstart (title, blurb, connector dots with brand=connected/grayscale=not,
// cadence in the footer), but the templates are this company's departments, and
// every card carries the worker that runs it. Upstream's templates (GitHub digest,
// Pipeline digest…) describe a US dev team's week; these describe ours.
//
// Titles are IDENTICAL to anthovai/setup_automations.py's DEFAULT_JOBS on purpose:
// both systems match jobs by title, so creating from a card and later running the
// roster script never produces duplicates — the script skips what already exists.
//
// Kept as our own file so upstream churn in AutomationQuickstart.tsx never merges
// against this; ScheduledView swaps one component for the other.

interface DeptTemplate {
  key: string;
  agent: string;
  worker: string; // display name on the card — who runs this
  title: string; // the job-matching key (identical to setup_automations.py)
  display: string; // short card title, reference-style ("Lead & follow-up sweep")
  blurb: string;
  cadence: string;
  cron: string;
  conns: { name: string; why: string }[]; // dots + the configure card's recommend rows
  instructions: string;
}

const TEMPLATES: DeptTemplate[] = [
  {
    key: "sales",
    agent: "anthovai-client",
    worker: "Client Worker",
    title: "Sales: morning lead & follow-up sweep",
    display: "Lead & follow-up sweep",
    blurb: "New inquiries answered per your FAQ rules, stalled leads flagged with a follow-up.",
    cadence: "Weekdays 09:00",
    cron: "0 9 * * 1-5",
    conns: [
      { name: "gmail", why: "read inbound leads and existing-client threads" },
      { name: "hubspot", why: "track every lead's stage in the pipeline" },
      { name: "line", why: "the channel Thai clients actually message on" },
    ],
    instructions:
      "Review the lead pipeline and inbound inquiries. Flag every lead with no "
      + "activity for 3+ days with a suggested follow-up, draft replies for new "
      + "inquiries per your FAQ rules, and end with a one-screen summary: new "
      + "leads, stalled leads, drafts awaiting approval.",
  },
  {
    key: "admin",
    agent: "anthovai-operations",
    worker: "Operations Worker",
    title: "Admin: daily operations brief",
    display: "Daily operations brief",
    blurb: "What arrived, what's overdue, what needs a decision — before the day starts.",
    cadence: "Weekdays 08:00",
    cron: "0 8 * * 1-5",
    conns: [
      { name: "gmail", why: "read what arrived overnight" },
      { name: "google_drive", why: "read the task lists and project notes" },
      { name: "slack", why: "post the brief where you'll see it" },
    ],
    instructions:
      "Read the workspace's operational files (inbox log, task lists, project "
      + "notes). Produce today's brief: what arrived, what is overdue, what "
      + "needs a decision. Exceptions first, one line each; end with the single "
      + "most urgent item.",
  },
  {
    key: "marketing",
    agent: "anthovai-marketing",
    worker: "Marketing Worker",
    title: "Marketing: weekly content plan",
    display: "Weekly content plan",
    blurb: "Next week's posts drafted per channel; empty calendar slots flagged.",
    cadence: "Mondays 10:00",
    cron: "0 10 * * 1",
    conns: [
      { name: "facebook", why: "draft page posts and read what performed" },
      { name: "instagram", why: "draft captions and read reach" },
      { name: "line", why: "draft OA broadcasts" },
    ],
    instructions:
      "Review the content calendar and last week's performance data in the "
      + "workspace. Draft next week's posts for each active channel (Facebook, "
      + "Instagram, LINE, TikTok as applicable), flag calendar slots with no "
      + "draft, and end with the list of drafts awaiting approval.",
  },
  {
    key: "hr",
    agent: "anthovai-hr",
    worker: "HR Worker",
    title: "HR: applicant screening sweep",
    display: "Applicant screening",
    blurb: "New applications screened against the role's real requirements, with evidence.",
    cadence: "Weekdays 09:00",
    cron: "0 9 * * 1-5",
    conns: [
      { name: "gmail", why: "read applications as they arrive" },
      { name: "google_calendar", why: "find interview slots that fit your week" },
    ],
    instructions:
      "Screen any new applications in the workspace against the open role's "
      + "written requirements. For each: verdict (match / partial / no-match / "
      + "unclear) with evidence, suggested interview questions for what the CV "
      + "left unproven. Keep candidate personal data out of the summary. End "
      + "with the shortlist and what awaits the founder's decision.",
  },
  {
    key: "support",
    agent: "anthovai-support",
    worker: "Support Worker",
    title: "Support: bug report triage",
    display: "Bug report triage",
    blurb: "Every report taken to severity, diagnosis, and a proposed fix — twice a day.",
    cadence: "Weekdays 08:00 & 13:00",
    cron: "0 8,13 * * 1-5",
    conns: [
      { name: "gmail", why: "read bug reports the moment clients send them" },
      { name: "linear", why: "track every report as a ticket" },
    ],
    instructions:
      "Sweep for new bug reports on delivered projects. For each: reproduce on "
      + "paper, rate severity with one line of why, diagnose as far as the "
      + "materials allow, and propose the concrete fix for the founder to apply. "
      + "Draft (do not send) client acknowledgments. Critical reports go first "
      + "and loud. End with the triage table: report, severity, status.",
  },
  {
    key: "finance",
    agent: "anthovai-finance",
    worker: "Finance Worker",
    title: "Finance: receivables & deadline check",
    display: "Receivables & deadlines",
    blurb: "Overdue invoices flagged with drafted reminders; Thai filing deadlines surfaced.",
    cadence: "Mondays 09:00",
    cron: "0 9 * * 1",
    conns: [
      { name: "gmail", why: "read incoming invoices and receipts" },
      { name: "google_drive", why: "read the invoice and receivable sheets" },
    ],
    instructions:
      "Review invoices and receivables in the workspace. Flag anything newly "
      + "overdue with a drafted (unsent) reminder, reconcile any disagreement "
      + "between sources as a finding, and list upcoming Thai filing deadlines "
      + "(ภ.พ.30, ภ.ง.ด.3/53) with what each needs prepared. End with the "
      + "five-line money picture.",
  },
  {
    key: "strategy",
    agent: "anthovai-strategy",
    worker: "Strategy Worker",
    title: "Strategy: Friday pipeline & capacity report",
    display: "Friday strategy report",
    blurb: "The week's numbers, the one decision to make next week, and its risk.",
    cadence: "Fridays 17:00",
    cron: "0 17 * * 5",
    conns: [],
    instructions:
      "Read the week's pipeline, delivery, and finance data in the workspace. "
      + "Report: pipeline value with source, capacity used vs ceiling, the one "
      + "decision the founder should make next week, and the risk if it's wrong. "
      + "Cite every number's file; if data is missing, name it instead of estimating. "
      + "End with the decision line and its risk.",
  },
];

// Installed jobs (ScheduledView) dress themselves from this: matched by title —
// the same key setup_automations.py uses — a job gets its template's short name,
// human blurb, cadence, and connector dots instead of raw instruction text.
export const TEMPLATE_BY_TITLE: Record<string, DeptTemplate> = Object.fromEntries(
  TEMPLATES.map((t) => [t.title, t]),
);

export function AnthovaiQuickstart({
  busy,
  onCreate,
  existingTitles,
  onOpenIntegrations,
}: {
  busy: boolean;
  onCreate: (p: { title: string; instructions: string; agent?: string; cron?: string }) => void;
  // Cards for jobs that already exist render as "installed" instead of creating twins.
  existingTitles: Set<string>;
  // "Set up ›" on a not-yet-connected recommend row jumps to the Connectors surface.
  onOpenIntegrations?: () => void;
}) {
  const [pickedKey, setPickedKey] = useState<string | null>(null);
  const picked = TEMPLATES.find((t) => t.key === pickedKey) || null;
  const [connectors, setConnectors] = useState<Connector[]>([]);
  useEffect(() => {
    getConnectors().then(setConnectors).catch(() => {});
  }, []);
  const connState = (name: string) => connectors.find((c) => c.name === name);

  return (
    <div className="mb-4">
      <div className="text-[11px] uppercase tracking-[0.05em] text-faint mb-2.5">
        Your departments
      </div>
      <div className="grid grid-cols-3 auto-rows-fr gap-3 max-md:grid-cols-2">
        {TEMPLATES.map((t) => {
          const installed = existingTitles.has(t.title);
          return (
            <button
              key={t.key}
              data-testid={`anv-template-${t.key}`}
              disabled={installed}
              className={
                "h-full text-left rounded-xl2 border bg-panel p-4 flex flex-col gap-1.5 " +
                (installed
                  ? "border-line opacity-55 cursor-default"
                  : pickedKey === t.key
                    ? "border-accent ring-2 ring-accentSoft"
                    : "border-line hover:border-lineStrong")
              }
              onClick={() => !installed && setPickedKey(t.key === pickedKey ? null : t.key)}
            >
              <span className="text-[13px] font-semibold">{t.display}</span>
              <span className="text-[12px] text-muted leading-relaxed flex-1">{t.blurb}</span>
              <span className="flex items-center gap-1.5 mt-1">
                {t.conns.map(({ name }) => {
                  const cs = connState(name);
                  const on = !!cs?.connected;
                  return (
                    <span
                      key={name}
                      title={`${cs?.title || name} — ${on ? "connected" : "not connected yet"}`}
                      style={on ? undefined : { filter: "grayscale(1)", opacity: 0.55 }}
                    >
                      {cs ? (
                        <ConnectorBadge connector={cs} size={16} title={cs.title} />
                      ) : (
                        <span className="inline-block w-4 h-4 rounded-full border border-line2" />
                      )}
                    </span>
                  );
                })}
                <span className="text-[11px] text-faint ml-0.5">
                  {installed
                    ? "Installed"
                    : t.conns.length === 0
                      ? `No connections needed · ${t.cadence}`
                      : t.cadence}
                </span>
              </span>
            </button>
          );
        })}
      </div>

      {picked && (
        <div className="mt-3 rounded-xl2 border border-line bg-panel p-4" data-testid="anv-configure">
          <div className="flex items-baseline gap-2 pb-2.5 mb-2.5 border-b border-line">
            <span className="text-[11px] uppercase tracking-[0.05em] text-accent font-semibold">
              Set up
            </span>
            <span className="text-[14px] font-semibold">{picked.title}</span>
            <span className="ml-auto text-[12px] text-faint max-sm:hidden">{picked.cadence}</span>
          </div>
          <p className="text-[13px] text-muted leading-relaxed m-0">
            Runs as the <strong className="text-ink">{picked.worker}</strong> under its own
            approval rules — anything client-facing waits for you. Schedule and instructions
            stay editable in the task's detail page.
          </p>
          {/* The original quickstart's vocabulary: one row per recommended connector —
              what it is, why this job wants it, whether it's connected. The job still
              runs on workspace files without them, so nothing here blocks Create. */}
          {picked.conns.length > 0 && (
            <div className="mt-2.5">
              {picked.conns.map(({ name, why }) => {
                const cs = connState(name);
                const on = !!cs?.connected;
                return (
                  <div key={name} className="flex items-center gap-3 py-2.5 border-b border-line last:border-b-0">
                    {cs && <ConnectorBadge connector={cs} size={26} title={cs.title} />}
                    <span className="min-w-0 flex-1">
                      <span className="block text-[13px] font-medium">{cs?.title || name}</span>
                      <span className="block text-[12px] text-faint">{why}</span>
                    </span>
                    {on ? (
                      <span className="text-[13px] text-ok">✓ Connected</span>
                    ) : (
                      <button
                        className="px-3.5 py-1 rounded-full border border-line text-[13px] hover:bg-paper"
                        data-testid={`anv-setup-${name}`}
                        onClick={() => onOpenIntegrations?.()}
                      >
                        Set up ›
                      </button>
                    )}
                  </div>
                );
              })}
              <div className="text-[11px] text-faint mt-2">
                Optional for now — the job reads its workspace files either way; connectors add
                live data when they're ready.
              </div>
            </div>
          )}
          <div className="tmpl-form-actions mt-3">
            <button
              className="btn-primary sm"
              data-testid="anv-create"
              disabled={busy}
              onClick={() =>
                onCreate({
                  title: picked.title,
                  instructions: picked.instructions,
                  agent: picked.agent,
                  cron: picked.cron,
                })
              }
            >
              {busy ? "Creating…" : `Create — ${picked.cadence}`}
            </button>
            <button className="link" onClick={() => setPickedKey(null)}>
              cancel
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
