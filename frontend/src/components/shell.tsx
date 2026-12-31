"use client";

import {
  ChartColumn,
  Gauge,
  Inbox,
  LogOut,
  Route,
  ScrollText,
  Users,
  Workflow,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, useContext, type ReactNode } from "react";
import { api, useApi } from "@/lib/api";
import type { InboxItem, Me } from "@/lib/types";
import { Loading, Problem } from "./ui";

const NAV: [string, string, LucideIcon, string][] = [
  ["/", "In-tray", Inbox, "approvals:read"],
  ["/runs", "Runs", Route, "runs:read"],
  ["/workflows", "Workflows", Workflow, "workflows:read"],
  ["/costs", "Costs", ChartColumn, "usage:read"],
  ["/quality", "Quality", Gauge, "evals:read"],
  ["/audit", "Audit log", ScrollText, "audit:read"],
  ["/people", "People", Users, "users:read"],
];

const MeContext = createContext<Me | null>(null);

export function useMe(): Me {
  const me = useContext(MeContext);
  if (!me) throw new Error("useMe needs Shell above it");
  return me;
}

export const useCan = (permission: string) => useMe().permissions.includes(permission);

async function signOut() {
  await api("/auth/logout", "POST");
  window.location.replace("/login");
}

export function Shell({ children }: { children: ReactNode }) {
  const path = usePathname();
  const { data: me, error } = useApi<Me>("/auth/me");
  const { data: inbox } = useApi<InboxItem[]>(me ? "/approvals" : null, { refreshInterval: 5000 });

  if (!me) return error ? <Problem>{error.message}</Problem> : <Loading />;
  const current = (href: string) => (href === "/" ? path === "/" : path.startsWith(href));

  return (
    <MeContext value={me}>
      <div className="lg:grid lg:grid-cols-[13.5rem_1fr]">
        <aside className="flex flex-col bg-cabinet text-white lg:sticky lg:top-0 lg:h-dvh">
          <div className="flex items-baseline justify-between px-5 pt-4 lg:block lg:pt-6">
            <p className="text-xl font-extrabold tracking-tight">Routeslip</p>
            <p className="text-sm text-cabinet-soft">{me.tenant}</p>
          </div>
          <nav
            aria-label="Main"
            className="flex gap-1 overflow-x-auto px-3 py-3 lg:mt-5 lg:flex-col lg:py-0"
          >
            {NAV.filter(([, , , permission]) => me.permissions.includes(permission)).map(
              ([href, name, Icon]) => (
                <Link
                  key={href}
                  href={href}
                  aria-current={current(href) ? "page" : undefined}
                  className="flex min-h-10 items-center gap-2.5 rounded-md px-3 font-medium whitespace-nowrap text-cabinet-soft outline-offset-0 hover:text-white focus-visible:outline-white aria-[current]:bg-desk aria-[current]:font-semibold aria-[current]:text-ink"
                >
                  <Icon size={18} aria-hidden />
                  {name}
                  {href === "/" && !!inbox?.length && (
                    <span className="ml-auto rounded bg-wait-wash px-1.5 text-sm font-bold text-wait">
                      {inbox.length}
                      <span className="sr-only"> waiting</span>
                    </span>
                  )}
                </Link>
              ),
            )}
          </nav>
          <div className="mt-auto hidden items-center justify-between gap-2 px-5 py-5 lg:flex">
            <div className="min-w-0">
              <p className="truncate font-semibold">{me.name}</p>
              <p className="text-sm text-cabinet-soft capitalize">{me.role}</p>
            </div>
            <button
              type="button"
              onClick={signOut}
              aria-label="Sign out"
              title="Sign out"
              className="rounded p-2 text-cabinet-soft hover:text-white focus-visible:outline-white"
            >
              <LogOut size={18} />
            </button>
          </div>
        </aside>
        <main className="min-w-0 px-4 py-6 sm:px-8 lg:py-8">{children}</main>
      </div>
    </MeContext>
  );
}
