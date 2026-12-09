import { expect, test, type APIRequestContext } from "@playwright/test";

import { BACKEND_URL } from "../playwright.config";

// What the fake Google Calendar has stored, read from the test backend.
async function calendarEvents(request: APIRequestContext) {
  const response = await request.get(`${BACKEND_URL}/fake-google/calendar-events`);
  expect(response.ok()).toBe(true);
  return (await response.json()) as Record<string, unknown>[];
}

test("a tester signs in, describes an event, reviews it and adds it to the calendar", async ({
  page,
  request,
}) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Sign in with Google" }).click();

  // Back from the fake consent screen, signed in.
  const description = page.getByLabel("Describe the event");
  await expect(description).toBeVisible();
  await description.fill(
    "Lunch with sam@example.com next Friday at 1pm at Cafe Nero",
  );
  await page.getByRole("button", { name: "Create draft" }).click();

  // The draft, as the fake model answered and the real parser checked it.
  await expect(page.getByLabel("Title")).toHaveValue("Lunch with Sam");
  await expect(page.getByLabel("Start date")).toHaveValue("2026-12-18");
  await expect(page.getByLabel("Start time")).toHaveValue("13:00");
  await expect(page.getByLabel("Time zone")).toHaveValue("Europe/Istanbul");
  await expect(page.getByText("Lasts 60 minutes")).toBeVisible();
  // The model also suggested an address that is not in the text: it is dropped.
  await expect(page.getByText(/Left out guest “boss@example\.org”/)).toBeVisible();

  await page.getByLabel("Title").fill("Lunch with Sam and Kim");
  await page.getByLabel("Add a guest").fill("kim@example.org");
  await page.getByRole("button", { name: "Add guest" }).click();
  await page.getByRole("button", { name: "Confirm event" }).click();

  // The last look: every recipient listed, and nothing written yet.
  await expect(
    page.getByRole("heading", { name: "Add this event?" }),
  ).toBeVisible();
  await expect(
    page
      .getByRole("list", { name: /invitation by email/ })
      .getByRole("listitem"),
  ).toHaveText(["sam@example.com", "kim@example.org"]);
  await expect(
    page.getByText("Friday, December 18, 2026, 13:00 to 14:00 (Europe/Istanbul)"),
  ).toBeVisible();
  expect(await calendarEvents(request)).toEqual([]);

  await page.getByRole("button", { name: "Add to Google Calendar" }).click();

  await expect(
    page.getByRole("heading", { name: "Added to Google Calendar" }),
  ).toBeVisible();
  const events = await calendarEvents(request);
  expect(events).toHaveLength(1);
  const [event] = events;
  expect(event).toMatchObject({
    summary: "Lunch with Sam and Kim",
    location: "Cafe Nero",
    start: { dateTime: "2026-12-18T13:00:00+03:00", timeZone: "Europe/Istanbul" },
    end: { dateTime: "2026-12-18T14:00:00+03:00", timeZone: "Europe/Istanbul" },
    attendees: [{ email: "sam@example.com" }, { email: "kim@example.org" }],
  });
  await expect(
    page.getByRole("link", { name: "Open in Google Calendar" }),
  ).toHaveAttribute(
    "href",
    `https://calendar.example/event/${String(event.id)}`,
  );
});
