"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth-context";

export default function RootPage() {
  const { user, isLoading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (isLoading) return;
    router.replace(user ? "/chat" : "/login");
  }, [user, isLoading, router]);

  return (
    <div className="flex h-screen items-center justify-center bg-paper dark:bg-dark-bg">
      <p className="font-mono text-sm text-ink-faint">Loading…</p>
    </div>
  );
}
