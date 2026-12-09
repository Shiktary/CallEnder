import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { ReviewForm } from "@/components/ReviewForm";
import type { CreatedDraft } from "@/lib/drafts";

function made(
  overrides: Partial<CreatedDraft["draft"]> = {},
  extra: Partial<CreatedDraft> = {},
): CreatedDraft {
  return {
    id: "11111111-1111-1111-1111-111111111111",
    draft: {
      title: "Dentist",
      all_day: false,
      start_date: "2026-12-11",
      start_time: "14:00:00",
      end_date: "2026-12-11",
      end_time: "15:00:00",
      time_zone: "Europe/Istanbul",
      location: "Main St 5",
      description: "Bring X-rays",
      guests: [],
      recurrence: null,
      ...overrides,
    },
    assumptions: [],
    warnings: [],
    html_link: null,
    ...extra,
  };
}

function setup(created: CreatedDraft = made()) {
  const onConfirm = vi.fn();
  render(<ReviewForm created={created} onConfirm={onConfirm} />);
  return onConfirm;
}

const field = (name: string) =>
  screen.getByLabelText(name) as HTMLInputElement | HTMLTextAreaElement;
const change = (name: string, value: string) =>
  fireEvent.change(field(name), { target: { value } });
const confirm = () =>
  fireEvent.click(screen.getByRole("button", { name: "Confirm event" }));

afterEach(cleanup);

test("every field starts with the value the assistant found", () => {
  setup();

  expect(field("Title").value).toBe("Dentist");
  expect((field("All day") as HTMLInputElement).checked).toBe(false);
  expect(field("Start date").value).toBe("2026-12-11");
  expect(field("Start time").value).toBe("14:00");
  expect(field("End date").value).toBe("2026-12-11");
  expect(field("End time").value).toBe("15:00");
  expect(field("Time zone").value).toBe("Europe/Istanbul");
  expect(field("Location").value).toBe("Main St 5");
  expect(field("Description").value).toBe("Bring X-rays");
});

test("every field can be edited and the edits are what gets confirmed", () => {
  const onConfirm = setup();

  change("Title", "Dentist (moved)");
  change("Start date", "2026-12-14");
  change("Start time", "09:30");
  change("End date", "2026-12-14");
  change("End time", "10:15");
  change("Time zone", "America/New_York");
  change("Location", "Clinic");
  change("Description", "Bring a coat");
  confirm();

  expect(onConfirm).toHaveBeenCalledWith({
    title: "Dentist (moved)",
    all_day: false,
    start_date: "2026-12-14",
    start_time: "09:30",
    end_date: "2026-12-14",
    end_time: "10:15",
    time_zone: "America/New_York",
    location: "Clinic",
    description: "Bring a coat",
    guests: [],
    recurrence: null,
  });
});

test("all day hides the times and sends none, and turning it off brings the times back", () => {
  const onConfirm = setup();

  fireEvent.click(field("All day"));
  expect(screen.queryByLabelText("Start time")).toBeNull();
  expect(screen.queryByLabelText("End time")).toBeNull();
  confirm();
  expect(onConfirm).toHaveBeenCalledWith(
    expect.objectContaining({
      all_day: true,
      start_time: null,
      end_time: null,
    }),
  );

  fireEvent.click(field("All day"));
  expect(field("Start time").value).toBe("14:00");
});

test("the time zone offers the zones the server knows, and the draft's own", () => {
  setup(made({ time_zone: "Europe/Istanbul" }));

  const options = Array.from(document.querySelectorAll("datalist option")).map(
    (o) => o.getAttribute("value"),
  );
  expect(options).toContain("Europe/Istanbul");
  expect(options).toContain("America/New_York");
  expect(field("Time zone").getAttribute("list")).toBe(
    document.querySelector("datalist")?.getAttribute("id"),
  );
});

test("a draft with nothing filled in shows what is missing straight away", () => {
  setup(
    made({
      title: null,
      start_date: null,
      start_time: null,
      end_date: null,
      end_time: null,
      location: null,
      description: null,
    }),
  );

  expect(screen.getByText("Add a title.")).toBeDefined();
  expect(screen.getByText("Add a start date.")).toBeDefined();
  expect(screen.getByText("Add a start time.")).toBeDefined();
  expect(screen.getByText("Add an end date.")).toBeDefined();
  expect(screen.getByText("Add an end time.")).toBeDefined();
  expect(field("Title").getAttribute("aria-invalid")).toBe("true");
  expect(field("Title").getAttribute("aria-describedby")).toBeTruthy();
  expect(field("Location").getAttribute("aria-invalid")).not.toBe("true");
});

test("confirming with missing values does not go ahead, says why, and focuses the first problem", () => {
  const onConfirm = setup(made({ title: null, start_date: null }));

  confirm();

  expect(onConfirm).not.toHaveBeenCalled();
  expect(screen.getByRole("alert").textContent).toMatch(/fix 2 things/i);
  expect(document.activeElement).toBe(field("Title"));
});

test("one problem is worded in the singular", () => {
  setup(made({ title: null }));

  confirm();

  expect(screen.getByRole("alert").textContent).toMatch(/fix 1 thing before/i);
});

test("the focus goes to the first problem in page order, not the first one found", () => {
  setup(made({ end_time: "13:00" }));

  confirm();

  expect(document.activeElement).toBe(field("End time"));
});

test.each([
  ["an end time before the start", { end_time: "13:00" }, /after the start/i],
  ["an end time equal to the start", { end_time: "14:00" }, /after the start/i],
  [
    "an end date before the start date",
    { end_date: "2026-12-10" },
    /before the start/i,
  ],
  ["an unknown time zone", { time_zone: "Mars/Olympus" }, /time zone/i],
  ["a title over 300 characters", { title: "x".repeat(301) }, /300/],
  ["a location over 500 characters", { location: "x".repeat(501) }, /500/],
  [
    "a description over 8000 characters",
    { description: "x".repeat(8001) },
    /8000/,
  ],
])("%s blocks confirming", (_name, overrides, message) => {
  const onConfirm = setup(made(overrides));

  expect(screen.getAllByText(message).length).toBeGreaterThan(0);
  confirm();

  expect(onConfirm).not.toHaveBeenCalled();
});

test("fixing the problem clears it and allows confirming", () => {
  const onConfirm = setup(made({ title: null }));
  confirm();

  change("Title", "Dentist");

  expect(screen.queryByText("Add a title.")).toBeNull();
  expect(field("Title").getAttribute("aria-invalid")).not.toBe("true");
  confirm();
  expect(onConfirm).toHaveBeenCalledTimes(1);
  expect(screen.queryByRole("alert")).toBeNull();
});

test("the same-day all-day event is accepted and a blank location is sent as nothing", () => {
  const onConfirm = setup(
    made({ all_day: true, start_time: null, end_time: null, location: null }),
  );

  confirm();

  expect(onConfirm).toHaveBeenCalledWith(
    expect.objectContaining({
      all_day: true,
      location: null,
      description: "Bring X-rays",
    }),
  );
});

test("what the assistant assumed and what to check are visible", () => {
  setup(
    made(
      {},
      { assumptions: ["Lasts 60 minutes"], warnings: ["No year given"] },
    ),
  );

  expect(screen.getByText(/Lasts 60 minutes/)).toBeDefined();
  expect(screen.getByText(/No year given/)).toBeDefined();
  expect(screen.getByText(/the assistant assumed/i)).toBeDefined();
  expect(screen.getByText(/check before confirming/i)).toBeDefined();
});

test("with nothing assumed or flagged, no such sections are shown", () => {
  setup();

  expect(screen.queryByText(/the assistant assumed/i)).toBeNull();
  expect(screen.queryByText(/check before confirming/i)).toBeNull();
});

test("guests and a repeat rule that this form does not edit are shown and kept", () => {
  const recurrence = {
    frequency: "weekly",
    interval: 1,
    weekdays: [],
    count: 4,
    until: null,
  };
  const onConfirm = setup(made({ guests: ["sam@example.com"], recurrence }));

  expect(screen.getByText(/sam@example\.com/)).toBeDefined();
  expect(screen.getByText(/repeats/i)).toBeDefined();
  confirm();

  expect(onConfirm).toHaveBeenCalledWith(
    expect.objectContaining({ guests: ["sam@example.com"], recurrence }),
  );
});

test("the form is a labelled group with keyboard-reachable controls only", () => {
  setup();

  const form = screen.getByRole("form", { name: /review the event/i });
  const controls = within(form)
    .getAllByRole("textbox")
    .concat(within(form).getAllByRole("button"));
  expect(controls.every((el) => el.getAttribute("tabindex") !== "-1")).toBe(
    true,
  );
  expect(
    within(form).getByRole("button", { name: "Confirm event" }),
  ).toBeDefined();
});

test("typing keeps the same input, so focus is not lost between keystrokes", () => {
  setup();
  const title = field("Title");
  title.focus();

  change("Title", "Dentist, 2nd visit");

  expect(field("Title")).toBe(title);
  expect(document.activeElement).toBe(title);
});
