"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { api, ApiError } from "@/lib/api";
import type { Run, Workflow } from "@/lib/types";
import { Button, Field, field, Problem } from "./ui";

const HTML_TYPE = { text: "text", number: "number", date: "date", email: "email" } as const;

export function StartForm({ workflow }: { workflow: Workflow }) {
  const router = useRouter();
  const { inputs } = workflow.definition;
  const [values, setValues] = useState<Record<string, string>>({});
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  // One key per form, so a double click or a repeated request starts a single run.
  const [key] = useState(() => crypto.randomUUID());

  async function start(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setProblem("");
    try {
      const body = { input: values, idempotency_key: key };
      const run = await api<Run>(`/workflows/${workflow.id}/runs`, "POST", body);
      router.push(`/runs/${run.id}`);
    } catch (error) {
      setProblem((error as ApiError).message);
      setBusy(false);
    }
  }

  return (
    <form onSubmit={start} className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl">Start a run</h2>
        <button
          type="button"
          className="text-pad underline"
          onClick={() => setValues(Object.fromEntries(inputs.map((x) => [x.name, x.sample])))}
        >
          Fill in an example
        </button>
      </div>
      {inputs.map((input) => {
        const shared = {
          className: field,
          required: input.required,
          value: values[input.name] ?? "",
        };
        const set = (value: string) => setValues({ ...values, [input.name]: value });
        return (
          <Field key={input.name} name={input.required ? input.label : `${input.label} (optional)`}>
            {input.kind === "long_text" ? (
              <textarea
                {...shared}
                className={`${field} min-h-48`}
                onChange={(event) => set(event.target.value)}
              />
            ) : (
              <input
                {...shared}
                type={HTML_TYPE[input.kind]}
                step={input.kind === "number" ? "any" : undefined}
                onChange={(event) => set(event.target.value)}
              />
            )}
          </Field>
        );
      })}
      <Problem>{problem}</Problem>
      <Button tone="primary" type="submit" disabled={busy || !workflow.enabled}>
        Start run
      </Button>
      {!workflow.enabled && <p className="text-soft">This workflow is turned off.</p>}
    </form>
  );
}
