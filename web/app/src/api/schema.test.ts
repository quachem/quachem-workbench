// @vitest-environment node
import { readFileSync } from "node:fs";
import openapiTS, { astToString } from "openapi-typescript";
import { describe, expect, it } from "vitest";

const OPENAPI = new URL("../../../../docs/api/openapi.json", import.meta.url);

describe("the generated API types", () => {
  it("match docs/api/openapi.json (run npm run gen:api after the contract changes)", async () => {
    const generated = astToString(await openapiTS(OPENAPI));
    const committed = readFileSync(new URL("./schema.d.ts", import.meta.url), "utf8");
    expect(committed.endsWith(generated)).toBe(true);
  });
});
