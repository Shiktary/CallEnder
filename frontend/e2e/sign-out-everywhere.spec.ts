import { expect, test, type Page } from "@playwright/test";

async function signIn(page: Page) {
  await page.goto("/");
  await page.getByRole("link", { name: "Sign in with Google" }).click();
  await expect(page.getByLabel("Describe the event")).toBeVisible();
}

test("signing out everywhere also signs out another browser", async ({ browser }) => {
  // Two browser contexts have separate cookie jars, like two computers.
  const laptop = await browser.newContext();
  const phone = await browser.newContext();
  const laptopPage = await laptop.newPage();
  const phonePage = await phone.newPage();
  await signIn(laptopPage);
  await signIn(phonePage);

  await laptopPage.getByRole("button", { name: "Sign out everywhere" }).click();

  await expect(laptopPage.getByRole("status")).toHaveText(
    "You're signed out in every browser.",
  );
  await expect(laptopPage.getByRole("link", { name: "Sign in with Google" })).toBeVisible();
  // The other browser still has its cookie, but the server no longer accepts it.
  expect((await phone.cookies()).some((cookie) => cookie.name === "ca_session")).toBe(true);
  await phonePage.reload();
  await expect(phonePage.getByRole("link", { name: "Sign in with Google" })).toBeVisible();

  await laptop.close();
  await phone.close();
});
