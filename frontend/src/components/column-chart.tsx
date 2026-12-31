"use client";

import { useState } from "react";

interface Column {
  label: string;
  value: number;
}

/** A single-series column chart. Every column is focusable and shows its value on hover. */
export function ColumnChart({
  columns,
  format,
  name,
}: {
  columns: Column[];
  format: (value: number) => string;
  name: string;
}) {
  const [active, setActive] = useState<number | null>(null);
  const max = Math.max(...columns.map((column) => column.value), 1e-9);
  const shown = active === null ? null : columns[active];

  return (
    <figure>
      <figcaption className="flex min-h-7 items-baseline justify-between gap-4">
        <span className="font-semibold">{name}</span>
        <span className="text-soft" aria-live="polite">
          {shown ? (
            <>
              {shown.label}: <b className="text-ink">{format(shown.value)}</b>
            </>
          ) : (
            `Highest day ${format(max)}`
          )}
        </span>
      </figcaption>
      <div
        className="mt-3 flex h-44 items-end border-b border-rule"
        onMouseLeave={() => setActive(null)}
      >
        {columns.map((column, index) => (
          <button
            key={column.label}
            type="button"
            aria-label={`${column.label}: ${format(column.value)}`}
            onMouseEnter={() => setActive(index)}
            onFocus={() => setActive(index)}
            onBlur={() => setActive(null)}
            className="flex h-full flex-1 items-end justify-center px-px outline-offset-0"
          >
            <span
              className={`w-full max-w-6 rounded-t bg-pad ${active !== null && active !== index ? "opacity-45" : ""}`}
              style={{ height: column.value ? `max(3px, ${(column.value / max) * 100}%)` : 0 }}
            />
          </button>
        ))}
      </div>
      <div className="mt-1.5 flex justify-between text-sm text-soft" aria-hidden>
        <span>{columns[0]?.label}</span>
        <span>{columns.at(-1)?.label}</span>
      </div>
    </figure>
  );
}
