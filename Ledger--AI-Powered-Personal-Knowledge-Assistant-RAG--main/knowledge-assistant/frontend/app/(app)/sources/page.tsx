"use client";

import { useEffect, useState } from "react";
import { Mail, HardDrive, BookOpen, RefreshCw, Trash2, Plus } from "lucide-react";
import { api, Source } from "@/lib/api-client";
import clsx from "clsx";

const SOURCE_META: Record<Source["source_type"], { label: string; icon: typeof Mail }> = {
  gmail: { label: "Gmail", icon: Mail },
  google_drive: { label: "Google Drive", icon: HardDrive },
  notion: { label: "Notion", icon: BookOpen },
  pdf_upload: { label: "PDF uploads", icon: BookOpen },
  markdown: { label: "Markdown notes", icon: BookOpen },
  text_file: { label: "Text files", icon: BookOpen },
};

export default function SourcesPage() {
  const [sources, setSources] = useState<Source[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [syncingId, setSyncingId] = useState<string | null>(null);

  async function load() {
    setIsLoading(true);
    try {
      setSources(await api.sources.list());
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function connectGoogle() {
    const { authorization_url } = await api.sources.googleAuthorize();
    window.location.href = authorization_url;
  }

  async function connectNotion() {
    const { authorization_url } = await api.sources.notionAuthorize();
    window.location.href = authorization_url;
  }

  async function handleSync(sourceId: string) {
    setSyncingId(sourceId);
    try {
      await api.ingestion.trigger(sourceId);
      await load();
    } finally {
      setSyncingId(null);
    }
  }

  async function handleDisconnect(sourceId: string) {
    if (!confirm("Disconnect this source? Already-indexed documents will remain searchable.")) return;
    await api.sources.delete(sourceId);
    await load();
  }

  const connectedTypes = new Set(sources.map((s) => s.source_type));

  return (
    <div className="h-full overflow-y-auto px-8 py-8">
      <div className="mx-auto max-w-3xl">
        <p className="ledger-number mb-2 tracking-widest">REGISTRY</p>
        <h1 className="font-display text-3xl text-ink dark:text-paper">Connected sources</h1>
        <p className="mt-2 text-sm text-ink-soft dark:text-ink-faint">
          Every source you connect is indexed and kept in sync automatically every six hours.
        </p>

        {/* Connect new source */}
        {!connectedTypes.has("gmail") || !connectedTypes.has("notion") ? (
          <div className="mt-8 flex flex-wrap gap-3">
            {!connectedTypes.has("gmail") && (
              <button
                onClick={connectGoogle}
                className="flex items-center gap-2 rounded-card border border-ink/15 bg-white px-4 py-2.5 text-sm font-medium text-ink hover:border-brass dark:border-dark-border dark:bg-dark-surface dark:text-paper"
              >
                <Plus size={14} /> Connect Google (Gmail + Drive)
              </button>
            )}
            {!connectedTypes.has("notion") && (
              <button
                onClick={connectNotion}
                className="flex items-center gap-2 rounded-card border border-ink/15 bg-white px-4 py-2.5 text-sm font-medium text-ink hover:border-brass dark:border-dark-border dark:bg-dark-surface dark:text-paper"
              >
                <Plus size={14} /> Connect Notion
              </button>
            )}
          </div>
        ) : null}

        {/* Source list */}
        <div className="mt-8 divide-y divide-ink/10 border-t border-ink/10 dark:divide-dark-border dark:border-dark-border">
          {isLoading && <p className="py-6 font-mono text-sm text-ink-faint">Loading…</p>}
          {!isLoading && sources.length === 0 && (
            <p className="py-6 text-sm text-ink-faint">
              No sources connected yet. Connect Google or Notion above, or upload files from the Documents page.
            </p>
          )}
          {sources.map((source) => {
            const meta = SOURCE_META[source.source_type];
            const Icon = meta.icon;
            return (
              <div key={source.id} className="flex items-center justify-between py-4">
                <div className="flex items-center gap-3">
                  <div className="flex h-9 w-9 items-center justify-center rounded-card bg-ink/5 text-ink-soft dark:bg-white/5 dark:text-ink-faint">
                    <Icon size={16} />
                  </div>
                  <div>
                    <p className="text-sm font-medium text-ink dark:text-paper">{meta.label}</p>
                    <p className="text-xs text-ink-faint">{source.display_name}</p>
                  </div>
                </div>

                <div className="flex items-center gap-4">
                  <span
                    className={clsx(
                      "font-mono text-xs",
                      source.last_synced_at ? "text-teal" : "text-ink-faint"
                    )}
                  >
                    {source.last_synced_at ? `Synced ${new Date(source.last_synced_at).toLocaleString()}` : "Not yet synced"}
                  </span>
                  <button
                    onClick={() => handleSync(source.id)}
                    disabled={syncingId === source.id}
                    aria-label="Sync now"
                    className="text-ink-faint hover:text-brass disabled:animate-spin"
                  >
                    <RefreshCw size={15} />
                  </button>
                  <button
                    onClick={() => handleDisconnect(source.id)}
                    aria-label="Disconnect source"
                    className="text-ink-faint hover:text-rust"
                  >
                    <Trash2 size={15} />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
