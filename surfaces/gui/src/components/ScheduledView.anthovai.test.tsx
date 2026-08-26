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
