# arm64 engine checks by hand

These checks cover what continuous integration cannot show for the arm64 engine and the published images: a real job on an Apple silicon Mac, and the downloads from the GitHub Container Registry (GHCR) on real targets. They need published images, so they run after the first release whose engine image workflow has passed (`RELEASING.md`, step 8). None has run yet, and nothing they would show is claimed here.

Record the date, the machine or target (with its name replaced, as "an Apple silicon Mac" or "a university Slurm cluster"), what was seen, and pass or fail for each. Never record a host name, address or user name.

## On an Apple silicon Mac

| Check | How | Expected | Date | Machine | Outcome |
|---|---|---|---|---|---|
| 1. Download the arm64 image | Remove every local `qcw-engine` image (`docker image ls qcw-engine` and `docker image rm`), then run `qcw engine build` | The command downloads the arm64 cpu image, and the image ID it prints matches the arm64 cpu entry in the release's `engine-images.json` | | | |
| 2. The engine on arm64 | `qcw engine info`, then `docker image inspect --format '{{.Architecture}}' <image>` with the image it names | The architecture is `arm64`, and the GPU line reads "not usable: this engine image has no GPU support; GPU jobs need the gpu image, which is not published for arm64 yet" | | | |
| 3. A real job, compared with x86 | Run a water single point (the molecule of `examples/water-opt-freq.toml` with `task = "single-point"`) and `examples/water-opt-freq.toml`, each with `--device cpu`, then run the same two jobs on an x86-64 computer with the same engine version | Both jobs complete, and each energy matches the x86 energy within 1e-8 Eh. Record each job's time, the image ID in its provenance and the energy differences | | | |

## Registry downloads on remote targets

| Check | How | Expected | Date | Target | Outcome |
|---|---|---|---|---|---|
| 4. A Docker workstation pulls the image | On a Linux workstation with Docker and internet access: `qcw targets add-ssh ws ... --runtime docker`, `qcw targets connect ws`, `qcw targets image build ws`, then `qcw targets show ws` | The workstation runs `docker pull` by digest with no upload from this computer, the image state becomes `ready`, and its image ID is the one the release record gives for the workstation's architecture | | | |
| 5. An Apptainer cluster with internet | On a Slurm cluster with Apptainer whose compute nodes reach ghcr.io: `qcw targets add-slurm hpc ...`, `qcw targets connect hpc`, `qcw targets image build hpc` | The build job runs `apptainer pull` by digest with no upload, the image state becomes `ready` with the release record's image ID as its digest, and a water single point with `--device cpu` completes | | | |
| 6. The fallback without internet | On a cluster whose compute nodes cannot reach ghcr.io (or whose login check finds GHCR unreachable): `qcw targets image build <target>` | The workbench says the target could not reach GHCR and uploads the image from this computer, the build finishes with the state `ready`, and a water single point with `--device cpu` completes | | | |
