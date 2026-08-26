import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { ScheduledView } from "./ScheduledView";

// Anthovai's expectations for the automation create form: a standing job belongs to a
// worker, so the form must offer the roster — filtered to workers that can actually
// carry a schedule — and send the choice.

const PERSONAS = {
  personas: [
    { id: "cowork", name: "Coworker", icon: "cowork", tagline: "", requires_folder: false, enabled: true, surfaced: true, default: true, scheduling: true },
    { id: "anthovai-operations", name: "Anthovai Operations Worker", icon: "cowork", tagline: "", requires_folder: false, enabled: true, surfaced: true, default: false, scheduling: true },
    { id: "anthovai-redteam", name: "Anthovai Red Team Worker", icon: "cowork", tagline: "", requires_folder: false, enabled: true, surfaced: true, default: false, scheduling: false },
    { id: "off", name: "Disabled One", icon: "cowork", tagline: "", requires_folder: false, enabled: false, surfaced: false, default: false, scheduling: true },
  ],
};

function stubFetch() {
  const calls: { url: string; body: any }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      if ((init?.method || "GET") === "POST" && url.includes("/v1/automations")) {
        calls.push({ url, body: JSON.parse(String(init!.body)) });
        return {
          ok: true,
          json: async () => ({ ok: true, task: { id: "task-1", title: "t", agent: calls[0].body.agent } }),
        } as Response;
      }
      if (url.includes("/v1/personas")) return { ok: true, json: async () => PERSONAS } as Response;
      if (url.includes("/v1/automations")) return { ok: true, json: async () => ({ tasks: [] }) } as Response;
      return { ok: true, json: async () => ({}) } as Response;
    }),
  );
  return calls;
}

async function openForm() {
  render(<ScheduledView onOpenRun={() => {}} onRunNow={() => {}} />);
  fireEvent.click((await screen.findAllByText("+ New automation"))[0]);
  return screen.findByTestId("automation-agent");
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("The automation form's worker picker", () => {
  it("offers the schedulable roster and nothing else", async () => {
    stubFetch();

    const picker = await openForm();
    await waitFor(() => expect(picker.querySelectorAll("option").length).toBe(2));

    const offered = [...picker.querySelectorAll("option")].map((o) => o.textContent);
    expect(offered).toEqual(["Coworker", "Anthovai Operations Worker"]);
    // Red Team declares scheduling: false; the server would refuse it, so the picker
    // must not offer it. Disabled personas don't appear either.
    expect(offered).not.toContain("Anthovai Red Team Worker");
    expect(offered).not.toContain("Disabled One");
  });

  it("sends the chosen worker with the create", async () => {
    const calls = stubFetch();

    const picker = await openForm();
    await waitFor(() => expect(picker.querySelectorAll("option").length).toBe(2));
    fireEvent.change(picker, { target: { value: "anthovai-operations" } });
    fireEvent.change(screen.getByPlaceholderText(/Title/), { target: { value: "Daily brief" } });
    fireEvent.change(screen.getByPlaceholderText(/What should it do/), {
      target: { value: "Summarize the day." },
    });
    fireEvent.click(screen.getByText("Create automation"));

    await waitFor(() => expect(calls.length).toBe(1));
    expect(calls[0].body.agent).toBe("anthovai-operations");
    expect(calls[0].body.title).toBe("Daily brief");
    expect(calls[0].body.cron).toBeTruthy();
  });

  it("defaults to the generic coworker when nothing is picked", async () => {
    const calls = stubFetch();

    await openForm();
    fireEvent.change(screen.getByPlaceholderText(/Title/), { target: { value: "t" } });
    fireEvent.change(screen.getByPlaceholderText(/What should it do/), { target: { value: "x" } });
    fireEvent.click(screen.getByText("Create automation"));

    await waitFor(() => expect(calls.length).toBe(1));
    expect(calls[0].body.agent).toBe("cowork");
  });
});

describe("The installed-jobs list is a card grid, not flat rows", () => {
  function stubWithTasks() {
    const patches: { url: string; body: any }[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        const method = (init?.method || "GET").toUpperCase();
        if (method === "PATCH" && url.includes("/v1/automations/")) {
          patches.push({ url, body: JSON.parse(String(init!.body)) });
          return { ok: true, json: async () => ({ ok: true }) } as Response;
        }
        if (url.includes("/v1/personas")) return { ok: true, json: async () => PERSONAS } as Response;
        if (url.includes("/v1/automations")) {
          return {
            ok: true,
            json: async () => ({
              tasks: [
                { id: "t-hr", title: "HR: applicant screening sweep", instructions: "Screen new applications.", agent: "anthovai-operations", enabled: false, schedule: "Weekdays 09:00", next_run: null, last_run: null, last_status: null, run_count: 0, notify_on_completion: false, workspace: "", always_allowed: [] },
                { id: "t-on", title: "Admin: daily operations brief", instructions: "Produce today's brief.", agent: "cowork", enabled: true, schedule: "Weekdays 08:00", next_run: 1790000000, last_run: null, last_status: null, run_count: 3, notify_on_completion: false, workspace: "", always_allowed: [] },
              ],
            }),
          } as Response;
        }
        return { ok: true, json: async () => ({}) } as Response;
      }),
    );
    return patches;
  }

  it("dresses a template-matched job in the template's clean card, worker from the real agent", async () => {
    stubWithTasks();
    render(<ScheduledView onOpenRun={() => {}} onRunNow={() => {}} />);

    const card = await screen.findByTestId("sched-card-t-hr");
    // Short display title + human blurb from the template — never raw instructions.
    expect(card.textContent).toContain("Applicant screening");
    expect(card.textContent).toContain("screened against the role's real requirements");
    expect(card.textContent).not.toContain("Screen new applications.");
    // The worker chip reflects the job's ACTUAL agent (this one was rebound to
    // Operations), stripped of the brand prefix — not the template's default worker.
    expect(card.textContent).toContain("Operations · Weekdays 09:00");
    // The old flat-row noise stays gone: no "next —", no "0 runs", no "Paused · …".
    expect(card.textContent).not.toContain("next —");
    expect(card.textContent).not.toContain("0 runs");
  });

  it("a custom job (no template match) falls back to its own title and instructions", async () => {
    const patches: { url: string; body: any }[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.includes("/v1/personas")) return { ok: true, json: async () => PERSONAS } as Response;
        if (url.includes("/v1/automations")) {
          return {
            ok: true,
            json: async () => ({
              tasks: [
                { id: "t-x", title: "My own thing", instructions: "Do the custom thing.", agent: "cowork", enabled: true, schedule: "Daily 06:00", next_run: 1790000000, last_run: null, last_status: null, run_count: 0, notify_on_completion: false, workspace: "", always_allowed: [] },
              ],
            }),
          } as Response;
        }
        return { ok: true, json: async () => ({}) } as Response;
      }),
    );
    render(<ScheduledView onOpenRun={() => {}} onRunNow={() => {}} />);

    const card = await screen.findByTestId("sched-card-t-x");
    expect(card.textContent).toContain("My own thing");
    expect(card.textContent).toContain("Do the custom thing.");
    expect(card.textContent).toContain("Coworker · Daily 06:00");
  });

  it("arms a paused job straight from the card", async () => {
    const patches = stubWithTasks();
    render(<ScheduledView onOpenRun={() => {}} onRunNow={() => {}} />);

    const toggle = await screen.findByTestId("sched-toggle-t-hr");
    expect(toggle.textContent).toBe("Enable");
    fireEvent.click(toggle);

    await waitFor(() => expect(patches.length).toBe(1));
    expect(patches[0].url).toContain("/v1/automations/t-hr");
    expect(patches[0].body).toEqual({ enabled: true });
  });

  it("pauses a running job from the card without opening the detail", async () => {
    const patches = stubWithTasks();
    render(<ScheduledView onOpenRun={() => {}} onRunNow={() => {}} />);

    fireEvent.click(await screen.findByTestId("sched-toggle-t-on"));

    await waitFor(() => expect(patches.length).toBe(1));
    expect(patches[0].body).toEqual({ enabled: false });
  });
});
