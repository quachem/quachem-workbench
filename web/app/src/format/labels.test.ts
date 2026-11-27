import { describe, expect, it } from "vitest";
import { HOLD_LABEL } from "./labels";

describe("the words for holds", () => {
  it("calls a rejected job's hold Rejected", () => {
    expect(HOLD_LABEL.rejected).toBe("Rejected");
  });
});
