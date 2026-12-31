import { describe, expect, it } from "vitest";
import { ago, duration, label, text, usd } from "./format";

describe("format", () => {
  it("describes elapsed time", () => {
    const now = Date.parse("2026-03-10T12:00:00Z");
    expect(ago("2026-03-10T11:59:50Z", now)).toBe("just now");
    expect(ago("2026-03-10T09:00:00Z", now)).toBe("3 h ago");
    expect(ago("2026-03-09T11:00:00Z", now)).toBe("yesterday");
  });

  it("keeps small costs visible", () => {
    expect(usd(0)).toBe("$0");
    expect(usd(0.0042)).toBe("$0.0042");
    expect(usd(12.5)).toBe("$12.50");
  });

  it("writes values for people", () => {
    expect(label("due_date")).toBe("Due date");
    expect(text(118400)).toBe("1,18,400");
    expect(text(null)).toBe("Not given");
    expect(text([])).toBe("None");
    expect(text(false)).toBe("No");
    expect(text({ due_date: "2026-04-11", amount: 910 })).toBe("due date 2026-04-11, amount 910");
    expect(duration(1530)).toBe("1.5 s");
  });
});
