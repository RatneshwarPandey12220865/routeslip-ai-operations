"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { Facts } from "@/components/facts";
import { RouteSlip } from "@/components/route-slip";
import { useCan } from "@/components/shell";
import { Button, Loading, Problem, Status } from "@/components/ui";
import { api, ApiError, useApi } from "@/lib/api";
import { usd, when } from "@/lib/format";
import type { RunDetail } from "@/lib/types";

const ACTIVE = ["queued", "running", "waiting"];

export default function RunPage() {
  const { id } = useParams<{ id: string }>();
  const canControl = useCan("runs:control");
  const [problem, setProblem] = useState("");
  const { data: run, error, mutate } = useApi<RunDetail>(`/runs/${id}`, {
    refreshInterval: (latest) => (latest && ACTIVE.includes(latest.status) ? 1500 : 0),
  });

  if (error) return <Problem>{error.message}</Problem>;
  if (!run) return <Loading />;

  async function act(action: "cancel" | "retry") {
    setProblem("");
    try {
      await api(`/runs/${id}/${action}`, "POST");
    } catch (failure) {
      setProblem((failure as ApiError).message);
    }
    void mutate();
  }

  const cost = run.attempts.reduce((sum, item) => sum + item.cost_usd, 0);
  const estimated = run.attempts.some((item) => item.estimated);
  const starter = run.started_by ? run.people[run.started_by] : "Webhook";

  return (
    <>
      <header className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link href="/runs" className="text-pad underline">
            All runs
          </Link>
          <h1 className="mt-1 text-3xl">{run.subject}</h1>
          <p className="mt-1.5 text-soft">
            {run.workflow_name}, version {run.workflow_version}. Started by {starter} on{" "}
            {when(run.created_at)}.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Status value={run.status} />
          {canControl && run.status === "failed" && (
            <Button tone="primary" onClick={() => act("retry")}>
              Retry from the failed step
            </Button>
          )}
          {canControl && ACTIVE.includes(run.status) && (
            <Button onClick={() => act("cancel")}>Cancel run</Button>
          )}
        </div>
      </header>

      <div className="mb-5 space-y-3">
        <Problem>{problem}</Problem>
        <Problem>{run.error}</Problem>
      </div>

      <div className="grid items-start gap-5 2xl:grid-cols-[1fr_24rem]">
        <RouteSlip run={run} />
        <div className="space-y-5">
          <section className="rounded-md bg-slip p-5">
            <h2 className="mb-2 text-lg">Started with</h2>
            <Facts values={run.input} />
          </section>
          {run.emails.map((email) => (
            <section key={email.step_key} className="rounded-md bg-slip p-5">
              <h2 className="text-lg">{email.subject}</h2>
              <p className="text-soft">
                To {email.recipient}
                {email.status === "captured" && ". Kept in the outbox, no mail server is set up"}
              </p>
              <p className="mt-3 whitespace-pre-wrap">{email.body}</p>
            </section>
          ))}
          <p className="px-1 text-soft">
            Model cost for this run: {estimated && "about "}
            {usd(cost)}
            {estimated && ". Estimated, because the offline model is in use"}
          </p>
        </div>
      </div>
    </>
  );
}
