"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { HeartPulse } from "lucide-react";
import { Button } from "@/components/ui/primitives";
import { getSupabaseClient, isDemoAuthEnabled } from "@/lib/supabase";

export default function LoginPage() {
  const router = useRouter();
  const client = getSupabaseClient();
  const [ready, setReady] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (isDemoAuthEnabled) {
      router.replace("/");
      return;
    }
    if (!client) {
      setReady(true);
      return;
    }
    let mounted = true;
    void client.auth.getSession().then(({ data, error: sessionError }) => {
      if (!mounted) return;
      if (sessionError) setError(sessionError.message);
      if (data.session) router.replace("/");
      else setReady(true);
    });
    return () => {
      mounted = false;
    };
  }, [client, router]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!client) {
      setError("Sign-in is not configured. Add the Supabase project URL and publishable key.");
      return;
    }
    setBusy(true);
    setError("");
    const { error: signInError } = await client.auth.signInWithPassword({ email, password });
    setBusy(false);
    if (signInError) {
      setError(signInError.message);
      return;
    }
    router.replace("/");
  }

  async function handleGoogleSignIn() {
    if (!client) {
      setError("Sign-in is not configured. Add the Supabase project URL and publishable key.");
      return;
    }
    setBusy(true);
    setError("");
    const { error: signInError } = await client.auth.signInWithOAuth({
      provider: "google",
      options: { redirectTo: `${window.location.origin}/login` },
    });
    if (signInError) {
      setBusy(false);
      setError(signInError.message);
    }
  }

  return (
    <main className="auth-page">
      <section className="auth-panel">
        <Link href="/" className="auth-brand">
          <span className="brand-mark">
            <HeartPulse size={19} />
          </span>
          <span>
            <strong>
              pulse<span>.</span>
            </strong>
            <small>PUBLIC HEALTH LOGISTICS</small>
          </span>
        </Link>
        <div className="eyebrow">
          <span className="eyebrow-line" />
          SECURE WORKSPACE
        </div>
        <h1>Sign in to Pulse</h1>
        <p>
          Sign in with Google or use the account provided by your Pulse administrator. Access is
          controlled by your authentication settings.
        </p>
        {!ready && !error && (
          <div className="data-state" role="status">
            Checking your sign-in…
          </div>
        )}
        {!client && (
          <div className="auth-error" role="alert">
            Authentication needs configuration. Add the Supabase project URL and publishable key.
          </div>
        )}
        {error && (
          <div className="auth-error" role="alert">
            {error}
          </div>
        )}
        <Button
          type="button"
          variant="outline"
          disabled={!ready || !client || busy}
          onClick={() => void handleGoogleSignIn()}
        >
          {busy ? "Connecting…" : "Continue with Google"}
        </Button>
        <div className="auth-divider">
          <span>or sign in with email</span>
        </div>
        <form className="auth-form" onSubmit={handleSubmit}>
          <label>
            Email address
            <input
              type="email"
              name="email"
              autoComplete="email"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </label>
          <label>
            Password
            <input
              type="password"
              name="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </label>
          <Button type="submit" disabled={!ready || !client || busy}>
            {busy ? "Signing in…" : "Sign in"}
          </Button>
        </form>
        <div className="auth-help">
          Need access? Contact your administrator to create an account.
        </div>
      </section>
    </main>
  );
}
