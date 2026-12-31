"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { desk } from "@/components/route-slip";
import { useCan } from "@/components/shell";
import { StartForm } from "@/components/start-form";
import { Loading, Problem } from "@/components/ui";
import { WorkflowEditor } from "@/components/workflow-editor";
import { useApi } from "@/lib/api";
import type { Workflow } from "@/lib/types";

export default function WorkflowPage() {
  const { id } = useParams<{ id: string }>();
  const canStart = useCan("runs:start");
  const canEdit = useCan("workflows:write");
  const { data: workflow, error, mutate } = useApi<Workflow>(`/workflows/${id}`);
  if (error) return <Problem>{error.message}</Problem>;
  if (!workflow) return <Loading />;

  return (
    <>
      <Link href="/workflows" className="text-pad underline">
        All workflows
      </Link>
      <h1 className="mt-1 text-3xl">{workflow.name}</h1>
      <p className="mt-1.5 mb-6 max-w-prose text-soft">
        {workflow.description} Version {workflow.version}.
      </p>
      <div className="grid items-start gap-5 xl:grid-cols-2">
        <section className="rounded-md bg-slip p-5 sm:p-7">
          {canStart ? (
            <StartForm workflow={workflow} />
          ) : (
            <p className="text-soft">Your role can view workflows but not start them.</p>
          )}
        </section>
        <section className="rounded-md bg-slip p-5 sm:p-7">
          <h2 className="text-xl">Where it goes</h2>
          <ol className="mt-3">
            {workflow.definition.steps.map((step) => {
              const [who, Icon] = desk(step.type);
              return (
                <li
                  key={step.key}
                  className="grid grid-cols-[1.5rem_1fr_auto] gap-x-3 border-b border-rule py-2.5 last:border-0"
                >
                  <Icon
                    size={18}
                    aria-hidden
                    className={`mt-0.5 ${step.type === "approval" ? "text-wait" : "text-soft"}`}
                  />
                  <span>
                    <span className="font-medium">{step.title}</span>
                    {Boolean(step.when) && (
                      <span className="block text-sm text-soft">Only when needed</span>
                    )}
                    {step.unattended && (
                      <span className="block text-sm text-soft">Runs without an approval</span>
                    )}
                  </span>
                  <span className="text-soft">{who}</span>
                </li>
              );
            })}
          </ol>
        </section>
        {canEdit && (
          <div className="xl:col-span-2">
            <WorkflowEditor
              workflow={workflow}
              onSaved={(saved) => mutate(saved, { revalidate: false })}
            />
          </div>
        )}
      </div>
    </>
  );
}
