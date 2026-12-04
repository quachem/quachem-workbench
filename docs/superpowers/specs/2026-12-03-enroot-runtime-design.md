# Pyxis and enroot runtime for Slurm targets

Some university Slurm clusters run containers with Pyxis and enroot (`srun --container-image=<file>.sqsh`) and do not offer Apptainer. This design adds `enroot` as a container runtime for Slurm targets, alongside `apptainer`. It rests on six probe runs on such a cluster on 2 and 3 December 2026 (Slurm 26.05.6, enroot 4.2.1), recorded as evidence in `docs/evidence/2026-12-03-pyxis-enroot-probes/` with the user, host and path names replaced.

## What the probes showed

- The login node has no `enroot` or `mksquashfs`. The compute nodes have both, and `srun` offers the Pyxis options.
- `enroot import` fails on the compute nodes (`enroot-aufs2ovlfs: failed to set capabilities`), so the workbench does not use it. Packing a flat root filesystem with `mksquashfs -all-root` on a compute node works and takes seconds for a small image.
- The site's task prolog runs inside the container and needs `/etc/slurm` mounted and `bash` in the image.
- enroot mounts the entries of the image's `/etc/fstab`, so the file must be empty.
- enroot sets the image's environment from its `/etc/environment`, and the job's own environment passes into the container.
- `--container-readonly` keeps the image read-only while `/tmp` (a private tmpfs) and mounted folders stay writable. `--container-unshare=net` leaves only the loopback interface. `--container-workdir` sets the working folder.
- When the container fails to start, Pyxis prints an error and then runs the command on the node itself. A job must therefore check that it runs inside the engine image.
- One SSH connection carries several exec channels in turn and at once, and SFTP, so the workbench's connection works unchanged.
- The job's `/tmp` is a large local disk (`SLURM_TMPDIR=/tmp`).

## Target settings

- `RemoteConfig.runtime` becomes `Literal["apptainer", "docker", "enroot"]`. A Slurm target accepts `apptainer` or `enroot`; an SSH workstation keeps `docker` or `apptainer` and refuses `enroot`.
- `isolate_network` keeps its meaning: with `enroot` it adds `--container-unshare=net`.
- `image` may name an existing `.sqsh` file on the cluster, as it may name a SIF for Apptainer.
- `qcw targets add-slurm` gains `--runtime apptainer|enroot` (default `apptainer`). The web form's Container runtime choice shows for Slurm targets too, with the options "Apptainer" and "Pyxis and enroot".
- Changing the runtime of a target with open jobs stays refused, as for any setting that moves jobs.

## The engine image

The upload and build follow the Apptainer path (`remote/images.py`): local free-space check, upload with SHA-256 check over the interactive login, a Slurm build job, `sacct` polling through the shared poll gate, cancel, resume after a restart, and the ready record with the file's SHA-256 and stat.

What differs:

- **The upload is a flat root filesystem.** Locally, `docker create` makes a stopped container from the engine image, `docker export` writes its filesystem as one tar with no layers, and `docker rm` removes the container. The image's environment (`docker image inspect --format '{{json .Config.Env}}'`) goes with it as `qcw-engine-<stem>.env`, one `NAME=value` per line, checked against the plain-value pattern.
- **The build job** (same Slurm resources as the Apptainer build) unpacks the tar into `${SLURM_TMPDIR:-/tmp}/qcw-image-<token>`, empties `etc/fstab`, writes the environment file to `etc/environment`, writes the Docker image ID to `qcw-image` at the root, creates the mount points `bundle` and `cache`, runs `mksquashfs <root> <sqsh>.partial -noappend -all-root -comp zstd -processors <cpus>`, and then renames the partial file and writes the `.digest` file as the Apptainer build does. It removes the unpacked folder and the uploaded tar in every case. When `mksquashfs` is missing on the node, the job exits with a distinct code and the image state says "mksquashfs is not on the compute node".
- **Names:** `<root>/images/qcw-engine-<12 hex>.sqsh` and `.sqsh.digest`; the upload is `qcw-engine-<12 hex>.rootfs.tar`.
- `hub.image_path` returns the `.sqsh` path for `enroot` as it returns the SIF for `apptainer`, so the probe's stat and digest reading work unchanged.

## The job script

For `enroot`, the job body's container line is:

```
srun --container-image=<sqsh> --container-mounts=<mounts> --container-workdir=/bundle \
  --container-readonly --no-container-mount-home --no-container-remap-root \
  [--container-unshare=net] \
  /bin/sh -c 'grep -qx <digest> /qcw-image 2>/dev/null || { echo "The job did not start inside the engine image." >&2; exit 97; }; exec python -m qchem_workbench.runner /bundle'
```

- `<mounts>` is `<jobdir>:/bundle,<root>/cache:/cache`, with `/etc/slurm` first when the folder exists on the node (the script tests for it).
- `OMP_NUM_THREADS`, `QCW_IMAGE_REFERENCE` and `QCW_IMAGE_DIGEST` are exported in the script before `srun`, so they reach the container.
- GPU jobs keep the `--gres` request. enroot's NVIDIA hook passes the allocated GPUs; this is not yet tested on a cluster with supported GPUs, and the guide says so.
- Exit code 97 is recorded as the failure "The container did not start, so the job ran outside the engine image. The Slurm output names the reason." Every value in the line goes through `_plain`, as now.

## Target check and messages

- The probe's tool list adds `enroot`, `srun` and `mksquashfs`. They are reported, not required, because the login node may lack them while compute nodes have them.
- Messages and help that say Apptainer or SIF name the runtime in use.

## Free space

The remote check before upload stays `df -Pk` with room for twice the archive plus 1 GiB. The guide recommends `df` over site scripts such as `diskusage_report`.

## Testing

- Unit tests pin the enroot job line (mounts, read-only, network, the image check and exit code 97), the build script (fstab, environment, marker, mksquashfs, clean-up, the missing-tool exit), the runtime validation (enroot only for Slurm), the CLI option and the web form's choice, and the export-based upload with the environment file.
- The containerised Slurm test cluster gains `squashfs-tools` and an `srun` container shim, so its tests run the real enroot build script with real `mksquashfs` and check the argv a job's `srun` receives, as the Apptainer shim does now.
- A manual check on a Pyxis cluster, recorded as evidence: build the real engine image, run a water single point and an optimisation with frequencies, and compare the energies with the same jobs run locally.

## Documented limits

- Old engine images are not deleted, as with Apptainer; a new engine version adds a file of about 4–5 GB.
- GPUs through enroot are untested until a cluster with supported GPUs is available.
- A site whose compute nodes lack `mksquashfs` cannot build the image; the state says so.
