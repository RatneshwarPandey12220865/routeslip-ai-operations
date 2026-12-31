"use client";

import { Bot, Database, FileText, Mail, Scale, UserRound, type LucideIcon } from "lucide-react";
import { duration, usd, when } from "@/lib/format";
import type { Attempt, RunDetail, Step } from "@/lib/types";
import { Facts } from "./facts";

const DESK: Record<string, [string, LucideIcon]> = {
  extract: ["Document agent", FileText],
  classify: ["Document agent", FileText],
  draft_email: ["Email agent", Mail],
  send_email: ["Email agent", Mail],
  lookup: ["Database agent", Database],
  write: ["Database agent", Database],
  check: ["Rules", Scale],
  approval: ["Person", UserRound],
};

export const desk = (type: string) => DESK[type] ?? ["Agent", Bot];

/** One line that says what came out of a step. */
function outcome(step: Step, output: Record<string, unknown>): string {
  switch (step.type) {
    case "extract": {
      const fields = Object.values(output.fields as object);
      const unsure = (output.unsure as string[]).length;
      const read = `Read ${fields.filter((value) => value !== null).length} of ${fields.length} fields`;
      return unsure ? `${read}, unsure about ${(output.unsure as string[]).join(", ")}` : read;
    }
    case "classify":
      return `Sorted as ${output.label}`;
    case "draft_email":
      return `Drafted "${output.subject}"`;
    case "send_email":
      return output.status === "sent"
        ? `Sent to ${output.to}`
        : `Written to the outbox for ${output.to}`;
    case "lookup":
      return output.found ? `Found ${output.record}` : `No record of ${output.record}`;
    case "write":
      return `${output.created ? "Created" : "Updated"} ${output.record}`;
    default:
      return String(output.summary ?? "Done");
  }
}

function details(step: Step, output: Record<string, unknown>): Record<string, unknown> {
  if (step.type === "extract") return output.fields as Record<string, unknown>;
  if (step.type === "lookup") return output.data as Record<string, unknown>;
  if (step.type === "write") return output.changed as Record<string, unknown>;
  if (step.type === "check") return { problems: output.problems };
  return output;
}

function Marks({ attempts }: { attempts: Attempt[] }) {
  const last = attempts.at(-1);
  if (!last) return null;
  const tokens = last.input_tokens + last.output_tokens;
  return (
    <p className="text-sm text-soft">
      {duration(last.duration_ms)}
      {attempts.length > 1 && `, ${attempts.length} attempts`}
      {tokens > 0 &&
        `, ${tokens.toLocaleString("en-IN")} tokens, ${last.estimated ? "about " : ""}${usd(last.cost_usd)}`}
    </p>
  );
}

function Row({ step, run }: { step: Step; run: RunDetail }) {
  const [who, Icon] = desk(step.type);
  const attempts = run.attempts.filter((item) => item.step_key === step.key);
  const approval = run.approvals.find((item) => item.step_key === step.key);
  const last = attempts.at(-1);
  const reached = Boolean(last ?? approval);
  const over = ["succeeded", "rejected", "failed", "cancelled"].includes(run.status);

  return (
    <li
      className={`grid gap-x-6 gap-y-2 border-b border-rule px-5 py-4 last:border-b-0 sm:grid-cols-[10.5rem_1fr_auto] sm:px-7 ${reached ? "" : "text-soft"}`}
    >
      <p className="flex items-start gap-2.5 text-soft">
        <Icon size={18} className="mt-0.5 shrink-0" aria-hidden />
        {who}
      </p>
      <div className="min-w-0">
        <p className={reached ? "font-semibold" : ""}>{step.title}</p>
        {!reached && <p className="text-sm">{over ? "Not needed" : "Not reached yet"}</p>}
        {last?.status === "running" && <p className="text-pad">Working on it</p>}
        {attempts
          .filter((item) => item.status === "failed")
          .map((item) => (
            <p key={item.attempt} className="text-reject">
              Attempt {item.attempt} failed: {item.error}
            </p>
          ))}
        {last?.status === "succeeded" && (
          <details className="group">
            <summary className="w-fit text-soft underline decoration-rule underline-offset-4 hover:text-ink">
              {outcome(step, last.output)}
            </summary>
            <div className="mt-3 mb-2">
              <Facts values={details(step, last.output)} />
            </div>
          </details>
        )}
        {approval && (
          <>
            <p className="text-soft">{approval.reason}</p>
            {approval.note && <p className="mt-1">Note: {approval.note}</p>}
          </>
        )}
      </div>
      <div className="sm:text-right">
        <Marks attempts={attempts} />
        {approval?.status === "pending" && (
          <p className="font-semibold text-wait">Waiting since {when(approval.created_at)}</p>
        )}
        {approval?.decided_by && approval.decided_at && (
          <p
            className={`stamp ${approval.status === "approved" ? "text-approve" : "text-reject"}`}
          >
            {approval.status}
            <small>
              {run.people[approval.decided_by] ?? "Former colleague"}, {when(approval.decided_at)}
            </small>
          </p>
        )}
      </div>
    </li>
  );
}

export function RouteSlip({ run }: { run: RunDetail }) {
  return (
    <ol aria-label="Steps in this run" className="rounded-md bg-slip">
      {run.definition.steps.map((step) => (
        <Row key={step.key} step={step} run={run} />
      ))}
    </ol>
  );
}
