export type Role = "viewer" | "operator" | "approver" | "admin";
export type RunStatus =
  | "queued"
  | "running"
  | "waiting"
  | "succeeded"
  | "rejected"
  | "failed"
  | "cancelled";

export interface Me {
  id: string;
  name: string;
  email: string;
  role: Role;
  tenant: string;
  permissions: string[];
}

export interface InputSpec {
  name: string;
  label: string;
  kind: "text" | "long_text" | "number" | "date" | "email";
  required: boolean;
  sample: string;
}

export interface Step {
  key: string;
  type: string;
  title: string;
  when?: unknown;
  unattended?: boolean;
}

export interface Definition {
  subject: string;
  inputs: InputSpec[];
  steps: Step[];
}

export interface Workflow {
  id: string;
  key: string;
  name: string;
  description: string;
  definition: Definition;
  version: number;
  enabled: boolean;
  updated_at: string;
}

export interface Run {
  id: string;
  workflow_id: string;
  workflow_name: string;
  workflow_version: number;
  subject: string;
  status: RunStatus;
  trigger: string;
  error: string | null;
  started_by: string | null;
  created_at: string;
  finished_at: string | null;
}

export interface Attempt {
  step_key: string;
  agent: string;
  attempt: number;
  status: "running" | "succeeded" | "failed";
  output: Record<string, unknown>;
  error: string | null;
  model: string | null;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  estimated: boolean;
  duration_ms: number;
  started_at: string;
}

export interface Approval {
  id: string;
  run_id: string;
  step_key: string;
  title: string;
  reason: string;
  facts: Record<string, unknown>;
  draft: Record<string, unknown>;
  status: "pending" | "approved" | "rejected" | "withdrawn";
  note: string;
  decided_by: string | null;
  created_at: string;
  decided_at: string | null;
}

export interface InboxItem extends Approval {
  workflow_name: string;
  subject: string;
  started_by_me: boolean;
}

export interface Email {
  step_key: string;
  recipient: string;
  subject: string;
  body: string;
  status: string;
}

export interface RunDetail extends Run {
  definition: Definition;
  input: Record<string, unknown>;
  attempts: Attempt[];
  approvals: Approval[];
  emails: Email[];
  people: Record<string, string>;
}

export interface Usage {
  budget_usd: number;
  month_usd: number;
  estimated: boolean;
  daily: { date: string; cost_usd: number }[];
  workflows: {
    name: string;
    cost_usd: number;
    input_tokens: number;
    output_tokens: number;
    runs: number;
  }[];
}

export interface AuditEvent {
  seq: number;
  at: string;
  actor: string;
  action: string;
  target: string;
  detail: Record<string, unknown>;
  hash: string;
}

export interface EvalRun {
  id: string;
  model: string;
  scores: { extract: number; classify: number; cost_usd: number };
  cases: {
    task: string;
    name: string;
    passed: boolean;
    misses: Record<string, { expected: string | null; found: string | null }>;
  }[];
  created_at: string;
}

export interface Person {
  id: string;
  email: string;
  name: string;
  role: Role;
  active: boolean;
}
