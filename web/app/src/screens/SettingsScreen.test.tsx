import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiError } from "../api/port";
import { ApiProvider } from "../app/api-context";
import { SettingsScreen } from "./SettingsScreen";

describe("the settings page", () => {
  // The licence list reads the bundle's manifest; these tests are about the settings.
  beforeEach(() => vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ packages: [], components: [] })))));
  afterEach(() => vi.unstubAllGlobals());

  it("says that the service is rebuilding its job index, and shows nothing while it is not", async () => {
    const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
    const view = () => <ApiProvider api={api}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <SettingsScreen /></QueryClientProvider></ApiProvider>;
    const quiet = render(view());
    expect(await screen.findByText("The workbench service")).toBeTruthy();
    expect(screen.queryByTestId("rebuilding-index")).toBeNull();
    quiet.unmount();
    api.setRebuildingIndex(true);
    render(view());
    expect((await screen.findByTestId("rebuilding-index")).textContent).toBe("The service is rebuilding its " +
      "job index after an unclean stop. Until it finishes, the window can show this page but not jobs or " +
      "projects; no job is lost.");
    expect(await screen.findByText(/it is rebuilding its job index after an unclean stop\. Wait a moment/)).toBeTruthy();
  });

  it("saves the folder for new projects", async () => {
    const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
    render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}>
      <SettingsScreen /></QueryClientProvider></ApiProvider>);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Folder for new projects"), "D:/research");
    await user.click(screen.getByRole("button", { name: "Save the settings" }));
    expect(await screen.findByText("Saved.")).toBeTruthy();
    expect((await api.settings()).projects_root).toBe("D:/research");
  });

  const NOW = Date.parse("2026-11-24T09:00:00Z");
  function setup() {
    const api = new MockWorkbench({ clock: { now: () => NOW } });
    render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}>
      <SettingsScreen /></QueryClientProvider></ApiProvider>);
    return { api, user: userEvent.setup() };
  }
  /** Press Tab until `target` has focus: how a keyboard-only researcher reaches a control. */
  async function tabTo(user: ReturnType<typeof userEvent.setup>, target: HTMLElement) {
    for (let i = 0; i < 60 && document.activeElement !== target; i++) await user.tab();
    expect(document.activeElement).toBe(target);
  }

  it("disables the event boxes while desktop notifications and email are both off", async () => {
    const { user } = setup();
    await user.click(await screen.findByLabelText("Desktop notifications"));
    const boxes = screen.getAllByRole("checkbox", { name: /^A job (finished|failed)/ });
    expect(boxes.map((b) => (b as HTMLInputElement).disabled)).toEqual([true, true]);
    expect(screen.getByText("Turn on desktop notifications or email to choose events.")).toBeTruthy();
  });

  it("enables the event boxes again when desktop notifications are on", async () => {
    const { user } = setup();
    const desktop = await screen.findByLabelText("Desktop notifications");
    await user.click(desktop);
    await user.click(desktop);
    const boxes = screen.getAllByRole("checkbox", { name: /^A job (finished|failed)/ });
    expect(boxes.map((b) => (b as HTMLInputElement).disabled)).toEqual([false, false]);
  });

  it("saves a new port for the next start and says when it applies", async () => {
    const { api, user } = setup();
    const field = await screen.findByLabelText("Service port");
    await user.clear(field);
    await user.type(field, "8790");
    await user.click(screen.getByRole("button", { name: "Save the settings" }));
    expect((await screen.findByRole("status")).textContent?.trim()).toBe("Saved. The new port applies when the workbench " +
      "service restarts; run qcw service restart, or stop and start qcw start.");
    expect((await api.settings()).port).toBe(8790);
  });

  it("refuses a port outside 1 to 65535 before saving", async () => {
    const { user } = setup();
    const field = await screen.findByLabelText("Service port");
    await user.clear(field);
    await user.type(field, "70000");
    expect((screen.getByRole("button", { name: "Save the settings" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("turns the name lookup off, and the service then refuses a lookup", async () => {
    const { api, user } = setup();
    await user.click(await screen.findByLabelText("Look molecule names up in PubChem"));
    await user.click(screen.getByRole("button", { name: "Save the settings" }));
    expect(await screen.findByText("Saved.")).toBeTruthy();
    expect((await api.settings()).name_lookup).toBe(false);
    await expect(api.lookupName("water")).rejects.toMatchObject({ status: 409 });
  });

  it("says plainly what turning the name lookup on sends, and what turning it off does", async () => {
    const { user } = setup();
    const box = await screen.findByLabelText("Look molecule names up in PubChem");
    expect(screen.getByTestId("lookup-notice").textContent).toBe("On: when you choose Look up in PubChem on the " +
      "new-job form, the name you typed is sent to PubChem (NCBI, the US National Library of Medicine) over HTTPS. " +
      "Nothing else is sent: no SMILES string, sketch, structure file, project name or job ID. Turn this off for " +
      "unpublished or restricted work. SMILES strings, sketches and structure files stay on this computer either " +
      "way. The choice applies when you save the settings.");
    await user.click(box);
    expect(screen.getByTestId("lookup-notice").textContent).toContain(
      "Off: no molecule name is sent to PubChem, and the lookup on the new-job form is unavailable.");
  });

  it("changes the name lookup with the keyboard alone", async () => {
    const { api, user } = setup();
    const box = await screen.findByLabelText("Look molecule names up in PubChem");
    await tabTo(user, box);
    await user.keyboard(" ");
    expect((box as HTMLInputElement).checked).toBe(false);
    await tabTo(user, screen.getByRole("button", { name: "Save the settings" }));
    await user.keyboard("{Enter}");
    expect(await screen.findByText("Saved.")).toBeTruthy();
    expect((await api.settings()).name_lookup).toBe(false);
  });

  describe("how the service starts", () => {
    it("applies the start at login or on demand, which the service can set itself", async () => {
      const { api, user } = setup();
      expect((await api.startMode()).mode).toBe("login");
      await user.click(await screen.findByRole("radio", { name: /When needed/ }));
      await user.click(screen.getByRole("button", { name: "Apply" }));
      expect(await screen.findByText("The service now starts when it is needed.")).toBeTruthy();
      expect((await api.settings()).start_mode).toBe("none");
      await user.click(screen.getByRole("radio", { name: /When I log in/ }));
      await user.click(screen.getByRole("button", { name: "Apply" }));
      expect(await screen.findByText("The service now starts when you log in.")).toBeTruthy();
      expect((await api.startMode()).mode).toBe("login");
    });

    it("shows the caveats of each choice, from the service", async () => {
      const { api } = setup();
      const help = (await api.startMode()).help;
      await screen.findByRole("radio", { name: /When the computer starts/ });
      for (const text of Object.values(help)) expect(screen.getByText(text)).toBeTruthy();
      expect(help.boot).toContain("administrator rights");
    });

    it("shows the exact command for the boot start, and never asks for a password or lets Apply run", async () => {
      const { api, user } = setup();
      await user.click(await screen.findByRole("radio", { name: /When the computer starts/ }));
      const control = screen.getByRole("group", { name: "Start the workbench service" });
      const box = within(control).getByRole("note");
      expect(within(box).getByText("Changing the start at boot needs administrator rights.")).toBeTruthy();
      expect(within(box).getByText(/this window never asks for your password/)).toBeTruthy();
      expect(within(box).getByText("sudo qcw service install --at-boot")).toBeTruthy();
      expect((within(control).getByRole("button", { name: "Apply" }) as HTMLButtonElement).disabled).toBe(true);
      // The control has no field that could take a password (the email password has its own fieldset).
      expect(control.querySelectorAll("input[type=password], input[type=text], textarea").length).toBe(0);
      expect(within(control).queryByLabelText(/password/i)).toBeNull();
      expect((await api.settings()).start_mode).toBe("login");
    });

    it("shows the command that removes the boot start when the researcher leaves it", async () => {
      const { api, user } = setup();
      await api.patchSettings({ start_mode: "boot" });
      await user.click(await screen.findByRole("radio", { name: /When I log in/ }));
      expect(screen.getByTestId("boot-command").textContent).toContain("sudo qcw service uninstall --at-boot");
      expect((screen.getByRole("button", { name: "Apply" }) as HTMLButtonElement).disabled).toBe(true);
    });

    it("applies the boot start itself when the service says it can", async () => {
      const { api, user } = setup();
      const real = await api.startMode();
      vi.spyOn(api, "startMode").mockResolvedValue({ ...real, boot_can_be_set_here: true });
      const set = vi.spyOn(api, "setStartMode");
      await user.click(await screen.findByRole("radio", { name: /When the computer starts/ }));
      expect(screen.queryByTestId("boot-command")).toBeNull();
      await user.click(screen.getByRole("button", { name: "Apply" }));
      expect(set).toHaveBeenCalledWith("boot");
    });

    it("shows the service's own reason when it refuses a change", async () => {
      const { api, user } = setup();
      vi.spyOn(api, "setStartMode").mockRejectedValue(new ApiError(409,
        "systemctl --user enable --now qchem-workbench.service failed: no such file"));
      await user.click(await screen.findByRole("radio", { name: /When needed/ }));
      await user.click(screen.getByRole("button", { name: "Apply" }));
      expect((await screen.findByRole("alert")).textContent).toBe(
        "systemctl --user enable --now qchem-workbench.service failed: no such file");
    });

    it("is operated with the keyboard alone, including the command it shows for the boot start", async () => {
      const { api, user } = setup();
      const none = await screen.findByRole("radio", { name: /When needed/ });
      await tabTo(user, screen.getByRole("radio", { name: /When I log in/ }));
      await user.keyboard("{ArrowUp}");
      expect(document.activeElement).toBe(none);
      await user.keyboard("{ArrowDown}{ArrowDown}");
      expect(screen.getByTestId("boot-command").textContent).toContain("sudo qcw service install --at-boot");
      await user.keyboard("{ArrowUp}{ArrowUp}");
      await tabTo(user, screen.getByRole("button", { name: "Apply" }));
      await user.keyboard("{Enter}");
      expect(await screen.findByText("The service now starts when it is needed.")).toBeTruthy();
      expect((await api.settings()).start_mode).toBe("none");
    });
  });
});

describe("the script job switches in Settings", () => {
  beforeEach(() => vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ packages: [], components: [] })))));
  afterEach(() => vi.unstubAllGlobals());

  const open = (api: MockWorkbench) => render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient({ defaultOptions: {
    queries: { retry: false } } })}><SettingsScreen /></QueryClientProvider></ApiProvider>);
  const mock = () => new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });

  it("switches script jobs off and on again", async () => {
    const api = mock();
    open(api);
    const user = userEvent.setup();
    const toggle = await screen.findByRole("switch", { name: "Script jobs" });
    expect((toggle as HTMLInputElement).checked).toBe(true);
    expect(screen.getByText("Lets you run your own PySCF scripts as jobs.")).toBeTruthy();
    await user.click(toggle);
    expect((await api.service()).scripts.script_jobs).toBe("off");
    await vi.waitFor(() => expect((toggle as HTMLInputElement).checked).toBe(false));
    await user.click(toggle);
    expect((await api.service()).scripts.script_jobs).toBe("on");
  });

  it("asks for the approval of agent scripts by default, turns it off, and turns it back on", async () => {
    const api = mock();
    open(api);
    const user = userEvent.setup();
    const toggle = await screen.findByRole("switch", { name: "Ask me to approve scripts my agents submit" });
    expect((toggle as HTMLInputElement).checked).toBe(true);
    await user.click(toggle);
    expect((await api.service()).scripts.agent_script_approval).toBe("off");
    await vi.waitFor(() => expect((toggle as HTMLInputElement).checked).toBe(false));
    await user.click(toggle);
    expect((await api.service()).scripts.agent_script_approval).toBe("on");
  });

  it("disables each switch with the administrator's sentence when the policy file decides it", async () => {
    const api = mock();
    api.policySwitchesScriptsOff = true;
    api.policyForcesAgentApproval = true;
    open(api);
    const jobs = await screen.findByRole("switch", { name: "Script jobs" });
    expect([(jobs as HTMLInputElement).checked, (jobs as HTMLInputElement).disabled]).toEqual([false, true]);
    expect(screen.getByText("Switched off on this computer by its administrator.")).toBeTruthy();
    const approval = screen.getByRole("switch", { name: "Ask me to approve scripts my agents submit" });
    expect([(approval as HTMLInputElement).checked, (approval as HTMLInputElement).disabled]).toEqual([true, true]);
    expect(screen.getByText("Required on this computer by its administrator.")).toBeTruthy();
  });

  it("shows the service's refusal when the approval cannot be turned off", async () => {
    const api = mock();
    open(api);
    const toggle = await screen.findByRole("switch", { name: "Ask me to approve scripts my agents submit" });
    api.policyForcesAgentApproval = true;
    await userEvent.setup().click(toggle);
    expect((await screen.findByRole("alert")).textContent).toContain("cannot be turned off");
  });
});
