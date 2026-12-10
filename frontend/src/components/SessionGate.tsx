"use client";

import { useCallback, useEffect, useState } from "react";

import { Notice } from "@/components/Notice";
import { Shell } from "@/components/Shell";
import { SignedInHome } from "@/components/SignedInHome";
import { SignedOutHero } from "@/components/SignedOutHero";
import { quietAction } from "@/components/buttons";
import {
  authErrorMessage,
  loadSession,
  signOut,
  signOutEverywhere,
  type Session,
} from "@/lib/session";

type View =
  { kind: "loading" } | { kind: "error" } | { kind: "ready"; session: Session };

// Decides what to show from what the backend says about the user.
export function SessionGate() {
  const [view, setView] = useState<View>({ kind: "loading" });
  const [authError, setAuthError] = useState<string | null>(null);
  const [signOutFailed, setSignOutFailed] = useState(false);
  const [everywhereFailed, setEverywhereFailed] = useState(false);
  const [signedOutEverywhere, setSignedOutEverywhere] = useState(false);

  const load = useCallback(async () => {
    try {
      setView({ kind: "ready", session: await loadSession() });
    } catch {
      setView({ kind: "error" });
    }
  }, []);

  useEffect(() => {
    // A failed sign-in comes back as /?auth_error=<reason>. Show it once, then clean the address.
    const reason = new URLSearchParams(window.location.search).get(
      "auth_error",
    );
    if (reason !== null) {
      window.history.replaceState(null, "", window.location.pathname);
    }
    void (async () => {
      if (reason !== null) setAuthError(authErrorMessage(reason));
      await load();
    })();
  }, [load]);

  async function handleSignOut() {
    setSignOutFailed(false);
    try {
      await signOut();
      setView({ kind: "ready", session: { status: "signed-out" } });
    } catch {
      setSignOutFailed(true);
    }
  }

  async function handleSignOutEverywhere() {
    setEverywhereFailed(false);
    try {
      const outcome = await signOutEverywhere();
      setSignedOutEverywhere(outcome === "everywhere");
      setView({ kind: "ready", session: { status: "signed-out" } });
    } catch {
      setEverywhereFailed(true);
    }
  }

  async function retry() {
    setView({ kind: "loading" });
    await load();
  }

  const session = view.kind === "ready" ? view.session : null;
  const account =
    session?.status === "signed-in" ? (
      <div className="flex min-w-0 items-center gap-4">
        {/* The everyday action is the button; ending every browser's session is the rarer
            one, so it sits under the address as text, adding no width to the header. */}
        {/* gap-1.5: room for the 3px focus ring and its 3px offset below the address. */}
        <div className="flex min-w-0 flex-col items-start gap-1.5">
          <span className="max-w-full truncate text-base text-slate">
            {session.email}
          </span>
          <button
            type="button"
            onClick={handleSignOutEverywhere}
            className="rounded-sm text-sm font-semibold underline underline-offset-2 hover:text-slate"
          >
            Sign out everywhere
          </button>
        </div>
        <button type="button" onClick={handleSignOut} className={quietAction}>
          Sign out
        </button>
      </div>
    ) : undefined;

  return (
    <Shell account={account} busy={view.kind === "loading"}>
      {authError !== null && <Notice>{authError}</Notice>}
      {signOutFailed && <Notice>Couldn&apos;t sign out. Try again.</Notice>}
      {everywhereFailed && (
        <Notice>Couldn&apos;t sign out everywhere. Try again.</Notice>
      )}
      {signedOutEverywhere && session?.status === "signed-out" && (
        <p role="status" className="mb-8 text-base text-slate">
          You&apos;re signed out in every browser.
        </p>
      )}
      {view.kind === "loading" && (
        <p role="status" className="text-lg text-slate">
          Checking your session…
        </p>
      )}
      {view.kind === "error" && (
        <>
          <Notice>
            Can&apos;t reach the server. Check that the app is running, then try
            again.
          </Notice>
          <button type="button" onClick={retry} className={quietAction}>
            Try again
          </button>
        </>
      )}
      {session?.status === "signed-out" && <SignedOutHero />}
      {session?.status === "signed-in" && (
        <SignedInHome
          googleConnected={session.googleConnected}
          onSignedOut={() =>
            setView({ kind: "ready", session: { status: "signed-out" } })
          }
        />
      )}
    </Shell>
  );
}
