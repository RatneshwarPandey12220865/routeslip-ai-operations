"use client";

import Link from "next/link";
import { useState } from "react";
import { Empty, field, Loading, PageTitle, Problem, Status, statusName } from "@/components/ui";
import { useApi } from "@/lib/api";
import { when } from "@/lib/format";
import type { Run, RunStatus } from "@/lib/types";

const PAGE = 25;
const FILTERS: RunStatus[] = ["waiting", "running", "failed", "succeeded", "rejected", "cancelled"];

export default function Runs() {
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const query = new URLSearchParams({ limit: String(PAGE), offset: String(page * PAGE) });
  if (status) query.set("status", status);
  if (search) query.set("q", search);
  const { data, error } = useApi<{ total: number; items: Run[] }>(`/runs?${query}`, {
    refreshInterval: 4000,
    keepPreviousData: true,
  });

  return (
    <>
      <PageTitle title="Runs">
        <div className="flex flex-wrap gap-3">
          <input
            type="search"
            aria-label="Search runs"
            placeholder="Search by name or run ID"
            className={`${field} w-64`}
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(0);
            }}
          />
          <select
            aria-label="Status"
            className={`${field} w-auto`}
            value={status}
            onChange={(event) => {
              setStatus(event.target.value);
              setPage(0);
            }}
          >
            <option value="">Any status</option>
            {FILTERS.map((value) => (
              <option key={value} value={value}>
                {statusName(value)}
              </option>
            ))}
          </select>
        </div>
      </PageTitle>
      <Problem>{error?.message}</Problem>
      {!data ? (
        !error && <Loading />
      ) : data.items.length === 0 ? (
        <div className="rounded-md bg-slip">
          <Empty title="No runs match">
            Change the filters, or start a run from the Workflows page.
          </Empty>
        </div>
      ) : (
        <>
          <ul className="divide-y divide-rule rounded-md bg-slip">
            {data.items.map((run) => (
              <li key={run.id}>
                <Link
                  href={`/runs/${run.id}`}
                  className="grid gap-x-6 gap-y-1 px-5 py-3.5 hover:bg-pad-wash/50 md:grid-cols-[1fr_12rem_9rem_11rem] md:items-center"
                >
                  <span className="min-w-0">
                    <span className="block truncate font-semibold">{run.subject}</span>
                    {run.error && (
                      <span className="block truncate text-sm text-reject">{run.error}</span>
                    )}
                  </span>
                  <span className="text-soft">{run.workflow_name}</span>
                  <span className="text-soft">{when(run.created_at)}</span>
                  <span>
                    <Status value={run.status} />
                  </span>
                </Link>
              </li>
            ))}
          </ul>
          {data.total > PAGE && (
            <nav aria-label="Pages" className="mt-4 flex items-center justify-between text-soft">
              <button
                type="button"
                className="min-h-10 underline disabled:no-underline disabled:opacity-40"
                disabled={page === 0}
                onClick={() => setPage(page - 1)}
              >
                Newer
              </button>
              {page * PAGE + 1} to {Math.min((page + 1) * PAGE, data.total)} of {data.total}
              <button
                type="button"
                className="min-h-10 underline disabled:no-underline disabled:opacity-40"
                disabled={(page + 1) * PAGE >= data.total}
                onClick={() => setPage(page + 1)}
              >
                Older
              </button>
            </nav>
          )}
        </>
      )}
    </>
  );
}
