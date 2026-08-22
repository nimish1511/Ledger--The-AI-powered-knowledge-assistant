"use client";

import { X } from "lucide-react";
import { Citation } from "@/lib/api-client";

/**
 * Signature element: citations behave like pulling a card from a library
 * catalog. Clicking a numbered tab [N] in a message slides this drawer in
 * from the right with the source excerpt — rather than a generic tooltip
 * or an inline footnote list.
 */
export function CitationDrawer({ citation, onClose }: { citation: Citation | null; onClose: () => void }) {
  if (!citation) return null;

  return (
    <>
      <div className="fixed inset-0 z-40 bg-ink/10 backdrop-blur-[1px]" onClick={onClose} aria-hidden="true" />
      <aside
        className="fixed right-0 top-0 z-50 h-screen w-full max-w-sm animate-slide-in overflow-y-auto border-l border-ink/10 bg-white p-6 shadow-drawer dark:border-dark-border dark:bg-dark-surface"
        role="dialog"
        aria-label="Source excerpt"
      >
        <div className="mb-6 flex items-start justify-between">
          <p className="ledger-number">SOURCE CARD</p>
          <button onClick={onClose} aria-label="Close source card" className="text-ink-faint hover:text-ink dark:hover:text-paper">
            <X size={18} />
          </button>
        </div>

        <h2 className="font-display text-lg leading-snug text-ink dark:text-paper">{citation.document_title}</h2>

        <div className="mt-4 border-t border-dashed border-ink/15 pt-4 dark:border-dark-border">
          <p className="whitespace-pre-wrap text-sm leading-relaxed text-ink-soft dark:text-ink-faint">
            {citation.snippet}
          </p>
        </div>

        {citation.source_url && (
          <a
            href={citation.source_url}
            target="_blank"
            rel="noopener noreferrer"
            className="mt-6 inline-block text-sm font-medium text-brass hover:underline"
          >
            Open original source →
          </a>
        )}
      </aside>
    </>
  );
}
