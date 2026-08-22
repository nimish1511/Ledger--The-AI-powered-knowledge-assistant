"use client";

import { useEffect, useState } from "react";
import { FileText, Trash2, CheckCircle2, Clock } from "lucide-react";
import { api, DocumentListItem } from "@/lib/api-client";
import { UploadDropzone } from "@/components/UploadDropzone";
import clsx from "clsx";

export default function DocumentsPage() {
  const [documents, setDocuments] = useState<DocumentListItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [uploadingCount, setUploadingCount] = useState(0);

  async function load() {
    setIsLoading(true);
    try {
      setDocuments(await api.documents.list());
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function handleUpload(files: File[]) {
    setUploadingCount((c) => c + files.length);
    try {
      await Promise.all(files.map((f) => api.documents.upload(f)));
      await load();
      // indexing continues in the background on the server; poll once after a
      // short delay so newly-indexed status shows up without a manual refresh
      setTimeout(load, 4000);
    } finally {
      setUploadingCount((c) => Math.max(0, c - files.length));
    }
  }

  async function handleDelete(id: string) {
    if (!confirm("Remove this document from your archive?")) return;
    await api.documents.delete(id);
    setDocuments((prev) => prev.filter((d) => d.id !== id));
  }

  return (
    <div className="h-full overflow-y-auto px-8 py-8">
      <div className="mx-auto max-w-3xl">
        <p className="ledger-number mb-2 tracking-widest">STACKS</p>
        <h1 className="font-display text-3xl text-ink dark:text-paper">Documents</h1>
        <p className="mt-2 text-sm text-ink-soft dark:text-ink-faint">
          Upload files directly, or connect a source on the Sources page for automatic ingestion.
        </p>

        <div className="mt-8">
          <UploadDropzone onUpload={handleUpload} />
          {uploadingCount > 0 && (
            <p className="mt-2 font-mono text-xs text-brass">
              Indexing {uploadingCount} file{uploadingCount !== 1 ? "s" : ""}…
            </p>
          )}
        </div>

        <div className="mt-8 divide-y divide-ink/10 border-t border-ink/10 dark:divide-dark-border dark:border-dark-border">
          {isLoading && <p className="py-6 font-mono text-sm text-ink-faint">Loading…</p>}
          {!isLoading && documents.length === 0 && (
            <p className="py-6 text-sm text-ink-faint">No documents yet. Upload one above to get started.</p>
          )}
          {documents.map((doc) => (
            <div key={doc.id} className="flex items-center justify-between py-3.5">
              <div className="flex items-center gap-3">
                <FileText size={16} className="text-ink-faint" />
                <div>
                  <p className="text-sm text-ink dark:text-paper">{doc.title}</p>
                  <p className="font-mono text-xs text-ink-faint">{new Date(doc.created_at).toLocaleDateString()}</p>
                </div>
              </div>

              <div className="flex items-center gap-4">
                <span
                  className={clsx(
                    "flex items-center gap-1 font-mono text-xs",
                    doc.is_indexed ? "text-teal" : "text-brass"
                  )}
                >
                  {doc.is_indexed ? <CheckCircle2 size={12} /> : <Clock size={12} />}
                  {doc.is_indexed ? "Indexed" : "Processing"}
                </span>
                <button
                  onClick={() => handleDelete(doc.id)}
                  aria-label="Remove document"
                  className="text-ink-faint hover:text-rust"
                >
                  <Trash2 size={15} />
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
