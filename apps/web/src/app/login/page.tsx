"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { isSupabaseConfigured, createClient } from "@/lib/supabase/client";
import { Button } from "@/components/ui/button";

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setMessage("");
    try {
      const supabase = createClient();
      const result = mode === "signin"
        ? await supabase.auth.signInWithPassword({ email, password })
        : await supabase.auth.signUp({ email, password, options: { emailRedirectTo: `${window.location.origin}/auth/confirm` } });
      if (result.error) throw result.error;
      if (mode === "signup" && !result.data.session) {
        setMessage("Check your email to confirm your account, then sign in.");
      } else {
        router.replace("/"); router.refresh();
      }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "We could not complete sign-in.");
    } finally { setBusy(false); }
  }

  return <main className="auth-shell"><section className="auth-card"><Link className="brand" href="/"><span className="brand-mark">D</span><span className="brand-copy"><strong>DataInsight</strong><small>BUSINESS INTELLIGENCE</small></span></Link><div className="section-kicker">PERSISTENT WORKSPACE</div><h1>{mode === "signin" ? "Welcome back" : "Create your account"}</h1><p>Save your datasets and analysis history in your private workspace.</p>{!isSupabaseConfigured() && <div className="error-banner">Supabase is not configured. Add the public project URL and publishable key to the web environment.</div>}<form onSubmit={submit}><label>Email<input type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} /></label><label>Password<input type="password" autoComplete={mode === "signin" ? "current-password" : "new-password"} minLength={8} required value={password} onChange={(event) => setPassword(event.target.value)} /></label><Button className="primary-button" disabled={busy || !isSupabaseConfigured()}>{busy ? "Please wait…" : mode === "signin" ? "Sign in" : "Create account"}</Button></form>{message && <p className="auth-message" role="status">{message}</p>}<button className="auth-switch" type="button" onClick={() => { setMode(mode === "signin" ? "signup" : "signin"); setMessage(""); }}>{mode === "signin" ? "New to DataInsight? Create an account" : "Already have an account? Sign in"}</button><Link className="auth-back" href="/">Return to workspace</Link></section></main>;
}


