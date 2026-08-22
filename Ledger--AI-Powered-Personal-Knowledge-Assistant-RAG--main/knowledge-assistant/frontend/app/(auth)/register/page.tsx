"use client";

import { useState, FormEvent } from "react";
import Link from "next/link";
import { useAuth } from "@/lib/auth-context";
import { ApiError } from "@/lib/api-client";

export default function RegisterPage() {
  const { register } = useAuth();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);

    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }

    setIsSubmitting(true);
    try {
      await register(email, password, fullName || undefined);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Try again.");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-paper px-6 dark:bg-dark-bg">
      <div className="w-full max-w-sm animate-fade-in">
        <div className="mb-10 text-center">
          <p className="ledger-number mb-2 tracking-widest">VOL. I — NEW ENTRY</p>
          <h1 className="font-display text-3xl text-ink dark:text-paper">Start your archive</h1>
          <p className="mt-2 text-sm text-ink-soft dark:text-ink-faint">Connect your notes, mail, and files.</p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="fullName" className="mb-1 block text-xs font-medium uppercase tracking-wide text-ink-faint">
              Name <span className="normal-case text-ink-faint">(optional)</span>
            </label>
            <input
              id="fullName"
              type="text"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="w-full rounded-card border border-ink/15 bg-white px-3 py-2 text-sm text-ink outline-none focus:border-brass dark:border-dark-border dark:bg-dark-surface dark:text-paper"
              placeholder="Ada Lovelace"
            />
          </div>
          <div>
            <label htmlFor="email" className="mb-1 block text-xs font-medium uppercase tracking-wide text-ink-faint">
              Email
            </label>
            <input
              id="email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-card border border-ink/15 bg-white px-3 py-2 text-sm text-ink outline-none focus:border-brass dark:border-dark-border dark:bg-dark-surface dark:text-paper"
              placeholder="you@example.com"
            />
          </div>
          <div>
            <label htmlFor="password" className="mb-1 block text-xs font-medium uppercase tracking-wide text-ink-faint">
              Password
            </label>
            <input
              id="password"
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-card border border-ink/15 bg-white px-3 py-2 text-sm text-ink outline-none focus:border-brass dark:border-dark-border dark:bg-dark-surface dark:text-paper"
              placeholder="At least 8 characters"
            />
          </div>

          {error && (
            <p role="alert" className="rounded-card bg-rust-light px-3 py-2 text-sm text-rust">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={isSubmitting}
            className="w-full rounded-card bg-ink py-2.5 text-sm font-medium text-paper transition-colors hover:bg-ink-soft disabled:opacity-50 dark:bg-brass dark:text-ink dark:hover:bg-brass-dark"
          >
            {isSubmitting ? "Creating account…" : "Create account"}
          </button>
        </form>

        <p className="mt-6 text-center text-sm text-ink-soft dark:text-ink-faint">
          Already have an account?{" "}
          <Link href="/login" className="font-medium text-brass hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
