import { useState, type FormEvent, type ReactElement } from "react";

import { login } from "../api";

/**
 * Unauthenticated sign-in.
 *
 * One card, centered, with no page scroll. The mark is the supplied
 * SmartDocs image. Credentials still go through the existing login call.
 * Nothing here decides a role or a validation result.
 */
export function LoginPage({
  onSuccess,
  checking = false,
}: {
  onSuccess?: () => void;
  checking?: boolean;
}): ReactElement {
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [passwordVisible, setPasswordVisible] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setSubmitting(true);
    setError("");
    try {
      await login(String(data.get("email")), String(data.get("password")));
      onSuccess?.();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Sign-in failed.");
      setSubmitting(false);
    }
  }

  return (
    <main className="sign-in-canvas">
      <div className="sign-in-card">
        <header className="sign-in-brand">
          <h1 className="sign-in-logo-title">
            <img className="sign-in-logo" src="/smartdocs-logo.png" alt="SmartDocs" />
          </h1>
          <p className="sign-in-lead">Sign in to your account to continue</p>
        </header>
        {checking ? (
          <p className="sign-in-status">Checking the session.</p>
        ) : (
          <form className="sign-in-form" onSubmit={(event) => void onSubmit(event)}>
            <label className="sign-in-field">
              Email
              <input
                className="sign-in-input"
                name="email"
                type="email"
                placeholder="you@example.com"
                autoComplete="username"
                autoCapitalize="none"
                autoCorrect="off"
                spellCheck={false}
                inputMode="email"
                required
                disabled={submitting}
              />
            </label>
            <label className="sign-in-field">
              Password
              <span className="sign-in-password">
                <input
                  className="sign-in-input"
                  name="password"
                  type={passwordVisible ? "text" : "password"}
                  autoComplete="current-password"
                  required
                  disabled={submitting}
                />
                <button
                  className="sign-in-reveal"
                  type="button"
                  aria-pressed={passwordVisible}
                  aria-label={passwordVisible ? "Hide password" : "Show password"}
                  disabled={submitting}
                  onClick={() => setPasswordVisible((visible) => !visible)}
                >
                  <EyeIcon hidden={passwordVisible} />
                </button>
              </span>
            </label>
            {error ? (
              <p className="sign-in-error" role="alert">
                {error}
              </p>
            ) : null}
            <button className="sign-in-submit" type="submit" disabled={submitting}>
              {submitting ? "Signing in" : "Sign in"}
            </button>
          </form>
        )}
      </div>
    </main>
  );
}

function EyeIcon({ hidden }: { hidden: boolean }): ReactElement {
  if (hidden) {
    return (
      <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <path
          d="M4 4l16 16M9.9 9.9A3 3 0 0 0 12 15a3 3 0 0 0 2.1-.9M6.1 6.7C4.2 8.1 2.8 10 2.5 12c.7 4.2 4.6 7 9.5 7 1.6 0 3.1-.4 4.4-1M10.2 5.2A10 10 0 0 1 12 5c4.9 0 8.8 2.8 9.5 7a11 11 0 0 1-2.1 3.8"
          stroke="currentColor"
          strokeWidth="1.6"
          strokeLinecap="round"
        />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M2.5 12S6 5 12 5s9.5 7 9.5 7-3.5 7-9.5 7S2.5 12 2.5 12Z"
        stroke="currentColor"
        strokeWidth="1.6"
      />
      <circle cx="12" cy="12" r="3" stroke="currentColor" strokeWidth="1.6" />
    </svg>
  );
}
