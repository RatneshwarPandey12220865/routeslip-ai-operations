"use client";

import { useState } from "react";
import { api, ApiError, useApi } from "@/lib/api";
import type { Workflow } from "@/lib/types";
import { Button, field, Problem } from "./ui";

export function WorkflowEditor({
  workflow,
  onSaved,
}: {
  workflow: Workflow;
  onSaved: (saved: Workflow) => void;
}) {
  const [source, setSource] = useState(() => JSON.stringify(workflow.definition, null, 2));
  const [message, setMessage] = useState("");
  const [problem, setProblem] = useState("");
  const { data: hook } = useApi<{ path: string; secret: string }>(
    `/workflows/${workflow.id}/webhook`,
  );

  async function save(enabled: boolean) {
    setMessage("");
    setProblem("");
    let definition: unknown;
    try {
      definition = JSON.parse(source);
    } catch (error) {
      setProblem(`This is not valid JSON. ${(error as Error).message}`);
      return;
    }
    try {
      const { name, description } = workflow;
      const body = { name, description, definition, enabled };
      const saved = await api<Workflow>(`/workflows/${workflow.id}`, "PUT", body);
      setMessage(`Saved as version ${saved.version}. Runs already started keep their version.`);
      onSaved(saved);
    } catch (error) {
      setProblem((error as ApiError).message);
    }
  }

  return (
    <details className="rounded-md bg-slip p-5 sm:p-7">
      <summary className="text-xl font-bold">Edit this workflow</summary>
      <p className="mt-3 max-w-prose text-soft">
        Steps run from top to bottom, and a step with a <code>when</code> condition is skipped
        unless it holds. A step that writes data or sends email needs an approval above it.
      </p>
      <textarea
        aria-label="Workflow definition"
        spellCheck={false}
        className={`${field} mt-4 min-h-96 font-mono text-sm`}
        value={source}
        onChange={(event) => setSource(event.target.value)}
      />
      <div className="mt-4 space-y-3">
        <Problem>{problem}</Problem>
        {message && (
          <p role="status" className="font-medium text-approve">
            {message}
          </p>
        )}
        <div className="flex flex-wrap gap-3">
          <Button tone="primary" onClick={() => save(workflow.enabled)}>
            Save changes
          </Button>
          <Button onClick={() => save(!workflow.enabled)}>
            {workflow.enabled ? "Turn off" : "Turn on"}
          </Button>
        </div>
      </div>
      {hook && (
        <div className="mt-7 border-t border-rule pt-5">
          <h3>Start it from another system</h3>
          <p className="mt-1 max-w-prose text-soft">
            Post the input as JSON to <code className="text-ink">{hook.path}</code> with the header{" "}
            <code className="text-ink">X-Routeslip-Signature</code>, an HMAC-SHA256 of the body made
            with this secret:
          </p>
          <code className="mt-2 block break-all">{hook.secret}</code>
        </div>
      )}
    </details>
  );
}
