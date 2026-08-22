"use client";

import { useEffect, useState } from "react";
import { api, AnalyticsSummary } from "@/lib/api-client";

function StatCard({ label, value, accent }: { label: string; value: number | string; accent?: "teal" | "rust" }) {
  return (
    <div className="rounded-card border border-ink/10 bg-white p-5 dark:border-dark-border dark:bg-dark-surface">
      <p className="text-xs font-medium uppercase tracking-wide text-ink-faint">{label}</p>
      <p
        className={
          "mt-2 font-display text-3xl " +
          (accent === "teal" ? "text-teal" : accent === "rust" ? "text-rust" : "text-ink dark:text-paper")
        }
      >
        {value}
      </p>
    </div>
  );
}

export default function AnalyticsPage() {
  const [data, setData] = useState<AnalyticsSummary | null>(null);

  useEffect(() => {
    api.analytics.get().then(setData);
  }, []);

  const feedbackTotal = data ? data.feedback_up + data.feedback_down : 0;
  const feedbackRatio = feedbackTotal > 0 && data ? Math.round((data.feedback_up / feedbackTotal) * 100) : null;

  return (
    <div className="h-full overflow-y-auto px-8 py-8">
      <div className="mx-auto max-w-3xl">
        <p className="ledger-number mb-2 tracking-widest">LEDGER SUMMARY</p>
        <h1 className="font-display text-3xl text-ink dark:text-paper">Analytics</h1>
        <p className="mt-2 text-sm text-ink-soft dark:text-ink-faint">
          How your archive is growing and how well answers are landing.
        </p>

        {!data ? (
          <p className="mt-8 font-mono text-sm text-ink-faint">Loading…</p>
        ) : (
          <>
            <div className="mt-8 grid grid-cols-2 gap-4 sm:grid-cols-3">
              <StatCard label="Documents" value={data.documents_total} />
              <StatCard label="Indexed" value={data.documents_indexed} accent="teal" />
              <StatCard label="Conversations" value={data.conversations_total} />
              <StatCard label="Answers given" value={data.assistant_messages_total} />
              <StatCard label="Helpful votes" value={data.feedback_up} accent="teal" />
              <StatCard label="Unhelpful votes" value={data.feedback_down} accent="rust" />
            </div>

            {feedbackRatio !== null && (
              <div className="mt-8 rounded-card border border-ink/10 bg-white p-5 dark:border-dark-border dark:bg-dark-surface">
                <p className="text-xs font-medium uppercase tracking-wide text-ink-faint">Answer quality</p>
                <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-rust-light">
                  <div className="h-full bg-teal" style={{ width: `${feedbackRatio}%` }} />
                </div>
                <p className="mt-2 font-mono text-xs text-ink-faint">
                  {feedbackRatio}% of rated answers were marked helpful ({feedbackTotal} total votes)
                </p>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
