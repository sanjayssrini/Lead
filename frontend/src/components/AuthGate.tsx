import React, { useState } from "react";
import { Lock, Mail, Sparkles } from "lucide-react";
import {
  sendResetEmail,
  signInWithEmail,
  signInWithGoogle,
  signUpWithEmail,
} from "../firebase";

function friendlyAuthError(err: unknown): string {
  const raw = String((err as { code?: string; message?: string })?.code || err || "");
  if (raw.includes("auth/unauthorized-domain")) {
    return "Google Sign-In needs this website domain added in Firebase Console → Authentication → Settings → Authorized domains. You can also sign in immediately with Email & Password below!";
  }
  if (raw.includes("auth/popup-closed-by-user")) {
    return "Sign-in window was closed. Tap Continue with Google to try again.";
  }
  if (raw.includes("auth/invalid-credential") || raw.includes("auth/wrong-password") || raw.includes("auth/user-not-found")) {
    return "That email or password didn't match. Check them or tap Create Account below.";
  }
  if (raw.includes("auth/email-already-in-use")) {
    return "An account with that email already exists—switch to Sign In above!";
  }
  if (raw.includes("auth/weak-password")) {
    return "Please choose a password with at least 6 characters.";
  }
  if (raw.includes("auth/invalid-email")) {
    return "Please enter a valid email address.";
  }
  return `Sign-in hiccup: ${(err as { message?: string })?.message || raw}`;
}

export const AuthGate: React.FC = () => {
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const handleGoogle = async () => {
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      await signInWithGoogle();
    } catch (err) {
      setError(friendlyAuthError(err));
    } finally {
      setBusy(false);
    }
  };

  const handleEmailSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      if (mode === "signin") {
        await signInWithEmail(email, password);
      } else {
        await signUpWithEmail(email, password);
      }
    } catch (err) {
      setError(friendlyAuthError(err));
    } finally {
      setBusy(false);
    }
  };

  const handleReset = async () => {
    setError(null);
    setNotice(null);
    if (!email.trim()) {
      setError("Type your email above first, then click Forgot password.");
      return;
    }
    setBusy(true);
    try {
      await sendResetEmail(email);
      setNotice("Sent a password reset link to your inbox!");
    } catch (err) {
      setError(friendlyAuthError(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      style={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: 20,
        background: "var(--bg-canvas)",
      }}
    >
      <div
        className="welcome-card"
        style={{
          maxWidth: 430,
          width: "100%",
          padding: "34px 30px",
          gap: 16,
          alignItems: "stretch",
          textAlign: "left",
        }}
      >
        <div style={{ textAlign: "center" }}>
          <div className="brand-title" style={{ justifyContent: "center", fontSize: 26 }}>
            StrideDesk <span className="brand-dot" />
          </div>
          <h1 style={{ fontFamily: "var(--font-serif)", fontSize: 22, margin: "10px 0 6px" }}>
            {mode === "signin" ? "Welcome back!" : "Create your workspace"}
          </h1>
          <p style={{ margin: 0, fontSize: 13.5, color: "var(--ink-secondary)" }}>
            Sign in so your customers, notes, DMs, and calendar stay safely saved across every device.
          </p>
        </div>

        <button
          type="button"
          className="btn btn-lg"
          style={{
            width: "100%",
            justifyContent: "center",
            background: "#fff",
            borderColor: "var(--border-strong)",
            fontWeight: 700,
          }}
          disabled={busy}
          onClick={handleGoogle}
        >
          <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
            <path
              fill="#EA4335"
              d="M12 5c1.6 0 3.1.6 4.2 1.7l3.1-3.1C17.4 1.8 14.9 1 12 1 7.4 1 3.5 3.6 1.6 7.4l3.7 2.8C6.2 7.2 8.9 5 12 5z"
            />
            <path
              fill="#4285F4"
              d="M23.5 12.3c0-.8-.1-1.6-.2-2.3H12v4.5h6.5c-.3 1.5-1.1 2.8-2.4 3.6l3.7 2.9c2.2-2 3.7-5 3.7-8.7z"
            />
            <path
              fill="#FBBC05"
              d="M5.3 14.8c-.2-.8-.4-1.8-.4-2.8s.2-2 .4-2.8L1.6 6.4C.6 8.1 0 10 0 12s.6 3.9 1.6 5.6l3.7-2.8z"
            />
            <path
              fill="#34A853"
              d="M12 23c3.2 0 6-1.1 8-2.9l-3.7-2.9c-1.1.7-2.5 1.2-4.3 1.2-3.1 0-5.8-2.1-6.7-5l-3.7 2.8C3.5 20.4 7.4 23 12 23z"
            />
          </svg>
          Continue with Google
        </button>

        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 10,
            color: "var(--ink-muted)",
            fontSize: 12,
            fontWeight: 600,
          }}
        >
          <span style={{ flex: 1, height: 1, background: "var(--border)" }} />
          or with email
          <span style={{ flex: 1, height: 1, background: "var(--border)" }} />
        </div>

        <form onSubmit={handleEmailSubmit} style={{ display: "flex", flexDirection: "column", gap: 11 }}>
          <div className="field">
            <label style={{ display: "flex", alignItems: "center", gap: 5 }}>
              <Mail size={13} /> Email
            </label>
            <input
              type="email"
              required
              autoComplete="email"
              placeholder="maya@yourshop.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>

          <div className="field">
            <label style={{ display: "flex", alignItems: "center", gap: 5 }}>
              <Lock size={13} /> Password
            </label>
            <input
              type="password"
              required
              minLength={6}
              autoComplete={mode === "signin" ? "current-password" : "new-password"}
              placeholder="At least 6 characters"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>

          {error && (
            <div
              style={{
                padding: "9px 12px",
                borderRadius: 10,
                background: "#FEF2F2",
                color: "#B91C1C",
                fontSize: 12.5,
                fontWeight: 600,
              }}
            >
              {error}
            </div>
          )}

          {notice && (
            <div
              style={{
                padding: "9px 12px",
                borderRadius: 10,
                background: "var(--status-success-bg)",
                color: "var(--status-success)",
                fontSize: 12.5,
                fontWeight: 600,
              }}
            >
              {notice}
            </div>
          )}

          <button type="submit" className="btn btn-primary btn-lg" disabled={busy}>
            <Sparkles size={15} />
            {busy
              ? "Please wait..."
              : mode === "signin"
              ? "Sign In"
              : "Create Account & Start"}
          </button>
        </form>

        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            fontSize: 12.5,
            color: "var(--ink-secondary)",
          }}
        >
          <button
            type="button"
            style={{ border: "none", background: "none", cursor: "pointer", textDecoration: "underline", color: "inherit", padding: 0 }}
            onClick={() => {
              setMode(mode === "signin" ? "signup" : "signin");
              setError(null);
              setNotice(null);
            }}
          >
            {mode === "signin" ? "New here? Create an account" : "Already have an account? Sign in"}
          </button>

          {mode === "signin" && (
            <button
              type="button"
              style={{ border: "none", background: "none", cursor: "pointer", textDecoration: "underline", color: "inherit", padding: 0 }}
              onClick={handleReset}
            >
              Forgot password?
            </button>
          )}
        </div>
      </div>
    </div>
  );
};
