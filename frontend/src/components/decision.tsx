"use client";

import Link from "next/link";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { ago, label } from "@/lib/format";
import type { InboxItem } from "@/lib/types";
import { Facts } from "./facts";
import { useCan } from "./shell";
import { Button, Field, field, Problem } from "./ui";

export function Decision({ item, onDone }: { item: InboxItem; onDone: () => void }) {
  const canDecide = useCan("approvals:decide");
  const [draft, setDraft] = useState(item.draft);
  const [note, setNote] = useState("");
  const [rejecting, setRejecting] = useState(false);
  const [busy, setBusy] = useState(false);
  const [stamped, setStamped] = useState<"Approved" | "Rejected" | null>(null);
  const [problem, setProblem] = useState("");

  const edited = Object.keys(draft).filter((key) => draft[key] !== item.draft[key]);

  async function decide(approve: boolean) {
    setBusy(true);
    setProblem("");
    try {
      await api(`/approvals/${item.id}/decision`, "POST", { approve, note, draft });
      setStamped(approve ? "Approved" : "Rejected");
      setTimeout(onDone, 900);
    } catch (error) {
      setProblem((error as ApiError).message);
      setBusy(false);
    }
  }

  return (
    <article className="relative rounded-md bg-slip p-5 shadow-[0_1px_0_#c9d3d6] sm:p-7">
      <p className="text-soft">
        {item.workflow_name}, {ago(item.created_at)}
      </p>
      <h2 className="mt-1 text-2xl">{item.title}</h2>
      <p className="mt-2 max-w-prose">{item.reason}</p>

      <div className="mt-5">
        <Facts values={item.facts} />
      </div>

      {Object.keys(draft).length > 0 && (
        <fieldset className="mt-7 space-y-4" disabled={!canDecide || busy}>
          <legend className="text-lg font-bold">What will go out</legend>
          <p className="text-soft">Change anything that is not right before you approve it.</p>
          {Object.entries(draft).map(([key, value]) => {
            const set = (next: string) =>
              setDraft({ ...draft, [key]: typeof value === "number" ? Number(next) : next });
            return (
              <Field
                key={key}
                name={label(key)}
                hint={edited.includes(key) ? "Changed from the draft" : undefined}
              >
                {key === "body" ? (
                  <textarea
                    className={`${field} min-h-44`}
                    value={String(value ?? "")}
                    onChange={(event) => set(event.target.value)}
                  />
                ) : (
                  <input
                    className={field}
                    type={typeof value === "number" ? "number" : "text"}
                    value={String(value ?? "")}
                    onChange={(event) => set(event.target.value)}
                  />
                )}
              </Field>
            );
          })}
        </fieldset>
      )}

      <div className="mt-7 space-y-4">
        <Problem>{problem}</Problem>
        {!canDecide && <p className="text-soft">Your role can view approvals but not decide them.</p>}
        {canDecide && rejecting && (
          <Field name="Why are you rejecting this?" hint="The person who started the run sees this.">
            <textarea
              className={`${field} min-h-20`}
              value={note}
              autoFocus
              onChange={(event) => setNote(event.target.value)}
            />
          </Field>
        )}
        {canDecide && (
          <div className="flex flex-wrap items-center gap-3">
            {rejecting ? (
              <>
                <Button tone="danger" disabled={busy || !note.trim()} onClick={() => decide(false)}>
                  Reject
                </Button>
                <Button disabled={busy} onClick={() => setRejecting(false)}>
                  Keep reviewing
                </Button>
              </>
            ) : (
              <>
                <Button tone="approve" disabled={busy} onClick={() => decide(true)}>
                  {edited.length ? "Approve with changes" : "Approve"}
                </Button>
                <Button tone="danger" disabled={busy} onClick={() => setRejecting(true)}>
                  Reject
                </Button>
              </>
            )}
            <Link href={`/runs/${item.run_id}`} className="ml-auto text-pad underline">
              See the whole run
            </Link>
          </div>
        )}
      </div>

      {stamped && (
        <p
          role="status"
          className={`stamp stamp-in absolute top-8 right-8 text-3xl ${stamped === "Approved" ? "text-approve" : "text-reject"}`}
        >
          {stamped}
        </p>
      )}
    </article>
  );
}
