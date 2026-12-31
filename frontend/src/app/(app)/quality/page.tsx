"use client";

import { Check, X } from "lucide-react";
import { useState } from "react";
import { useCan } from "@/components/shell";
import { Button, Empty, Loading, PageTitle, Problem } from "@/components/ui";
import { api, ApiError, useApi } from "@/lib/api";
import { label, usd, when } from "@/lib/format";
import type { EvalRun } from "@/lib/types";

const percent = (value: number) => `${Math.round(value * 100)}%`;

export default function Quality() {
  const canRun = useCan("evals:run");
  const { data, error, mutate } = useApi<EvalRun[]>("/evals");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  if (error) return <Problem>{error.message}</Problem>;
  if (!data) return <Loading />;
  const latest = data[0];

  async function run() {
    setBusy(true);
    setProblem("");
    try {
      await api("/evals", "POST");
      await mutate();
    } catch (failure) {
      setProblem((failure as ApiError).message);
    }
    setBusy(false);
  }

  return (
    <>
      <PageTitle title="Quality">
        {canRun && (
          <Button tone="primary" disabled={busy} onClick={run}>
            {busy ? "Running the test cases" : "Run the test cases"}
          </Button>
        )}
      </PageTitle>
      <p className="mb-5 max-w-prose text-soft">
        The document agent is scored against labelled documents and messages, using the same fields
        and categories as the live workflows.
      </p>
      <Problem>{problem}</Problem>
      {!latest ? (
        <div className="rounded-md bg-slip">
          <Empty title="No scores yet">An admin can run the test cases to see how the agent does.</Empty>
        </div>
      ) : (
        <div className="grid items-start gap-5 xl:grid-cols-[20rem_1fr]">
          <section className="rounded-md bg-slip p-5 sm:p-7">
            <h2 className="text-lg">Latest result</h2>
            <p className="text-soft">
              {latest.model}, {when(latest.created_at)}
            </p>
            <dl className="mt-5 grid grid-cols-2 gap-4">
              <div>
                <dt className="text-soft">Fields read correctly</dt>
                <dd className="text-3xl font-bold">{percent(latest.scores.extract)}</dd>
              </div>
              <div>
                <dt className="text-soft">Messages sorted correctly</dt>
                <dd className="text-3xl font-bold">{percent(latest.scores.classify)}</dd>
              </div>
            </dl>
            {data.length > 1 && (
              <>
                <h3 className="mt-6">Earlier results</h3>
                <ul className="mt-1 divide-y divide-rule text-sm">
                  {data.slice(1).map((item) => (
                    <li key={item.id} className="flex justify-between gap-3 py-2">
                      <span className="text-soft">{when(item.created_at)}</span>
                      <span>
                        {percent(item.scores.extract)} and {percent(item.scores.classify)},{" "}
                        {usd(item.scores.cost_usd)}
                      </span>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </section>
          <ul className="divide-y divide-rule rounded-md bg-slip">
            {latest.cases.map((item) => (
              <li key={item.task + item.name} className="flex gap-3 px-5 py-3 sm:px-7">
                {item.passed ? (
                  <Check className="mt-0.5 shrink-0 text-approve" size={18} aria-label="Passed" />
                ) : (
                  <X className="mt-0.5 shrink-0 text-reject" size={18} aria-label="Missed" />
                )}
                <div>
                  <p className="font-medium">{item.name}</p>
                  {Object.entries(item.misses).map(([key, miss]) => (
                    <p key={key} className="text-soft">
                      {label(key)}: expected {miss.expected ?? "nothing"}, got{" "}
                      {miss.found ?? "nothing"}
                    </p>
                  ))}
                </div>
                <span className="ml-auto text-soft">
                  {item.task === "extract" ? "Reading" : "Sorting"}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}
