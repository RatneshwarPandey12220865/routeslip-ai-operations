"use client";

import Link from "next/link";
import { desk } from "@/components/route-slip";
import { Loading, PageTitle, Problem } from "@/components/ui";
import { useApi } from "@/lib/api";
import type { Workflow } from "@/lib/types";

export default function Workflows() {
  const { data, error } = useApi<Workflow[]>("/workflows");
  if (error) return <Problem>{error.message}</Problem>;
  if (!data) return <Loading />;
  return (
    <>
      <PageTitle title="Workflows" />
      <ul className="divide-y divide-rule rounded-md bg-slip">
        {data.map((workflow) => (
          <li key={workflow.id}>
            <Link
              href={`/workflows/${workflow.id}`}
              className="grid gap-x-8 gap-y-3 px-5 py-5 hover:bg-pad-wash/50 lg:grid-cols-[1fr_auto] lg:items-center"
            >
              <span>
                <span className="text-lg font-bold">{workflow.name}</span>
                {!workflow.enabled && <span className="ml-2 text-soft">Turned off</span>}
                <span className="mt-0.5 block max-w-prose text-soft">{workflow.description}</span>
              </span>
              <span className="flex items-center" aria-label={`${workflow.definition.steps.length} steps`}>
                {workflow.definition.steps.map((step, index) => {
                  const [who, Icon] = desk(step.type);
                  const person = step.type === "approval";
                  return (
                    <span key={step.key} className="flex items-center">
                      {index > 0 && <span className="h-px w-2.5 bg-rule" />}
                      <span
                        title={`${who}: ${step.title}`}
                        className={`grid size-8 place-items-center rounded-full ${person ? "bg-wait-wash text-wait" : "bg-desk text-soft"}`}
                      >
                        <Icon size={15} aria-hidden />
                      </span>
                    </span>
                  );
                })}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </>
  );
}
