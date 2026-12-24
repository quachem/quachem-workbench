# Set up a cluster from its address

Status: design, 2026-12-24. The researcher enters an address and a user name, signs in, and gets proposed settings in plain words to edit and accept. The rules are fixed; no AI model takes part.

## The flow

1. The researcher gives a name, an address and a user name. The workbench keeps a **cluster setup** in memory (it is not a target and takes no jobs) and starts the existing sign-in.
2. After the sign-in the workbench runs the read-only checks below over that login, one at a time.
3. The workbench shows a proposal: one value and one sentence of reason per setting, and the options it found.
4. If the researcher asks for it, the workbench shows a test-job script and submits it when the researcher presses the button.
5. The researcher accepts. The workbench creates an ordinary Slurm target, keeps the login open, and the target's page offers the existing environment setup.

## Checks

Each check has its own time limit and a list of alternatives. A check that finds nothing records "unknown" with the reason, and the next check runs.

| Check | First | Then | Time limit |
|---|---|---|---|
| Slurm | `scontrol show config` (named keys only) | `sbatch --version` | 20 s |
| Accounts | `sacctmgr show assoc` for the user | `sshare -U`, then `sbatch --test-only` without an account | 20 s each |
| Partitions | `sinfo` | the partition rules below | 20 s |
| Partition rules | `scontrol show partition` | none: `sinfo` alone is enough | 20 s |
| QOS limits (optional) | `sacctmgr show qos` | none | 20 s |
| Groups (optional) | `id -Gn` | none | 20 s |
| Folders | home, `$SCRATCH`, `~/scratch`, `/scratch/$USER`, `$PROJECT`, `~/project`, `~/projects/*`, `$WORK`, `~/work`: exists, writable, free space | home alone | 30 s |
| Quota (optional) | `quota -s` | `diskusage_report` | 20 s |
| Software | the existing environment check | `python3` alone | 120 s, 20 s |
| Containers (optional) | `srun --help` for Pyxis, with the tools the login probe found | none | 20 s |

`sbatch --test-only` submits nothing.

## How each setting is decided

- **Account.** One account is proposed. With several, the researcher chooses; none is preselected. With none, the field is empty and the reason says whether Slurm accepts jobs without one.
- **Partition.** The default (starred) partition, if it is up and open to the account. Without one, a single usable partition is proposed, and with several the researcher chooses.
- **Time limit.** The workbench's 24 hours, or the shortest limit of the partition, the account and its QOS when that is less.
- **CPUs and memory.** The workbench's 8 CPUs and 16 GB. When no node that is up has both, the largest node's CPUs, and 90% of its memory.
- **GPUs.** GPU4PySCF needs compute capability 7.0 (`core/gpu.py`). A supported model in the proposed partition gives one GPU per job. A supported model in another partition is an option. An older, unknown or non-NVIDIA model gives CPU jobs with the reason. `shard:` entries are slices of GPUs that are already counted, so they are ignored.
- **Folder.** `<folder>/qcw` in the first scratch folder that exists, is writable and has 5 GB free, then home, then project folders. A variable that names a missing folder is never proposed.
- **Software.** Runtime `cluster` and setup `cluster`. If the site's packages cannot make a working environment and the uv setup can, uv is proposed with the reason.

Values marked provisional elsewhere stay provisional, and 5 GB and 90% are provisional too.

## The test job

The job asks for 1 CPU, 2 minutes and 500 MB, and one GPU when the settings use GPUs. Its script runs the environment check on the node, tries github.com and pypi.org, and lists the GPUs. Before it is submitted, the workbench asks Slurm with `sbatch --test-only` whether it accepts the full settings.

The request that submits it carries the SHA-256 of the script that was shown, and the service refuses another script. The workbench reads the result through the target's poll gate, so no more often than every two minutes. A refusal shows a plain sentence, Slurm's own message and the next alternative, such as another account or partition.

## API and command line

| Operation | Command |
|---|---|
| `GET /cluster-setups`, `GET /cluster-setups/{name}` | `qcw targets discover list`, `show` |
| `POST /cluster-setups` | `qcw targets discover start NAME --host H --user U` |
| `POST /cluster-setups/{name}/connect` | `qcw targets discover connect` |
| `POST /cluster-setups/{name}/check` | `qcw targets discover check` |
| `POST /cluster-setups/{name}/proposal` | `qcw targets discover show` with settings, such as `--account` |
| `POST /cluster-setups/{name}/test-script` | `qcw targets discover test --show` |
| `POST /cluster-setups/{name}/test` | `qcw targets discover test`, which asks first, or `--submit SHA256` |
| `POST /cluster-setups/{name}/accept` | `qcw targets discover accept` |
| `DELETE /cluster-setups/{name}` | `qcw targets discover cancel` |

A request sends only the settings it changes; the proposal fills the rest. The time limit, size and GPUs follow the account and partition it names. A setting that waits for a choice gives 422 until the request holds it. Every command has `--json` (schemas `qcw.cluster-setup.v1`, `qcw.cluster-setups.v1` and `qcw.test-script.v1`).

A `cluster-setup` event follows every change of a setup.

A request with an actor label can read a setup, its proposal and its test script. It cannot start, sign in, check, test, accept or cancel one, because each of these uses the researcher's login or ends it. A new target cannot take the name of an open setup, so nobody can take over its login that way.

## Screens

```
Add a target
 (o) Slurm cluster: find the settings for me   ( ) Enter the settings myself
 Name [ hpc ]  Address [ hpc.example.org ]  Your user name there [ you ]
 [ Connect and look ]

Signing in: the existing prompt
Looking at the cluster:  Slurm: found  Accounts: found  Partitions: looking ...

Proposed settings
 Account to charge   ( ) def-lee  ( ) rrg-lee        Choose one: ...
 Partition           [ compute v ]                   It is the cluster's default partition.
 Folder              [ /home/you/scratch/qcw ]       It exists, you can write to it ...
 ...
 > What the workbench checked
 [ Show the test job ]   [ Save this cluster ]
 Something is missing: [ text for the cluster's support ] [ Copy ]
```

## The support report

When something needed is missing, or the test job was refused, the workbench writes a short plain text: what Quachem is, what is missing, what was found, Slurm's own message, and the questions to ask. It names no user, host, home folder or environment variable, and Slurm's message has the user name and home folder replaced.

## Limits

- A setup is lost when the service stops; the researcher enters the address again.
- Free space comes from `df`. A personal quota can be smaller, and the reason says so.
- The checks do not read job-submit plugins, so only the test job shows a site rule that they enforce.
