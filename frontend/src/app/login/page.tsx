"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { useSWRConfig } from "swr";
import { Button, Field, field, Problem } from "@/components/ui";
import { api, ApiError, useApi } from "@/lib/api";

const DEMO = [
  ["Neha", "neha@northline.example", "Operator, starts runs"],
  ["Vikram", "vikram@northline.example", "Approver, decides on them"],
  ["Asha", "asha@northline.example", "Admin, edits workflows and people"],
  ["Imran", "imran@harbour.example", "Admin of a second company"],
] as const;

export default function Login() {
  const router = useRouter();
  const { mutate } = useSWRConfig();
  const { data: health } = useApi<{ demo: boolean }>("/health");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);

  async function signIn(event?: FormEvent, demo?: string) {
    event?.preventDefault();
    setBusy(true);
    setProblem("");
    try {
      const body = demo ? { email: demo, password: "routeslip-demo" } : { email, password };
      await api("/auth/login", "POST", body);
      await mutate(() => true, undefined, { revalidate: false }); // drop the last user's data
      router.push("/");
    } catch (error) {
      setProblem((error as ApiError).message);
      setBusy(false);
    }
  }

  return (
    <main className="grid min-h-dvh lg:grid-cols-[1.1fr_1fr]">
      <section className="flex flex-col justify-between gap-10 bg-cabinet p-8 text-white sm:p-14">
        <p className="text-xl font-extrabold tracking-tight">Routeslip</p>
        <div>
          <h1 className="max-w-lg text-4xl leading-tight sm:text-5xl">
            The paperwork moves by itself until it needs your signature
          </h1>
          <ol className="mt-10 max-w-md rounded-md bg-slip text-ink">
            {[
              ["Document agent", "Read invoice KPM-2291"],
              ["Database agent", "Matched it to PO-7781"],
              ["Rules", "All checks passed"],
            ].map(([who, what]) => (
              <li key={who} className="grid grid-cols-[9rem_1fr] border-b border-rule px-5 py-3">
                <span className="text-soft">{who}</span>
                <span className="font-medium">{what}</span>
              </li>
            ))}
            <li className="grid grid-cols-[9rem_1fr] items-center px-5 py-5">
              <span className="text-soft">You</span>
              <span className="stamp stamp-in justify-self-start text-xl text-approve">Approved</span>
            </li>
          </ol>
        </div>
        <p className="max-w-md text-cabinet-soft">
          Agents read, look up and draft. Nothing is booked or sent until a person has seen it.
        </p>
      </section>
      <section className="flex flex-col justify-center p-8 sm:p-14">
        <div className="w-full max-w-sm">
          <h2 className="text-2xl">Sign in</h2>
          <form onSubmit={signIn} className="mt-5 space-y-4">
            <Field name="Email">
              <input
                className={field}
                type="email"
                autoComplete="username"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
              />
            </Field>
            <Field name="Password">
              <input
                className={field}
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
            </Field>
            <Problem>{problem}</Problem>
            <Button tone="primary" type="submit" disabled={busy} className="w-full">
              Sign in
            </Button>
          </form>
          {health?.demo && (
            <>
              <h3 className="mt-10">Try it with a demo account</h3>
              <ul className="mt-2 divide-y divide-rule border-y border-rule">
                {DEMO.map(([name, address, role]) => (
                  <li key={address}>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => signIn(undefined, address)}
                      className="flex min-h-11 w-full items-center justify-between gap-4 px-1 text-left hover:bg-slip"
                    >
                      <span className="font-semibold">{name}</span>
                      <span className="text-right text-sm text-soft">{role}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      </section>
    </main>
  );
}
