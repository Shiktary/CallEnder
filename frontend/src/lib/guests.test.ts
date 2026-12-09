import { expect, test } from "vitest";

import { addGuests, MAX_GUESTS } from "@/lib/guests";

test("one valid address is added, trimmed, keeping its letter case", () => {
  expect(addGuests([], "  Sam@Example.com ")).toEqual({
    guests: ["Sam@Example.com"],
  });
});

test("several addresses separated by commas, semicolons, spaces or lines are all added", () => {
  expect(
    addGuests(
      ["a@example.com"],
      "b@example.com, c@example.com;d@example.com\ne@example.com",
    ),
  ).toEqual({
    guests: [
      "a@example.com",
      "b@example.com",
      "c@example.com",
      "d@example.com",
      "e@example.com",
    ],
  });
});

test.each(["", "   ", ",;"])(
  "nothing to add (%j) asks for an address",
  (input) => {
    expect(addGuests([], input)).toEqual({ error: "Enter an email address." });
  },
);

test.each([
  "sam",
  "sam@",
  "@example.com",
  "sam@example",
  "sam example@x.com",
  "sam@@example.com",
  "Sam <sam@example.com>",
])("%j is not an email address, and nothing is added", (input) => {
  const result = addGuests(["a@example.com"], `b@example.com, ${input}`);

  expect("error" in result && result.error).toMatch(
    /isn.t a valid email address/i,
  );
  expect("guests" in result).toBe(false);
});

test("the error names the address that is wrong", () => {
  const result = addGuests([], "good@example.com bad-one");

  expect("error" in result && result.error).toContain("bad-one");
});

test("an address already on the list is refused whatever its letter case", () => {
  const result = addGuests(["sam@example.com"], "SAM@example.com");

  expect("error" in result && result.error).toMatch(/already on the list/i);
});

test("the same address twice in one entry is added once", () => {
  expect(addGuests([], "a@example.com, A@example.com")).toEqual({
    guests: ["a@example.com"],
  });
});

test("the list is capped at the server's limit", () => {
  const full = Array.from(
    { length: MAX_GUESTS },
    (_, i) => `g${i}@example.com`,
  );

  expect(MAX_GUESTS).toBe(50);
  expect(addGuests(full.slice(0, 49), "last@example.com")).toEqual({
    guests: [...full.slice(0, 49), "last@example.com"],
  });
  const result = addGuests(full, "one-more@example.com");
  expect("error" in result && result.error).toMatch(/up to 50 guests/i);
});
