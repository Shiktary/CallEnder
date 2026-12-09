import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { EventInput } from "@/components/EventInput";

const created = {
  id: "11111111-1111-1111-1111-111111111111",
  draft: {
    title: "Dentist",
    all_day: false,
    time_zone: "Europe/Istanbul",
    guests: [],
  },
  assumptions: [],
  warnings: [],
  html_link: null,
};

type Reply = {
  status: number;
  body?: unknown;
  headers?: Record<string, string>;
};

function serve(...replies: Reply[]) {
  const queue = [...replies];
  const fetchMock = vi.fn(async () => {
    const reply = queue.length > 1 ? queue.shift()! : queue[0];
    return new Response(
      reply.body === undefined ? null : JSON.stringify(reply.body),
      {
        status: reply.status,
        headers: reply.headers,
      },
    );
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function setup() {
  const onCreated = vi.fn();
  const onSignedOut = vi.fn();
  render(<EventInput onCreated={onCreated} onSignedOut={onSignedOut} />);
  return { onCreated, onSignedOut };
}

const box = () =>
  screen.getByLabelText("Describe the event") as HTMLTextAreaElement;
const submit = () =>
  screen.getByRole("button", {
    name: /create draft|creating draft/i,
  }) as HTMLButtonElement;
const type = (text: string) =>
  fireEvent.change(box(), { target: { value: text } });

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("there is a labelled box and the button waits for some text", () => {
  setup();

  expect(box().tagName).toBe("TEXTAREA");
  expect(submit().disabled).toBe(true);
  type("   \n ");
  expect(submit().disabled).toBe(true);
  type("lunch tomorrow");
  expect(submit().disabled).toBe(false);
});

test("submitting sends the text with the browser time zone and hands back the draft", async () => {
  const fetchMock = serve({ status: 201, body: created });
  const { onCreated } = setup();

  type("dentist friday 2pm");
  fireEvent.click(submit());

  await waitFor(() => expect(onCreated).toHaveBeenCalledWith(created));
  const init = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
  expect(JSON.parse(init[1].body as string)).toEqual({
    text: "dentist friday 2pm",
    time_zone: Intl.DateTimeFormat().resolvedOptions().timeZone,
  });
});

test("while waiting: busy button, read-only box, a status message, and no second request", async () => {
  let finish: (response: Response) => void = () => {};
  const fetchMock = vi.fn(
    () => new Promise<Response>((resolve) => (finish = resolve)),
  );
  vi.stubGlobal("fetch", fetchMock);
  const { onCreated } = setup();
  type("lunch tomorrow");

  fireEvent.click(submit());
  fireEvent.click(submit());
  fireEvent.keyDown(box(), { key: "Enter", ctrlKey: true });

  expect(fetchMock).toHaveBeenCalledTimes(1);
  expect(submit().disabled).toBe(true);
  expect(submit().textContent).toMatch(/creating draft/i);
  expect(box().readOnly).toBe(true);
  expect(screen.getByRole("status").textContent).toMatch(/reading/i);

  await act(async () =>
    finish(new Response(JSON.stringify(created), { status: 201 })),
  );

  await waitFor(() => expect(onCreated).toHaveBeenCalledTimes(1));
  expect(box().readOnly).toBe(false);
  expect(screen.queryByRole("status")).toBeNull();
});

test("Ctrl+Enter and Cmd+Enter submit, a plain Enter only adds a line", async () => {
  const fetchMock = serve({ status: 201, body: created });
  const { onCreated } = setup();
  type("lunch tomorrow");

  fireEvent.keyDown(box(), { key: "Enter" });
  expect(fetchMock).not.toHaveBeenCalled();
  fireEvent.keyDown(box(), { key: "Enter", ctrlKey: true });
  await waitFor(() => expect(onCreated).toHaveBeenCalledTimes(1));
  fireEvent.keyDown(box(), { key: "Enter", metaKey: true });
  await waitFor(() => expect(onCreated).toHaveBeenCalledTimes(2));
});

test("Ctrl+Enter does nothing while the box is empty", () => {
  const fetchMock = serve({ status: 201, body: created });
  setup();

  fireEvent.keyDown(box(), { key: "Enter", ctrlKey: true });

  expect(fetchMock).not.toHaveBeenCalled();
});

test.each([
  [{ status: 503, body: {} }, /unavailable.*try again/i],
  [{ status: 502, body: {} }, /rephras/i],
  [{ status: 422, body: {} }, /check/i],
  [{ status: 500, body: {} }, /something went wrong/i],
])("%j shows what to do and keeps the text", async (reply, message) => {
  serve(reply);
  const { onCreated } = setup();
  type("lunch tomorrow");

  fireEvent.click(submit());

  await waitFor(() =>
    expect(screen.getByRole("alert").textContent).toMatch(message),
  );
  expect(box().value).toBe("lunch tomorrow");
  expect(box().readOnly).toBe(false);
  expect(submit().disabled).toBe(false);
  expect(onCreated).not.toHaveBeenCalled();
});

test("a network failure says the server cannot be reached", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Promise.reject(new TypeError("down"))),
  );
  setup();
  type("lunch tomorrow");

  fireEvent.click(submit());

  await waitFor(() =>
    expect(screen.getByRole("alert").textContent).toMatch(
      /can.t reach the server/i,
    ),
  );
});

test("rate limited: says how long to wait, and keeps the text", async () => {
  serve({ status: 429, body: {}, headers: { "Retry-After": "42" } });
  setup();
  type("lunch tomorrow");

  fireEvent.click(submit());

  await waitFor(() =>
    expect(screen.getByRole("alert").textContent).toMatch(
      /too many requests.*42 seconds/i,
    ),
  );
  expect(box().value).toBe("lunch tomorrow");
});

test("rate limited without a wait time still asks to try again later", async () => {
  serve({ status: 429, body: {} });
  setup();
  type("lunch tomorrow");

  fireEvent.click(submit());

  await waitFor(() =>
    expect(screen.getByRole("alert").textContent).toMatch(
      /too many requests.*a little while/i,
    ),
  );
});

test("a wait of one second is worded correctly", async () => {
  serve({ status: 429, body: {}, headers: { "Retry-After": "1" } });
  setup();
  type("lunch tomorrow");

  fireEvent.click(submit());

  await waitFor(() =>
    expect(screen.getByRole("alert").textContent).toMatch(/1 second\b/),
  );
});

test("an ended session is reported to the app and shows no error here", async () => {
  serve({ status: 401, body: { detail: "Not signed in" } });
  const { onSignedOut } = setup();
  type("lunch tomorrow");

  fireEvent.click(submit());

  await waitFor(() => expect(onSignedOut).toHaveBeenCalledTimes(1));
  expect(screen.queryByRole("alert")).toBeNull();
});

test("trying again after an error clears it", async () => {
  serve({ status: 503, body: {} }, { status: 201, body: created });
  const { onCreated } = setup();
  type("lunch tomorrow");

  fireEvent.click(submit());
  await waitFor(() => expect(screen.getByRole("alert")).toBeDefined());
  fireEvent.click(submit());

  await waitFor(() => expect(onCreated).toHaveBeenCalledTimes(1));
  expect(screen.queryByRole("alert")).toBeNull();
});

test("editing the text after an error clears the error", async () => {
  serve({ status: 503, body: {} });
  setup();
  type("lunch tomorrow");
  fireEvent.click(submit());
  await waitFor(() => expect(screen.getByRole("alert")).toBeDefined());

  type("lunch tomorrow at noon");

  expect(screen.queryByRole("alert")).toBeNull();
});

test("text over the limit is flagged, blocks submitting, and is never sent", () => {
  const fetchMock = serve({ status: 201, body: created });
  setup();

  type("x".repeat(2001));

  expect(screen.getByRole("alert").textContent).toMatch(/1 character over/i);
  expect(box().getAttribute("aria-invalid")).toBe("true");
  expect(submit().disabled).toBe(true);
  fireEvent.keyDown(box(), { key: "Enter", ctrlKey: true });
  expect(fetchMock).not.toHaveBeenCalled();
  type("x".repeat(2003));
  expect(screen.getByRole("alert").textContent).toMatch(/3 characters over/i);
});

test("text at the limit is accepted and shows a running count near it", () => {
  setup();

  type("x".repeat(2000));

  expect(screen.queryByRole("alert")).toBeNull();
  expect(submit().disabled).toBe(false);
  expect(screen.getByText(/2000 of 2000/)).toBeDefined();
});

test("short text shows no counter", () => {
  setup();

  type("lunch tomorrow");

  expect(screen.queryByText(/of 2000/)).toBeNull();
});
