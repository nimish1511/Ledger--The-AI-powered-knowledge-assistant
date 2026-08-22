"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { MessageSquare, Database, FileText, BarChart3, LogOut, Plus } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { api, Conversation } from "@/lib/api-client";
import clsx from "clsx";

const navItems = [
  { href: "/chat", label: "Chat", icon: MessageSquare },
  { href: "/sources", label: "Sources", icon: Database },
  { href: "/documents", label: "Documents", icon: FileText },
  { href: "/analytics", label: "Analytics", icon: BarChart3 },
];

export function Sidebar() {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuth();
  const [conversations, setConversations] = useState<Conversation[]>([]);

  useEffect(() => {
    api.chat.history().then(setConversations).catch(() => {});
  }, [pathname]);

  return (
    <aside className="flex h-screen w-64 shrink-0 flex-col border-r border-ink/10 bg-paper-dim dark:border-dark-border dark:bg-dark-surface">
      <div className="border-b border-ink/10 px-5 py-5 dark:border-dark-border">
        <p className="ledger-number tracking-widest">VOL. I</p>
        <h1 className="font-display text-xl text-ink dark:text-paper">Ledger</h1>
      </div>

      <nav className="space-y-1 px-3 py-4">
        {navItems.map(({ href, label, icon: Icon }) => {
          const active = pathname.startsWith(href);
          return (
            <Link
              key={href}
              href={href}
              className={clsx(
                "flex items-center gap-2.5 rounded-card px-3 py-2 text-sm transition-colors",
                active
                  ? "bg-ink text-paper dark:bg-brass dark:text-ink"
                  : "text-ink-soft hover:bg-ink/5 dark:text-ink-faint dark:hover:bg-white/5"
              )}
            >
              <Icon size={16} strokeWidth={1.75} />
              {label}
            </Link>
          );
        })}
      </nav>

      <div className="flex items-center justify-between px-5 py-2">
        <p className="text-xs font-medium uppercase tracking-wide text-ink-faint">Recent</p>
        <Link href="/chat" className="text-ink-faint hover:text-brass" aria-label="Start new conversation">
          <Plus size={14} />
        </Link>
      </div>

      <div className="flex-1 overflow-y-auto px-3">
        {conversations.length === 0 && <p className="px-2 py-2 text-xs text-ink-faint">No conversations yet.</p>}
        {conversations.map((c) => (
          <Link
            key={c.id}
            href={`/chat/${c.id}`}
            className={clsx(
              "block truncate rounded-card px-3 py-1.5 text-sm transition-colors",
              pathname === `/chat/${c.id}`
                ? "bg-ink/8 text-ink dark:bg-white/10 dark:text-paper"
                : "text-ink-soft hover:bg-ink/5 dark:text-ink-faint dark:hover:bg-white/5"
            )}
          >
            {c.title}
          </Link>
        ))}
      </div>

      <div className="border-t border-ink/10 px-5 py-4 dark:border-dark-border">
        <p className="truncate text-sm text-ink dark:text-paper">{user?.full_name || user?.email}</p>
        <button
          onClick={() => logout()}
          className="mt-1 flex items-center gap-1.5 text-xs text-ink-faint hover:text-rust"
        >
          <LogOut size={12} /> Sign out
        </button>
      </div>
    </aside>
  );
}
