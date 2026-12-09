import { DaySheet } from "@/components/DaySheet";
import { primaryAction } from "@/components/buttons";

export function SignedOutHero() {
  return (
    <div className="grid items-start gap-12 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,0.8fr)] lg:gap-16">
      <div>
        <h1 className="text-xl font-semibold tracking-tight sm:text-2xl">
          Turn a sentence into a calendar event
        </h1>
        <p className="mt-6 text-4xl font-extrabold leading-[1.1] tracking-tight [overflow-wrap:anywhere] sm:text-5xl lg:text-6xl">
          <span className="sr-only">Example: </span>
          Lunch with <mark className="marker">sam@example.com</mark>{" "}
          <mark
            className="marker"
            style={{ "--marker-delay": "0.55s" } as React.CSSProperties}
          >
            next Friday at 1pm
          </mark>{" "}
          at{" "}
          <mark
            className="marker"
            style={{ "--marker-delay": "0.85s" } as React.CSSProperties}
          >
            Cafe Nero
          </mark>
        </p>
        <div className="mt-10">
          <a href="/api/auth/login" className={primaryAction}>
            Sign in with Google
          </a>
          <p className="mt-4 max-w-md text-base text-slate">
            Google will ask to let this app add events to your calendar. Nothing
            is added until you confirm it here. Only invited testers can sign
            in.
          </p>
        </div>
      </div>
      <DaySheet />
    </div>
  );
}
