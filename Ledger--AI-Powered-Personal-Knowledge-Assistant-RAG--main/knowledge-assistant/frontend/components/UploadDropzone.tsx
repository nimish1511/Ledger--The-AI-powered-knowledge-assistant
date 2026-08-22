"use client";

import { useRef, useState, DragEvent } from "react";
import { UploadCloud } from "lucide-react";
import clsx from "clsx";

const ACCEPTED_TYPES = ["application/pdf", "text/markdown", "text/x-markdown", "text/plain"];

export function UploadDropzone({ onUpload }: { onUpload: (files: File[]) => void }) {
  const [isDragging, setIsDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  function handleDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setIsDragging(false);
    const files = Array.from(e.dataTransfer.files).filter((f) => ACCEPTED_TYPES.includes(f.type));
    if (files.length) onUpload(files);
  }

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        setIsDragging(true);
      }}
      onDragLeave={() => setIsDragging(false)}
      onDrop={handleDrop}
      onClick={() => inputRef.current?.click()}
      role="button"
      tabIndex={0}
      className={clsx(
        "flex cursor-pointer flex-col items-center justify-center rounded-card border-2 border-dashed px-6 py-10 text-center transition-colors",
        isDragging
          ? "border-brass bg-brass/5"
          : "border-ink/15 hover:border-ink/30 dark:border-dark-border dark:hover:border-white/20"
      )}
    >
      <UploadCloud size={22} className="mb-2 text-ink-faint" strokeWidth={1.5} />
      <p className="text-sm text-ink dark:text-paper">
        <span className="font-medium text-brass">Click to upload</span> or drag files here
      </p>
      <p className="mt-1 text-xs text-ink-faint">PDF, Markdown, or plain text — up to 25MB</p>
      <input
        ref={inputRef}
        type="file"
        multiple
        accept=".pdf,.md,.txt"
        className="hidden"
        onChange={(e) => {
          const files = Array.from(e.target.files || []);
          if (files.length) onUpload(files);
          e.target.value = "";
        }}
      />
    </div>
  );
}
