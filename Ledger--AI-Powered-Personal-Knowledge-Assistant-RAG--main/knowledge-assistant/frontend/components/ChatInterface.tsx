"use client";

import { useState, useRef, useEffect, FormEvent } from "react";
import { useRouter } from "next/navigation";
import { Send } from "lucide-react";
import { api, Message, Citation } from "@/lib/api-client";
import { ChatMessageBubble } from "./ChatMessageBubble";
import { CitationDrawer } from "./CitationDrawer";

export function ChatInterface({ conversationId }: { conversationId?: string }) {
  const router = useRouter();
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [isLoadingHistory, setIsLoadingHistory] = useState(!!conversationId);
  const [activeCitation, setActiveCitation] = useState<Citation | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!conversationId) {
      setMessages([]);
      return;
    }
    setIsLoadingHistory(true);
    api.chat
      .getConversation(conversationId)
      .then((conv) => setMessages(conv.messages))
      .finally(() => setIsLoadingHistory(false));
  }, [conversationId]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const text = input.trim();
    if (!text || isSending) return;

    const optimisticUserMessage: Message = {
      id: `pending-${Date.now()}`,
      role: "user",
      content: text,
      citations: [],
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticUserMessage]);
    setInput("");
    setIsSending(true);

    try {
      const response = await api.chat.send(text, conversationId);
      const assistantMessage: Message = {
        id: response.message_id,
        role: "assistant",
        content: response.content,
        citations: response.citations,
        created_at: new Date().toISOString(),
      };
      setMessages((prev) => [...prev, assistantMessage]);

      if (!conversationId) {
        router.push(`/chat/${response.conversation_id}`);
      }
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          id: `error-${Date.now()}`,
          role: "assistant",
          content: "Something went wrong reaching your archive. Please try again.",
          citations: [],
          created_at: new Date().toISOString(),
        },
      ]);
    } finally {
      setIsSending(false);
    }
  }

  return (
    <div className="flex h-full flex-col">
      <div ref={scrollRef} className="flex-1 overflow-y-auto px-8 py-8">
        {isLoadingHistory ? (
          <p className="font-mono text-sm text-ink-faint">Loading conversation…</p>
        ) : messages.length === 0 ? (
          <EmptyState />
        ) : (
          <div className="mx-auto flex max-w-3xl flex-col gap-6">
            {messages.map((m) => (
              <ChatMessageBubble key={m.id} message={m} onCiteClick={setActiveCitation} />
            ))}
            {isSending && <p className="font-mono text-xs text-ink-faint">Searching your archive…</p>}
          </div>
        )}
      </div>

      <form onSubmit={handleSubmit} className="border-t border-ink/10 px-8 py-5 dark:border-dark-border">
        <div className="mx-auto flex max-w-3xl items-center gap-3">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask something about your notes, mail, or files…"
            className="flex-1 rounded-card border border-ink/15 bg-white px-4 py-2.5 text-sm text-ink outline-none focus:border-brass dark:border-dark-border dark:bg-dark-surface dark:text-paper"
          />
          <button
            type="submit"
            disabled={isSending || !input.trim()}
            aria-label="Send message"
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-card bg-ink text-paper transition-colors hover:bg-ink-soft disabled:opacity-40 dark:bg-brass dark:text-ink"
          >
            <Send size={16} />
          </button>
        </div>
      </form>

      <CitationDrawer citation={activeCitation} onClose={() => setActiveCitation(null)} />
    </div>
  );
}

function EmptyState() {
  return (
    <div className="mx-auto flex h-full max-w-md flex-col items-center justify-center text-center">
      <p className="ledger-number mb-3 tracking-widest">ENTRY 01</p>
      <h2 className="font-display text-2xl text-ink dark:text-paper">What are you looking for?</h2>
      <p className="mt-2 text-sm text-ink-soft dark:text-ink-faint">
        Ask a question and Ledger will search your connected notes, mail, and files for grounded answers with
        citations.
      </p>
    </div>
  );
}
