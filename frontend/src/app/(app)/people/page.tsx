"use client";

import { useState, type FormEvent } from "react";
import { useMe } from "@/components/shell";
import { Button, Field, field, Loading, PageTitle, Problem } from "@/components/ui";
import { api, ApiError, useApi } from "@/lib/api";
import type { Person, Role } from "@/lib/types";

const ROLES: [Role, string][] = [
  ["viewer", "Viewer: sees everything, changes nothing"],
  ["operator", "Operator: starts, retries and cancels runs"],
  ["approver", "Approver: also decides on approvals"],
  ["admin", "Admin: also edits workflows and people"],
];
const BLANK = { name: "", email: "", password: "", role: "operator" as Role };

export default function People() {
  const me = useMe();
  const { data, error, mutate } = useApi<Person[]>("/users");
  const [form, setForm] = useState(BLANK);
  const [problem, setProblem] = useState("");
  if (error) return <Problem>{error.message}</Problem>;
  if (!data) return <Loading />;

  async function attempt(action: () => Promise<unknown>) {
    setProblem("");
    try {
      await action();
      await mutate();
      return true;
    } catch (failure) {
      setProblem((failure as ApiError).message);
      return false;
    }
  }

  async function add(event: FormEvent) {
    event.preventDefault();
    if (await attempt(() => api("/users", "POST", form))) setForm(BLANK);
  }

  return (
    <>
      <PageTitle title="People" />
      <div className="mb-4">
        <Problem>{problem}</Problem>
      </div>
      <div className="grid items-start gap-5 xl:grid-cols-[1fr_24rem]">
        <ul className="divide-y divide-rule rounded-md bg-slip">
          {data.map((person) => (
            <li key={person.id} className="flex flex-wrap items-center gap-4 px-5 py-3.5 sm:px-7">
              <div className="min-w-0 flex-1">
                <p className={`font-semibold ${person.active ? "" : "text-soft line-through"}`}>
                  {person.name}
                </p>
                <p className="truncate text-soft">{person.email}</p>
              </div>
              {person.id === me.id ? (
                <p className="text-soft">You, {person.role}</p>
              ) : (
                <>
                  <select
                    aria-label={`Role of ${person.name}`}
                    className={`${field} w-auto capitalize`}
                    value={person.role}
                    onChange={(event) =>
                      attempt(() =>
                        api(`/users/${person.id}`, "PATCH", { role: event.target.value }),
                      )
                    }
                  >
                    {ROLES.map(([role]) => (
                      <option key={role}>{role}</option>
                    ))}
                  </select>
                  <Button
                    onClick={() =>
                      attempt(() => api(`/users/${person.id}`, "PATCH", { active: !person.active }))
                    }
                  >
                    {person.active ? "Remove access" : "Restore access"}
                  </Button>
                </>
              )}
            </li>
          ))}
        </ul>
        <form onSubmit={add} className="space-y-4 rounded-md bg-slip p-5 sm:p-7">
          <h2 className="text-xl">Add a person</h2>
          <Field name="Name">
            <input
              className={field}
              required
              value={form.name}
              onChange={(event) => setForm({ ...form, name: event.target.value })}
            />
          </Field>
          <Field name="Email">
            <input
              className={field}
              type="email"
              required
              value={form.email}
              onChange={(event) => setForm({ ...form, email: event.target.value })}
            />
          </Field>
          <Field name="First password" hint="At least 10 characters">
            <input
              className={field}
              type="password"
              autoComplete="new-password"
              minLength={10}
              required
              value={form.password}
              onChange={(event) => setForm({ ...form, password: event.target.value })}
            />
          </Field>
          <Field name="Role">
            <select
              className={field}
              value={form.role}
              onChange={(event) => setForm({ ...form, role: event.target.value as Role })}
            >
              {ROLES.map(([role, description]) => (
                <option key={role} value={role}>
                  {description}
                </option>
              ))}
            </select>
          </Field>
          <Button tone="primary" type="submit">
            Add person
          </Button>
        </form>
      </div>
    </>
  );
}
