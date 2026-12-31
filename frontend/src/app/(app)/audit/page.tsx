"use client";

import { ShieldAlert, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { Loading, PageTitle, Problem } from "@/components/ui";
import { useApi } from "@/lib/api";
import { text, when } from "@/lib/format";
import type { AuditEvent } from "@/lib/types";

const VERB: Record<string, string> = {
  "run.started": "started a run",
  "run.succeeded": "finished a run",
  "run.rejected": "closed a rejected run",
  "run.failed": "stopped a run that failed",
  "run.cancelled": "cancelled a run",
  "run.retried": "retried a run",
  "approval.requested": "asked for a decision",
  "approval.approved": "approved",
  "approval.rejected": "rejected",
  "step.send_email": "sent an email",
  "step.write": "changed a record",
  "workflow.saved": "saved a workflow",
  "user.added": "added a person",
  "user.changed": "changed someone's access",
  "evals.run": "ran the test cases",
};

function summary(detail: Record<string, unknown>): string {
  return Object.entries(detail)
    .filter(([, value]) => value !== "" && value !== null && JSON.stringify(value) !== "{}")
    .map(([key, value]) => `${key.replaceAll("_", " ")}: ${text(value)}`)
    .join(", ");
}

export default function Audit() {
  const { data, error } = useApi<{ items: AuditEvent[]; broken_at: number | null }>(
    "/audit?limit=200",
  );
  if (error) return <Problem>{error.message}</Problem>;
  if (!data) return <Loading />;
  const intact = data.broken_at === null;
  return (
    <>
      <PageTitle title="Audit log">
        <p
          className={`flex items-center gap-2 font-semibold ${intact ? "text-approve" : "text-reject"}`}
        >
          {intact ? <ShieldCheck size={20} aria-hidden /> : <ShieldAlert size={20} aria-hidden />}
          {intact
            ? "Nothing has been altered or removed"
            : `Entry ${data.broken_at} has been altered or removed`}
        </p>
      </PageTitle>
      <ol className="divide-y divide-rule rounded-md bg-slip">
        {data.items.map((event) => {
          const [kind, id] = event.target.split(":");
          return (
            <li
              key={event.seq}
              className="grid gap-x-5 gap-y-0.5 px-5 py-3 md:grid-cols-[3rem_9.5rem_1fr_6rem] sm:px-7"
            >
              <span className="hidden text-soft tabular-nums md:block">{event.seq}</span>
              <span className="text-soft">{when(event.at)}</span>
              <span className="min-w-0">
                <b className="font-semibold">{event.actor}</b> {VERB[event.action] ?? event.action}
                {summary(event.detail) && (
                  <span className="block text-sm break-words text-soft">{summary(event.detail)}</span>
                )}
              </span>
              {kind === "run" && (
                <Link href={`/runs/${id}`} className="text-pad underline md:text-right">
                  See run
                </Link>
              )}
            </li>
          );
        })}
      </ol>
    </>
  );
}
