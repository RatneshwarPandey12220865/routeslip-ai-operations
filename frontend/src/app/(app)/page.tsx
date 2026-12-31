"use client";

import Link from "next/link";
import { useState } from "react";
import { Decision } from "@/components/decision";
import { Empty, Loading, PageTitle, Problem } from "@/components/ui";
import { useApi } from "@/lib/api";
import { ago } from "@/lib/format";
import type { InboxItem } from "@/lib/types";

export default function InTray() {
  const { data, error, mutate } = useApi<InboxItem[]>("/approvals", { refreshInterval: 5000 });
  const [chosen, setChosen] = useState<string | null>(null);

  if (error) return <Problem>{error.message}</Problem>;
  if (!data) return <Loading />;
  const open = data.find((item) => item.id === chosen) ?? data[0];

  return (
    <>
      <PageTitle title="In-tray">
        <p className="text-soft">
          {data.length === 1 ? "1 item needs a decision" : `${data.length} items need a decision`}
        </p>
      </PageTitle>
      {!open ? (
        <div className="rounded-md bg-slip">
          <Empty title="Nothing is waiting for you">
            Runs stop here when an agent needs a person to decide.{" "}
            <Link href="/workflows" className="text-pad underline">
              Start a workflow
            </Link>
          </Empty>
        </div>
      ) : (
        <div className="grid items-start gap-5 xl:grid-cols-[20rem_1fr]">
          <ul className="space-y-1.5">
            {data.map((item) => (
              <li key={item.id}>
                <button
                  type="button"
                  aria-pressed={item.id === open.id}
                  onClick={() => setChosen(item.id)}
                  className="w-full rounded-md border-l-4 border-transparent px-4 py-3 text-left hover:bg-slip/60 aria-pressed:border-pad aria-pressed:bg-slip"
                >
                  <span className="block font-semibold">{item.subject}</span>
                  <span className="mt-0.5 flex justify-between gap-3 text-sm text-soft">
                    <span>{item.workflow_name}</span>
                    <span className="whitespace-nowrap">{ago(item.created_at)}</span>
                  </span>
                  {item.started_by_me && (
                    <span className="mt-1 block text-sm text-soft">You started this one</span>
                  )}
                </button>
              </li>
            ))}
          </ul>
          <Decision
            key={open.id}
            item={open}
            onDone={() => {
              setChosen(null);
              void mutate();
            }}
          />
        </div>
      )}
    </>
  );
}
