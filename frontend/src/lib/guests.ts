// Guests are people who get an invitation, so an address is only kept once it looks right,
// is not a repeat, and fits the server's limit. The server checks again.

export const MAX_GUESTS = 50;

const PART = String.raw`[^\s@,;<>()]+`;
const EMAIL = new RegExp(`^${PART}@${PART}\\.${PART}$`);

export type AddResult = { guests: string[] } | { error: string };

// Adds the addresses written in `input` (separated by spaces, commas, semicolons or
// lines) to `current`. Adds all of them or none, and says what is wrong.
export function addGuests(current: string[], input: string): AddResult {
  const tokens = input.split(/[\s,;]+/).filter((token) => token !== "");
  if (tokens.length === 0) return { error: "Enter an email address." };

  const bad = tokens.find((token) => !EMAIL.test(token));
  if (bad !== undefined)
    return { error: `"${bad}" isn't a valid email address.` };

  const seen = new Set(current.map((email) => email.toLowerCase()));
  const added: string[] = [];
  for (const token of tokens) {
    const key = token.toLowerCase();
    if (seen.has(key)) {
      // Repeating an address within one entry is harmless; one already listed is worth saying.
      if (current.some((email) => email.toLowerCase() === key)) {
        return { error: `${token} is already on the list.` };
      }
      continue;
    }
    seen.add(key);
    added.push(token);
  }
  if (current.length + added.length > MAX_GUESTS) {
    return { error: `You can add up to ${MAX_GUESTS} guests.` };
  }
  return { guests: [...current, ...added] };
}
