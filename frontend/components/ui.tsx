"use client";

import { type ComponentProps, type ReactNode, useState } from "react";

const looks = {
  primary: "bg-ink text-white hover:bg-ink/85",
  plain: "border border-ink/40 bg-sheet hover:border-ink",
  phone: "bg-line text-ink hover:bg-line/85",
};

export function Button({ look = "primary", className = "", ...props }: ComponentProps<"button"> & { look?: keyof typeof looks }) {
  return (
    <button
      type="button"
      className={`min-h-11 cursor-pointer rounded-sm px-4 py-2 font-semibold disabled:cursor-default disabled:opacity-50 ${looks[look]} ${className}`}
      {...props}
    />
  );
}

export const inputStyle = "w-full rounded-sm border border-ink/40 bg-sheet px-3 py-2";

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="font-semibold">{label}</span>
      {hint && <span className="ml-2 text-sm text-quiet">{hint}</span>}
      <span className="mt-1 block">{children}</span>
    </label>
  );
}

export function Problem({ text }: { text: string | null }) {
  return text ? (
    <p role="alert" className="my-4 border-l-4 border-alert bg-sheet px-4 py-3 text-alert">{text}</p>
  ) : null;
}

/** Runs an action, remembers what is running and shows what went wrong. */
export function useAction() {
  const [busy, setBusy] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  async function run(name: string, action: () => Promise<void>) {
    setBusy(name);
    setProblem(null);
    try {
      await action();
    } catch (error) {
      setProblem(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(null);
    }
  }
  return { busy, problem, run };
}
