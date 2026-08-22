"use client";

import { useState, Fragment } from "react";
import { ThumbsUp, ThumbsDown } from "lucide-react";
import clsx from "clsx";
import { Message, Citation, api } from "@/lib/api-client";

/** Splits assistant text on [N] markers and renders each as a clickable ledger tab. */
function renderContentWithCitations(content: string, citations: Citation[], onCiteClick: (c: Citation) => void) {
  const parts = content.split(/(\[\d+\])/g);
  return parts.map((part, i) => {
    const match = part.match(/^\[(\d+)\]$/);
    if (!match) return <Fragment key={i}>{part}</Fragment>;

    const index = parseInt(match[1], 10) - 1;
    const citation = citations[index];
    if (!citation) return <Fragment key={i}>{part}</Fragment>;

    return (
      <button
        key={i}
        onClick={() => onCiteClick(citation)}
        className="mx-0.5 inline-flex h-4 min-w-4 items-center justify-center rounded-sm bg-brass/15 px-1 font-mono text-[10px] font-medium text-brass-dark align-super hover:bg-brass/30 dark:bg-brass/20 dark:text-brass-light"
        aria-label={`View source: ${citation.document_title}`}
      >
        {match[1]}
      </button>
    );
  });
}

export function ChatMessageBubble({
  message,
  onCiteClick,
}: {
  message: Message;
  onCiteClick: (c: Citation) => void;
}) {
  const [feedback, setFeedback] = useState<"up" | "down" | null>(null);
  const isUser = message.role === "user";

  async function handleFeedback(rating: "up" | "down") {
    if (feedback) return; // one submission per message, matches backend unique constraint
    setFeedback(rating);
    try {
      await api.feedback.submit(message.id, rating);
    } catch {
      setFeedback(null);
    }
  }

  return (
    <div className={clsx("flex", isUser ? "justify-end" : "justify-start")}>
      <div className={clsx("max-w-2xl", isUser ? "ml-12" : "mr-12")}>
        <div
          className={clsx(
            "rounded-card px-4 py-3 text-[15px] leading-relaxed",
            isUser
              ? "bg-ink text-paper dark:bg-brass dark:text-ink"
              : "border border-ink/10 bg-white text-ink dark:border-dark-border dark:bg-dark-surface dark:text-paper"
          )}
        >
          {isUser ? message.content : renderContentWithCitations(message.content, message.citations, onCiteClick)}
        </div>

        {!isUser && (
          <div className="mt-1.5 flex items-center gap-3 px-1">
            <button
              onClick={() => handleFeedback("up")}
              disabled={!!feedback}
              aria-label="Good answer"
              className={clsx(
                "text-ink-faint hover:text-teal disabled:cursor-default",
                feedback === "up" && "text-teal"
              )}
            >
              <ThumbsUp size={13} />
            </button>
            <button
              onClick={() => handleFeedback("down")}
              disabled={!!feedback}
              aria-label="Poor answer"
              className={clsx(
                "text-ink-faint hover:text-rust disabled:cursor-default",
                feedback === "down" && "text-rust"
              )}
            >
              <ThumbsDown size={13} />
            </button>
            {message.citations.length > 0 && (
              <span className="font-mono text-[11px] text-ink-faint">
                {message.citations.length} source{message.citations.length !== 1 ? "s" : ""}
              </span>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
