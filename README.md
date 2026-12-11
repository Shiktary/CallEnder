# Google Calendar Assistant

Describe an event in plain English, such as "Lunch with sam@example.com next Friday at 1pm at Cafe Nero", and the assistant turns it into a Google Calendar event. You check and correct every field, including the repeat rule and the guest list, and nothing is added to your calendar until you confirm. Guests get Google's usual email invitation.

It runs locally for a small group of testers: a Next.js frontend, a FastAPI backend and PostgreSQL, started with Docker Compose. Google sign-in and calendar access use your own Google Cloud OAuth client, and Gemini reads the descriptions.

## What you need

- Docker with Compose, and a network connection for the first build
- A Google account, for the one-time setup below
- For running tests outside Docker: [uv](https://docs.astral.sh/uv/) (it installs Python 3.12) and Node.js 26

## 1. Google setup

You do these steps once, in your own Google account. They produce the OAuth client the app uses for sign-in and calendar access, and a Gemini API key. Console labels change from time to time; if one differs, look for the closest match.

**Never paste a client secret or API key into a chat, an issue or a committed file.** They go only in `.env`, which Git ignores.

### Create a project and enable the Calendar API

1. Open https://console.cloud.google.com/ and create a project, for example `calendar-assistant`. Keep it selected for the steps below.
2. Go to **APIs & Services → Library**, open **Google Calendar API** and select **Enable**.

### Configure the consent screen

Open **Google Auth Platform** in the console menu.

1. **Branding:** set the app name, user support email and developer contact email. The other fields can stay empty.
2. **Audience:** choose **External** and leave the publishing status as **Testing**.
3. **Audience → Test users → Add users:** add your own Google address and each tester's (up to 100).
4. **Data Access → Add or remove scopes:** add these three, then select **Update**. If one is not listed, paste it into **Manually add scopes**.

   ```
   openid
   https://www.googleapis.com/auth/userinfo.email
   https://www.googleapis.com/auth/calendar.events.owned
   ```

   `calendar.events.owned` is a sensitive scope. That does not affect local testing; it decides how much verification Google would require for a public release.

### Create the OAuth client

1. Go to **Google Auth Platform → Clients → Create client**.
2. Application type: **Web application**.
3. Under **Authorized redirect URIs**, add exactly:

   ```
   http://localhost:3000/api/auth/callback
   ```

   No JavaScript origin is needed, because the backend handles sign-in.
4. Select **Create**, then copy the **Client ID** and **Client secret** straight into `.env` (next section).

The full secret is shown only at creation. If you lose it, add a new secret on the client's page and remove the old one. Redirect URI changes can take from a few minutes to a few hours to apply.

### Create a Gemini API key

1. Open https://aistudio.google.com/apikey and create a key, in the same project.
2. Keys created in AI Studio are restricted to the Gemini API by default. If yours shows as unrestricted, restrict it to the Gemini API.

**Decide about privacy before testers use it.** Under [Google's terms](https://ai.google.dev/gemini-api/terms):

| Usage | What Google does with your text |
|---|---|
| Unpaid (no billing account on the project) | Uses it to improve products; human reviewers may read it. Google says not to submit personal information |
| Paid (project with active billing) | Does not use it to improve products; logs it for a limited time to detect policy violations |

Event descriptions often contain names, places and email addresses. On the unpaid tier, use made-up data only.

## 2. Configure

In the repository root, create `.env` and generate the two app secrets:

```bash
cp .env.example .env
sed -i "s|^SESSION_SECRET=$|SESSION_SECRET=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')|" .env
sed -i "s|^TOKEN_ENCRYPTION_KEY=$|TOKEN_ENCRYPTION_KEY=$(python3 -c 'import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())')|" .env
```

On macOS, use `sed -i ''` instead of `sed -i`. Then open `.env` in an editor and set:

| Variable | Value |
|---|---|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Any name, password and database name for the local database |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | From the OAuth client |
| `ALLOWED_EMAILS` | The test users' addresses, separated by commas. Only these can sign in |
| `GEMINI_API_KEY` | From AI Studio |

The other values can stay as they are. `GEMINI_MODEL` chooses the Gemini model. `DATABASE_URL` is only needed for creating a new migration outside Docker: set it to `postgresql+psycopg://<user>:<password>@localhost:5432/<db>` with your database values, then run `uv run alembic revision --autogenerate -m "..."` in `backend/`.

To check, without printing any value, that everything is set:

```bash
awk -F= '/^[A-Z_]+=/{print $1, (length($0) > length($1)+1 ? "set" : "EMPTY")}' .env
```

Everything except `DATABASE_URL` should say `set`.

If you already have an older `.env`, this adds the variables it is missing without changing the others:

```bash
[ -n "$(tail -c1 .env)" ] && echo >> .env
grep -E '^[A-Z_]+=' .env.example | while IFS= read -r line; do
  grep -q "^${line%%=*}=" .env || printf '%s\n' "$line" >> .env
done
```

## 3. Run

```bash
docker compose up --build
```

On first start, and after pulling new migrations, create or update the database tables from a second terminal:

```bash
docker compose exec backend alembic upgrade head
```

Open **http://localhost:3000** (use `localhost`, not `127.0.0.1`, or Google rejects the sign-in). Ports are published on 127.0.0.1 only, so nothing is reachable from the network.

`docker compose down` stops the app and keeps the database. `docker compose down --volumes` also deletes the database. Changes under `backend/app` and `frontend/src` reload automatically; after changing dependencies or configuration files, run `docker compose up --build` again.

## Using it

1. **Sign in with Google.** Google warns that the app is not verified; as a listed test user you can continue. Allow calendar access when asked.
2. **Describe the event** and select **Create draft**.
3. **Review it.** Values the assistant assumed and things to check are listed at the top. Every field can be edited: title, dates and times or all day, time zone, repeat rule, location, description and guests. An email address the assistant suggested but that was not in your text is left out, with a note.
4. **Confirm event** shows a summary with everyone who will get an invitation. **Add to Google Calendar** creates the event; **Back to editing** changes nothing.
5. The result links to the event in Google Calendar.

The page follows your system's light or dark setting. The **Dark mode** button in the header switches it, and the app remembers your choice in this browser.

## Tests

Automated tests never call the real Google or Gemini APIs.

```bash
# Backend (needs PostgreSQL; tests use their own <POSTGRES_DB>_test database)
docker compose up -d postgres
cd backend && uv sync && uv run pytest

# Frontend
cd frontend && npm ci && npm test

# Browser tests: sign-in to a created event, with Google and Gemini faked, and dark mode.
# First time only: npx playwright install --no-shell chromium
cd frontend && npm run test:e2e
```

The browser tests start PostgreSQL, a test backend on port 8100 and a production build of the frontend on port 3100, and recreate their own `<POSTGRES_DB>_e2e` database.

An optional live check runs about 20 sample sentences against the real Gemini model and writes `docs/parsing-evaluation.md`. It uses your API key and quota (it pauses between calls to stay under the free tier's per-minute limit):

```bash
cd backend && uv run python -m evals.run_parsing
```

Lint and type checks:

```bash
cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy
cd frontend && npm run lint && npm run typecheck
```

## Known limits

- **Weekly reconnect.** While the Google app is in Testing status, Google ends the calendar access 7 days after consent. The app then shows **Reconnect Google**.
- **Parsing limit.** Each user can create 5 drafts a minute, to stay under the Gemini free tier's limit of 15 requests a minute. The count is kept in memory, so it resets when the backend restarts.
- **Drafts are kept for 7 days.** A draft holds the event's title, description, place and guests. Each sign-in deletes every user's drafts older than 7 days, confirmed or not, and every expired session. If nobody signs in, nothing is deleted. Your typed message itself is never stored.
- **Removing a tester.** Delete their address from `ALLOWED_EMAILS` in `.env`, then run `docker compose up -d backend` (a plain `restart` keeps the old value). Their sessions end on their next request. The app keeps their Google connection until Google expires it, within 7 days while the app is in Testing; they can also remove the app's access in their Google account.
- **Other apps on `localhost` can get your session.** Browsers send cookies to every port of a host. So while you are signed in, any other app you open on `localhost` (another project's dev server, for example) receives this app's session cookie, and could use it to act as you, including adding events and sending invitations. Do not open local apps you do not trust while you use this one, or sign out first. Google allows plain-HTTP sign-in only on `localhost` and `127.0.0.1`, so the app cannot move to a host name of its own.
- **Local only.** The setup assumes `http://localhost:3000`, and the Docker images run development servers. Serving it elsewhere needs production builds, HTTPS (and then HSTS), a new redirect URI and a matching `APP_ORIGIN`.
