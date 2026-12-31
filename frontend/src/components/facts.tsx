import { label, text } from "@/lib/format";

export function Facts({ values }: { values: Record<string, unknown> }) {
  return (
    <dl className="grid gap-x-6 sm:grid-cols-[max-content_1fr]">
      {Object.entries(values).map(([key, value]) => (
        <div key={key} className="contents">
          <dt className="pt-2 text-soft sm:border-t sm:border-rule sm:py-2">{label(key)}</dt>
          <dd className="border-b border-rule pb-2 font-medium break-words whitespace-pre-wrap sm:border-t sm:border-b-0 sm:py-2">
            {text(value)}
          </dd>
        </div>
      ))}
    </dl>
  );
}
