import { expect, test, type Page } from "@playwright/test";

// The page background, as the browser paints it.
const LIGHT_PAPER = "rgb(236, 238, 232)";
const DARK_PAPER = "rgb(28, 23, 19)";
const background = (page: Page) =>
  page.evaluate(() => getComputedStyle(document.body).backgroundColor);

test("with no choice made, the page follows a dark system setting", async ({
  page,
}) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/");

  await expect(page.getByRole("switch", { name: "Dark mode" })).toHaveAttribute(
    "aria-checked",
    "true",
  );
  expect(await background(page)).toBe(DARK_PAPER);
});

test("the switch changes the theme, and the choice survives a reload without a flash", async ({
  page,
}) => {
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/");
  const toggle = page.getByRole("switch", { name: "Dark mode" });
  await expect(toggle).toHaveAttribute("aria-checked", "false");
  expect(await background(page)).toBe(LIGHT_PAPER);

  await toggle.click();

  await expect(toggle).toHaveAttribute("aria-checked", "true");
  expect(await background(page)).toBe(DARK_PAPER);

  // Reload with the app's JavaScript blocked: only the inline script in <head> can set the
  // theme, so a dark page proves it is dark from the first paint, before React loads.
  await page.route("**/_next/static/**/*.js", (route) => route.abort());
  await page.reload();
  expect(await background(page)).toBe(DARK_PAPER);
  await page.unroute("**/_next/static/**/*.js");

  // With React back, the switch shows the remembered choice and can switch back.
  await page.reload();
  await expect(toggle).toHaveAttribute("aria-checked", "true");

  await toggle.click();
  expect(await background(page)).toBe(LIGHT_PAPER);
});
