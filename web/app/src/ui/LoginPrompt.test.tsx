import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import type { AuthPromptOut } from "../api/types";
import { PromptList } from "../live/LoginPrompts";
import { LoginPrompt, safeDeviceUrl } from "./LoginPrompt";

const PASSWORD: AuthPromptOut = {
  prompt_id: "p1", target: "hpc", kind: "keyboard_interactive", name: "",
  instructions: "", fields: [{ text: "Password: ", echo: false }],
  host_key: null, device_url: null, requested_by: "cli", created_at: "2026-11-25T10:00:00Z",
  expires_at: "2026-11-25T10:05:00Z",
};

/** The university cluster's sign-in, recorded on 2026-11-26 with its identifiers replaced. */
function fixture(name: string): string {
  // The repository's docs folder, found from the folder the tests run in (web/app or web).
  for (let dir = process.cwd(); dir !== dirname(dir); dir = dirname(dir)) {
    const path = join(dir, "docs", "evidence", name);
    if (existsSync(path)) return readFileSync(path, "utf8");
  }
  throw new Error(`the fixture ${name} was not found`);
}
const clusterLogin = fixture("cluster-login-no-capacity-2026-11-26.txt");

/** The university cluster's device-code message: the recorded lines from "Authenticate at" to "Waiting for user authentication...". */
const DEVICE_TEXT = clusterLogin.split("\n").slice(1, 6).join("\n");
const DEVICE: AuthPromptOut = { ...PASSWORD, prompt_id: "p2", fields: [], instructions: DEVICE_TEXT,
  device_url: "https://cilogon.org/device/?user_code=AAA-BBB-CCC" };

describe("LoginPrompt", () => {
  it("masks a secret field, sends the answer, then clears the field", () => {
    const answer = vi.fn().mockResolvedValue(undefined);
    render(<LoginPrompt prompt={PASSWORD} onAnswer={answer} onCancel={vi.fn()} />);
    const input = screen.getByLabelText("Password:") as HTMLInputElement;
    expect([input.type, input.autocomplete]).toEqual(["password", "off"]);
    expect(document.activeElement).toBe(input);
    fireEvent.change(input, { target: { value: "s3cret" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(answer).toHaveBeenCalledWith("p1", { responses: ["s3cret"] });
    expect(input.value).toBe("");
  });

  it("shows a host key's fingerprint and sends the researcher's decision", () => {
    const answer = vi.fn().mockResolvedValue(undefined);
    const prompt: AuthPromptOut = { ...PASSWORD, kind: "host_key", fields: [],
      host_key: { host: "hpc.example.org", port: 22, algorithm: "ssh-ed25519",
                  fingerprint: "SHA256:abc" } };
    render(<LoginPrompt prompt={prompt} onAnswer={answer} onCancel={vi.fn()} />);
    expect(screen.getByText("SHA256:abc")).toBeTruthy();
    expect(screen.getByText("ssh-ed25519")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Trust this key" }));
    expect(answer).toHaveBeenCalledWith("p1", { accept_host_key: true });
    fireEvent.click(screen.getByRole("button", { name: "Refuse" }));
    expect(answer).toHaveBeenLastCalledWith("p1", { accept_host_key: false });
  });

  it("cancels the login from any prompt", () => {
    const cancel = vi.fn().mockResolvedValue(undefined);
    render(<LoginPrompt prompt={PASSWORD} onAnswer={vi.fn()} onCancel={cancel} />);
    fireEvent.click(screen.getByRole("button", { name: "Cancel login" }));
    expect(cancel).toHaveBeenCalledWith("p1");
  });
});

describe("the university cluster's device-code sign-in", () => {
  it("reads the recorded message's first lines as the device-code text", () => {
    expect(DEVICE_TEXT).toBe("Authenticate at\n-----------------\nhttps://cilogon.org/device/?user_code=AAA-BBB-CCC\n" +
      "-----------------\nWaiting for user authentication...");
  });

  it("shows the URL as text and as a safe link, with no password field", () => {
    const answer = vi.fn().mockResolvedValue(undefined);
    render(<LoginPrompt prompt={DEVICE} onAnswer={answer} onCancel={vi.fn()} />);
    expect(screen.getByText("https://cilogon.org/device/?user_code=AAA-BBB-CCC", { selector: "code" })).toBeTruthy();
    const link = screen.getByRole("link", { name: "Open the sign-in page" }) as HTMLAnchorElement;
    expect([link.getAttribute("href"), link.target, link.rel]).toEqual([
      "https://cilogon.org/device/?user_code=AAA-BBB-CCC", "_blank", "noopener noreferrer"]);
    expect(document.querySelector("input")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "I have signed in" }));
    expect(answer).toHaveBeenCalledWith("p2", { responses: [] });
  });

  it("never links a URL that is not an https address on cilogon.org", () => {
    render(<LoginPrompt prompt={{ ...DEVICE, device_url: "https://cilogon.org.evil.example/device/" }}
      onAnswer={vi.fn()} onCancel={vi.fn()} />);
    expect(screen.queryByRole("link")).toBeNull();
    expect(screen.getByText(/shown as text only/)).toBeTruthy();
  });

  it.each([
    ["https://cilogon.org/device/?user_code=AAA-BBB-CCC", "https://cilogon.org/device/?user_code=AAA-BBB-CCC"],
    ["https://test.cilogon.org/device/", "https://test.cilogon.org/device/"],
    ["http://cilogon.org/device/", null],
    ["javascript:alert(1)", null],
    ["https://user@cilogon.org/", null],
    ["https://cilogon.org:8443/", null],
    ["https://cilogon.org/#x", null],
    ["https://notcilogon.org/", null],
    [null, null],
  ])("checks %s again before it becomes a link", (url, safe) => {
    expect(safeDeviceUrl(url)).toBe(safe);
  });
});

describe("the list of waiting prompts", () => {
  it("keeps what the researcher has typed when the same prompt is read again", () => {
    const props = { onAnswer: vi.fn(), onCancel: vi.fn() };
    const { rerender } = render(<PromptList prompts={[PASSWORD]} {...props} />);
    fireEvent.change(screen.getByLabelText("Password:"), { target: { value: "half-typ" } });
    rerender(<PromptList prompts={[structuredClone(PASSWORD)]} {...props} />);
    expect((screen.getByLabelText("Password:") as HTMLInputElement).value).toBe("half-typ");
  });
});
