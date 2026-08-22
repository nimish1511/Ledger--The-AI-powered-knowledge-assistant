"use client";

import { useState, FormEvent } from "react";
import Link from "next/link";
import { useAuth } from "@/lib/auth-context";
import { ApiError } from "@/lib/api-client";

export default function LoginPage() {
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setIsSubmitting(true);
    try {
      await login(email, password);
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
          <p className="ledger-number mb-2 tracking-widest">VOL. I — ACCESS</p>
          <h1 className="font-display text-3xl text-ink dark:text-paper">Ledger</h1>
          <p className="mt-2 text-sm text-ink-soft dark:text-ink-faint">Sign in to your personal archive.</p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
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
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-card border border-ink/15 bg-white px-3 py-2 text-sm text-ink outline-none focus:border-brass dark:border-dark-border dark:bg-dark-surface dark:text-paper"
              placeholder="••••••••"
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
            {isSubmitting ? "Signing in…" : "Sign in"}
          </button>
        </form>

        <p className="mt-6 text-center text-sm text-ink-soft dark:text-ink-faint">
          New here?{" "}
          <Link href="/register" className="font-medium text-brass hover:underline">
            Create an account
          </Link>
        </p>
      </div>
    </div>
  );
}
