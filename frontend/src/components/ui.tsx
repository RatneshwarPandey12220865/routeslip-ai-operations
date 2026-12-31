"use client";

import {
  Ban,
  Check,
  CircleDashed,
  CirclePause,
  LoaderCircle,
  OctagonAlert,
  X,
  type LucideIcon,
} from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import type { RunStatus } from "@/lib/types";

const STATUS: Record<RunStatus, [string, LucideIcon, string]> = {
  queued: ["Queued", CircleDashed, "bg-desk text-soft"],
  running: ["Running", LoaderCircle, "bg-pad-wash text-pad"],
  waiting: ["Needs a decision", CirclePause, "bg-wait-wash text-wait"],
  succeeded: ["Done", Check, "bg-approve-wash text-approve"],
  rejected: ["Rejected", X, "bg-reject-wash text-reject"],
  failed: ["Failed", OctagonAlert, "bg-reject-wash text-reject"],
  cancelled: ["Cancelled", Ban, "bg-desk text-soft"],
};

export const statusName = (status: RunStatus) => STATUS[status][0];

export function Status({ value }: { value: RunStatus }) {
  const [name, Icon, colours] = STATUS[value];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded px-2 py-0.5 text-sm font-semibold whitespace-nowrap ${colours}`}
    >
      <Icon size={14} strokeWidth={2.5} aria-hidden />
      {name}
    </span>
  );
}

const BUTTON = {
  primary: "bg-pad text-white hover:bg-[#183f85]",
  plain: "border border-rule bg-slip hover:border-soft",
  approve: "bg-approve text-white hover:bg-[#115631]",
  danger: "border border-reject text-reject bg-slip hover:bg-reject-wash",
};

export function Button({
  tone = "plain",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { tone?: keyof typeof BUTTON }) {
  return (
    <button
      type="button"
      className={`inline-flex min-h-10 items-center justify-center gap-2 rounded-md px-4 font-semibold disabled:opacity-50 ${BUTTON[tone]} ${className}`}
      {...props}
    />
  );
}

export const field =
  "w-full rounded-md border border-rule bg-slip px-3 py-2 placeholder:text-soft focus:border-pad";

export function Field({
  name,
  hint,
  children,
}: {
  name: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <label className="block">
      <span className="mb-1 block font-semibold">{name}</span>
      {children}
      {hint && <span className="mt-1 block text-sm text-soft">{hint}</span>}
    </label>
  );
}

export function Problem({ children }: { children?: ReactNode }) {
  if (!children) return null;
  return (
    <p
      role="alert"
      className="flex gap-2 rounded-md bg-reject-wash px-3 py-2 font-medium text-reject"
    >
      <OctagonAlert size={18} className="mt-0.5 shrink-0" aria-hidden />
      <span>{children}</span>
    </p>
  );
}

export function PageTitle({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <h1 className="text-3xl">{title}</h1>
      {children}
    </header>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="px-6 py-14 text-center">
      <p className="text-lg font-semibold">{title}</p>
      {children && <p className="mx-auto mt-1 max-w-md text-soft">{children}</p>}
    </div>
  );
}

export function Loading() {
  return (
    <p role="status" className="px-6 py-14 text-center text-soft">
      Loading
    </p>
  );
}
