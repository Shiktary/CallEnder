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
import type { RecurrenceRule } from "@/lib/recurrence";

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

const weekly: RecurrenceRule = {
  frequency: "weekly",
  interval: 1,
  weekdays: ["friday"],
  count: 4,
  until: null,
};
const select = (name: string) =>
  screen.getByLabelText(name) as HTMLSelectElement;
const reviewed = (onConfirm: ReturnType<typeof vi.fn>) =>
  onConfirm.mock.calls[0][0];

test("a repeat rule is shown in plain English with its fields filled in", () => {
  setup(made({ recurrence: weekly }));

  expect(screen.getByText("Every week on Friday, 4 times")).toBeDefined();
  expect(select("Repeat").value).toBe("weekly");
  expect(field("Repeat every").value).toBe("1");
  expect((screen.getByLabelText("Friday") as HTMLInputElement).checked).toBe(
    true,
  );
  expect((screen.getByLabelText("Monday") as HTMLInputElement).checked).toBe(
    false,
  );
  expect(select("Ends").value).toBe("count");
  expect(field("Number of times").value).toBe("4");
});

test("without a repeat rule the form says it does not repeat and shows no repeat fields", () => {
  setup();

  expect(select("Repeat").value).toBe("none");
  expect(screen.queryByLabelText("Repeat every")).toBeNull();
  expect(screen.queryByRole("button", { name: "Remove repeat" })).toBeNull();
  expect(screen.queryByText(/with no end date/)).toBeNull();
});

test("the rule can be changed and the plain English follows each change", () => {
  const onConfirm = setup(made({ recurrence: weekly }));

  fireEvent.click(screen.getByLabelText("Monday"));
  expect(
    screen.getByText("Every week on Monday and Friday, 4 times"),
  ).toBeDefined();
  change("Repeat every", "2");
  expect(
    screen.getByText("Every 2 weeks on Monday and Friday, 4 times"),
  ).toBeDefined();
  fireEvent.change(select("Repeat"), { target: { value: "monthly" } });
  expect(screen.getByText("Every 2 months, 4 times")).toBeDefined();
  expect(screen.queryByLabelText("Friday")).toBeNull();
  fireEvent.change(select("Ends"), { target: { value: "never" } });
  expect(screen.getByText("Every 2 months, with no end date")).toBeDefined();
  fireEvent.change(select("Ends"), { target: { value: "until" } });
  change("Last day", "2027-06-30");
  expect(screen.getByText("Every 2 months, until June 30, 2027")).toBeDefined();
  confirm();

  expect(reviewed(onConfirm).recurrence).toEqual({
    frequency: "monthly",
    interval: 2,
    weekdays: [],
    count: null,
    until: "2027-06-30",
  });
});

test("weekdays are sent in week order", () => {
  const onConfirm = setup(made({ recurrence: { ...weekly, weekdays: [] } }));

  fireEvent.click(screen.getByLabelText("Friday"));
  fireEvent.click(screen.getByLabelText("Monday"));
  confirm();

  expect(reviewed(onConfirm).recurrence.weekdays).toEqual(["monday", "friday"]);
});

test("the rule can be removed with the button", () => {
  const onConfirm = setup(made({ recurrence: weekly }));

  fireEvent.click(screen.getByRole("button", { name: "Remove repeat" }));

  expect(select("Repeat").value).toBe("none");
  expect(screen.queryByText(/Every week/)).toBeNull();
  expect(screen.queryByLabelText("Repeat every")).toBeNull();
  confirm();
  expect(reviewed(onConfirm).recurrence).toBeNull();
});

test("choosing Does not repeat also removes it", () => {
  const onConfirm = setup(made({ recurrence: weekly }));

  fireEvent.change(select("Repeat"), { target: { value: "none" } });
  confirm();

  expect(reviewed(onConfirm).recurrence).toBeNull();
});

test("a repeat can be added to an event that has none", () => {
  const onConfirm = setup();

  fireEvent.change(select("Repeat"), { target: { value: "daily" } });

  expect(screen.getByText("Every day, with no end date")).toBeDefined();
  expect(screen.getByRole("button", { name: "Remove repeat" })).toBeDefined();
  confirm();
  expect(reviewed(onConfirm).recurrence).toEqual({
    frequency: "daily",
    interval: 1,
    weekdays: [],
    count: null,
    until: null,
  });
});

test("the unit follows the interval", () => {
  setup(made({ recurrence: { ...weekly, interval: 1 } }));

  expect(screen.getByText("week")).toBeDefined();
  change("Repeat every", "3");
  expect(screen.getByText("weeks")).toBeDefined();
});

test.each([
  ["Repeat every", "0", /whole number from 1 to 99/i],
  ["Number of times", "731", /whole number from 1 to 730/i],
])(
  "%s of %s blocks confirming, names the problem and takes the focus",
  (label, value, message) => {
    const onConfirm = setup(made({ recurrence: weekly }));

    change(label, value);
    expect(screen.getByText(message)).toBeDefined();
    expect(screen.queryByText(/Every week on Friday/)).toBeNull();
    confirm();

    expect(onConfirm).not.toHaveBeenCalled();
    expect(document.activeElement).toBe(field(label));
  },
);

test("weekdays that miss the first event's day block confirming until fixed", () => {
  const onConfirm = setup(
    made({ recurrence: { ...weekly, weekdays: ["monday"] } }),
  );

  expect(screen.getByText(/first event is on a Friday/i)).toBeDefined();
  confirm();
  expect(onConfirm).not.toHaveBeenCalled();
  expect(document.activeElement).toBe(screen.getByLabelText("Monday"));

  change("Start date", "2026-12-14");
  change("End date", "2026-12-14");
  expect(screen.queryByText(/first event is on/i)).toBeNull();
  confirm();
  expect(onConfirm).toHaveBeenCalledTimes(1);
});

test("a repeat that ends before the first event blocks confirming", () => {
  const onConfirm = setup(
    made({ recurrence: { ...weekly, count: null, until: "2026-12-01" } }),
  );

  expect(screen.getByText(/can.t end before the first event/i)).toBeDefined();
  confirm();

  expect(onConfirm).not.toHaveBeenCalled();
});

const guestBox = () => screen.getByLabelText("Add a guest") as HTMLInputElement;
const addGuest = () =>
  fireEvent.click(screen.getByRole("button", { name: "Add guest" }));

test("guests are listed, each with a button that removes it", () => {
  const onConfirm = setup(
    made({ guests: ["sam@example.com", "lee@example.com"] }),
  );

  expect(screen.getByText("sam@example.com")).toBeDefined();
  fireEvent.click(
    screen.getByRole("button", { name: "Remove sam@example.com" }),
  );

  expect(screen.queryByText("sam@example.com")).toBeNull();
  expect(document.activeElement).toBe(guestBox());
  confirm();
  expect(reviewed(onConfirm).guests).toEqual(["lee@example.com"]);
});

test("with no guests the list says so and invitations are not mentioned as sent", () => {
  setup();

  expect(screen.getByText("No guests.")).toBeDefined();
});

test("a guest can be added with the button, and invitations are mentioned", () => {
  const onConfirm = setup(made({ guests: ["sam@example.com"] }));

  fireEvent.change(guestBox(), { target: { value: "Lee@Example.com" } });
  addGuest();

  expect(screen.getByText("Lee@Example.com")).toBeDefined();
  expect(guestBox().value).toBe("");
  expect(screen.getByText(/invitation/i)).toBeDefined();
  confirm();
  expect(reviewed(onConfirm).guests).toEqual([
    "sam@example.com",
    "Lee@Example.com",
  ]);
});

test("Enter in the guest box adds the guest and does not submit the form", () => {
  const onConfirm = setup();

  fireEvent.change(guestBox(), { target: { value: "lee@example.com" } });
  fireEvent.keyDown(guestBox(), { key: "Enter" });

  expect(screen.getByText("lee@example.com")).toBeDefined();
  expect(onConfirm).not.toHaveBeenCalled();
  expect(screen.queryByRole("alert")).toBeNull();
});

test("several addresses can be added at once", () => {
  setup();

  fireEvent.change(guestBox(), {
    target: { value: "a@example.com, b@example.com" },
  });
  addGuest();

  expect(screen.getByText("a@example.com")).toBeDefined();
  expect(screen.getByText("b@example.com")).toBeDefined();
});

test.each([
  ["not-an-email", /isn.t a valid email address/i],
  ["sam@example.com", /already on the list/i],
  ["", /enter an email address/i],
])(
  "adding %j is refused with a reason, and the text stays",
  (value, message) => {
    setup(made({ guests: ["sam@example.com"] }));

    fireEvent.change(guestBox(), { target: { value } });
    addGuest();

    expect(screen.getByText(message)).toBeDefined();
    expect(guestBox().value).toBe(value);
    expect(guestBox().getAttribute("aria-invalid")).toBe("true");
    expect(guestBox().getAttribute("aria-describedby")).toBeTruthy();
  },
);

test("editing the box clears the refusal", () => {
  setup();
  fireEvent.change(guestBox(), { target: { value: "nope" } });
  addGuest();

  fireEvent.change(guestBox(), { target: { value: "nope@example.com" } });

  expect(screen.queryByText(/isn.t a valid email address/i)).toBeNull();
});

test("an address left in the box blocks confirming, and says to add it", () => {
  const onConfirm = setup();

  fireEvent.change(guestBox(), { target: { value: "lee@example.com" } });
  confirm();

  expect(onConfirm).not.toHaveBeenCalled();
  expect(screen.getByText(/add guest/i, { selector: "p" })).toBeDefined();
  expect(document.activeElement).toBe(guestBox());
});
