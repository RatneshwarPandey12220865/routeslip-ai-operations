"use client";

import { ColumnChart } from "@/components/column-chart";
import { Empty, Loading, PageTitle, Problem } from "@/components/ui";
import { useApi } from "@/lib/api";
import { usd } from "@/lib/format";
import type { Usage } from "@/lib/types";

const day = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short" });

export default function Costs() {
  const { data, error } = useApi<Usage>("/usage");
  if (error) return <Problem>{error.message}</Problem>;
  if (!data) return <Loading />;
  const used = data.budget_usd ? Math.min(1, data.month_usd / data.budget_usd) : 1;

  return (
    <>
      <PageTitle title="Costs" />
      {data.estimated && (
        <p className="mb-5 max-w-prose text-soft">
          These are estimates. The offline model is free, so tokens are worked out from text length
          and priced at Claude Opus 5.6 rates to show what the same work would cost.
        </p>
      )}
      <div className="grid gap-5 xl:grid-cols-[1fr_20rem]">
        <section className="rounded-md bg-slip p-5 sm:p-7">
          <ColumnChart
            name="Model cost per day, last 30 days"
            format={usd}
            columns={data.daily.map((item) => ({ label: day(item.date), value: item.cost_usd }))}
          />
        </section>
        <section className="rounded-md bg-slip p-5 sm:p-7">
          <h2 className="text-lg">This month</h2>
          <p className="mt-2 text-4xl font-bold">{usd(data.month_usd)}</p>
          <p className="mt-1 text-soft">of a {usd(data.budget_usd)} budget</p>
          <div className="mt-4 h-2.5 rounded-full bg-pad-wash">
            <div
              className={`h-full rounded-full ${used >= 0.8 ? "bg-wait" : "bg-pad"}`}
              style={{ width: `max(${used * 100}%, 0.6rem)` }}
            />
          </div>
          <p className="mt-4 text-sm text-soft">
            When the budget is used up, steps that need the model stop with an error and can be
            retried later.
          </p>
        </section>
        <section className="overflow-x-auto rounded-md bg-slip xl:col-span-2">
          {data.workflows.length === 0 ? (
            <Empty title="No model use in the last 30 days" />
          ) : (
            <table className="w-full min-w-xl text-right tabular-nums">
              <thead>
                <tr className="border-b border-rule text-soft">
                  <th className="px-5 py-3 text-left font-medium sm:px-7">Workflow</th>
                  <th className="px-4 py-3 font-medium">Runs</th>
                  <th className="px-4 py-3 font-medium">Tokens read</th>
                  <th className="px-4 py-3 font-medium">Tokens written</th>
                  <th className="px-4 py-3 font-medium">Cost per run</th>
                  <th className="px-5 py-3 font-medium sm:px-7">Cost</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-rule">
                {data.workflows.map((row) => (
                  <tr key={row.name}>
                    <th className="px-5 py-3 text-left font-semibold sm:px-7">{row.name}</th>
                    <td className="px-4 py-3">{row.runs}</td>
                    <td className="px-4 py-3">{row.input_tokens.toLocaleString("en-IN")}</td>
                    <td className="px-4 py-3">{row.output_tokens.toLocaleString("en-IN")}</td>
                    <td className="px-4 py-3">{usd(row.cost_usd / row.runs)}</td>
                    <td className="px-5 py-3 font-semibold sm:px-7">{usd(row.cost_usd)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      </div>
    </>
  );
}
