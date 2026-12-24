// The demonstration of setting up a cluster from its address: what the stand-in login node says,
// and the proposal, test script and test job that follow from it.
import type { ClusterSettings, ClusterSetupOut, ClusterTestOut, SetupProposalOut } from "../types";

export const NO_TEST: ClusterTestOut = { state: "none", message: "", slurm_id: null, slurm_message: null,
  alternative: null, findings: [], missing: [], submitted_at: null, next_check_at: null };

const CHECKS: [string, string, boolean, string][] = [
  ["slurm", "Slurm", false, "scontrol"], ["accounts", "Accounts", false, "sacctmgr"],
  ["partitions", "Partitions", false, "sinfo"], ["partition_rules", "Partition rules", false, "scontrol"],
  ["qos", "QOS limits", true, "sacctmgr"], ["groups", "Groups", true, "id"], ["folders", "Folders", false, "df"],
  ["quota", "Quota", true, ""], ["containers", "Containers", true, "srun"],
  ["software", "Python and PySCF", false, "environment check"],
];

export function demoChecks(done: boolean): ClusterSetupOut["checks"] {
  return CHECKS.map(([id, label, optional, source]) => !done
    ? { id, label, optional, state: "waiting", source: null, reason: "" }
    : source ? { id, label, optional, state: "known", source, reason: "" }
      : { id, label, optional, state: "unknown", source: null, reason: "quota: it printed nothing. diskusage_report: command not found." });
}

export function demoProposal(user: string, chosen: ClusterSettings): SetupProposalOut {
  const gpu = chosen.partition === "gpu";
  const set = (key: string, label: string, value: string | number | null, reason: string,
    options: SetupProposalOut["settings"][number]["options"] = [], needs_choice = false) =>
    ({ key, label, value, reason, options, needs_choice });
  return {
    settings: [
      set("account", "Account to charge", null, "You have 2 accounts on this cluster, and the choice decides who is charged.",
        [{ value: "def-lee", label: "def-lee", also: {} }, { value: "rrg-lee", label: "rrg-lee", also: {} }], true),
      set("partition", "Partition", "compute", "It is the cluster's default partition, and it is open to you.",
        [{ value: "compute", label: "compute: 40 nodes running, up to 64 CPUs and 250 GB per node", also: {} },
          { value: "gpu", label: "gpu: 8 nodes running, up to 48 CPUs and 480 GB per node, a100", also: {} }]),
      set("remote_root", "The workbench's folder there", `/home/${user}/scratch/qcw`, "The scratch folder exists, you can write to it, and it has 2,100 GB free."),
      set("time_limit", "Time limit per job", gpu ? "12:00:00" : "24:00:00", gpu ? "The partition stops jobs after 12 hours." : "It is the workbench's own default, and the partition allows it."),
      set("cpus_per_job", "CPUs per job", 8, "It is the workbench's own default, and the nodes have as many."),
      set("mem_per_job", "Memory per job", "16G", "It is the workbench's own default, and the nodes have as much."),
      set("gpus_per_job", "GPUs per job", gpu ? 1 : 0, gpu ? "The partition has a100 GPUs, which GPU4PySCF supports." : "This partition has no GPUs, so jobs use CPUs.",
        gpu ? [] : [{ value: 1, label: "Use the a100 GPUs of partition gpu", also: { partition: "gpu", gpu_type: "a100" } }]),
      set("gpu_type", "GPU type", gpu ? "a100" : null, gpu ? "It is the model in this partition." : "Jobs ask for no GPU."),
      set("setup", "Python and PySCF", "cluster", "The cluster has a python module and its own packages.",
        [{ value: "cluster", label: "The cluster's own python module and packages", also: {} }, { value: "uv", label: "uv with its own Python", also: {} }]),
      set("max_concurrent", "Jobs at once", 4, "It is the workbench's own default: at most this many of your jobs are with Slurm at once."),
    ],
    missing: [], notes: [],
  };
}

export function demoScript(user: string, settings: ClusterSettings): string {
  return ["#!/bin/bash", "#SBATCH --job-name=qcw-setup-test", "#SBATCH --cpus-per-task=1", "#SBATCH --time=00:02:00",
    "#SBATCH --mem=500M", `#SBATCH --partition=${settings.partition ?? "compute"}`, `#SBATCH --account=${settings.account}`,
    `#SBATCH --output=/home/${user}/scratch/qcw/setup-test/test-%j.out`, "echo qcw_test=started", "python3 --version",
    "echo qcw_test=finished", ""].join("\n");
}

/** A stand-in for the script's SHA-256: 64 hexadecimal digits that differ when the text does. */
export function demoHash(text: string): string {
  let h = 2166136261;
  for (const c of text) h = Math.imul(h ^ c.charCodeAt(0), 16777619) >>> 0;
  return h.toString(16).padStart(8, "0").repeat(8);
}
