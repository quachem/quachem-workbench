# arm64 engine inputs

Task 1 of `docs/superpowers/plans/2026-12-04-arm64-engine.md` checks the inputs the arm64 engine image depends on before anything is built from them. The checks ran on 8 December 2026 from an x86-64 Windows host with Docker 29.5.2 and uv 0.13.9.

## Ubuntu packages for arm64

The snapshot service refuses the `ubuntu-ports` archive. It returned 503 on 4 December 2026, and on 8 December 2026 it returned 401 for every snapshot time tried, including one from 2024:

```text
$ curl -sSL -o /dev/null -w "%{http_code}\n" http://snapshot.ubuntu.com/ubuntu-ports/20261124T000000Z/dists/noble/InRelease
401
$ curl -sSL -o /dev/null -w "%{http_code}\n" http://snapshot.ubuntu.com/ubuntu-ports/20240601T000000Z/dists/noble/InRelease
401
```

The snapshot of the primary archive, which the amd64 image already uses, also serves the arm64 indexes and packages. Its signed `InRelease` lists every Launchpad architecture, and its pool holds the arm64 `.deb` files:

```text
$ curl -sSL https://snapshot.ubuntu.com/ubuntu/20261124T000000Z/dists/noble/InRelease | grep ^Architectures
Architectures: amd64 arm64 armhf i386 ppc64el riscv64 s390x
$ curl -sSL -o /dev/null -w "%{http_code} %{size_download}\n" https://snapshot.ubuntu.com/ubuntu/20261124T000000Z/pool/main/p/python3-defaults/python3_3.12.3-0ubuntu2.1_arm64.deb
200 23004
$ curl -sSL -o /dev/null -w "%{http_code} %{size_download}\n" https://snapshot.ubuntu.com/ubuntu/20261124T000000Z/pool/main/p/python3.12/python3.12_3.12.3-1ubuntu0.17_arm64.deb
200 650732
```

The arm64 image therefore takes its Ubuntu packages from the same snapshot URL and time as the amd64 image, so the pinning is unchanged. apt resolves the arm64 versions on an x86-64 host through multiarch, with no emulation:

```text
$ docker run --rm ubuntu@sha256:b7521181b30c566b297c6b60a0a59124213353c05552c67c76285ffef2866486 bash -c '...
    dpkg --add-architecture arm64; apt-get update; apt-cache policy python3:arm64 ...'
python3=3.12.3-0ubuntu2.1
python3-venv=3.12.3-0ubuntu2.1
ca-certificates=20260816ubuntu0.24.04.2   (Architecture: all)
```

These are the same versions as `container/engine/apt-packages.txt` for amd64.

The snapshot service redirects HTTP to HTTPS, and the plain Ubuntu base image has no CA certificates until `ca-certificates` is installed ("No system certificates available").

On 9 December 2026 the snapshot service answered 500, 502 or 503 to most requests for hours, and CI failed on both architectures even with apt retrying each file eight times and the index update five times. A sample from this machine:

```text
$ for i in 1 2 3 4 5; do curl -sS -o /dev/null -w "%{http_code} " .../dists/noble/InRelease; curl -sS -o /dev/null -w "%{http_code}
" .../dists/noble-updates/main/binary-amd64/Packages.gz; done
500 502
200 503
200 502
200 502
200 500
```

The build therefore reads no package index. `scripts/apt-debs.sh` writes the exact `.deb` files of each base's install with their SHA-256 from the snapshot's signed indexes (`container/engine/apt-debs-*.txt`), and `container/engine/os-packages.sh` downloads each file from the snapshot's pool, Launchpad (`https://launchpad.net/ubuntu/+archive/primary/+files/<file>`, which serves both amd64 and arm64 files) or the live archive's pool, and `apt-helper` refuses any file whose SHA-256 differs. TLS peer verification is off for the snapshot and Launchpad hosts during that step only, and the pinned SHA-256 carries the integrity check.

## Python packages for aarch64

```text
$ python -m uv pip compile container/engine/requirements.txt --generate-hashes --python-version 3.12 --python-platform aarch64-manylinux_2_39 --no-header -o aarch64.lock
error: No solution found when resolving dependencies
  cause: Because gpu4pyscf-cuda12x==1.9.2 has no wheels with a matching platform tag (e.g., `manylinux_2_39_aarch64`) and you require gpu4pyscf-cuda12x==1.9.2, we can conclude that your requirements are unsatisfiable.

hint: Wheels are available for `gpu4pyscf-cuda12x` (v1.9.2) on the following platforms: `manylinux_2_17_x86_64`, `manylinux2014_x86_64`
```

With the two GPU4PySCF lines removed, the rest resolves for aarch64. Compared with the amd64 lock, the result leaves out the two GPU4PySCF packages and `packaging`, and differs only in `regex`, which moved to a newer release because this compile had no lock to prefer; the lock compiled in Task 2 keeps the pinned version.

## The arm64 CPU base image

```text
$ docker buildx imagetools inspect ubuntu:24.04
Digest:    sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391
$ docker buildx imagetools inspect ubuntu:24.04 --raw   (arm64 entry)
sha256:0441d7a15b4d567b3e581c598cea45bd2f38cb2834c3b706550c8bebf075064f {'architecture': 'arm64', 'os': 'linux', 'variant': 'v8'}
```

The index `ubuntu:24.04@sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391` has an arm64 manifest, built 2026-11-20 from `https://git.launchpad.net/cloud-images/+oci/ubuntu-base` at revision `0816ddea57d8625393c41dbcb72a88bd8531c752`. Its licence terms are recorded in `docs/decisions.md`, "Dependency licences".

## The first arm64 engine test runs in CI

The `engine image` workflow builds the cpu and cpu-full images on GitHub's `ubuntu-26.04-arm` runner and runs the engine tests that need no GPU.

- The first run that built ([run 48264911524](https://github.com/quachem/quachem-workbench/actions/runs/48264911524)) gave 243 passed and 2 failed. Both failures were tests that expected GPU4PySCF, which the cpu images leave out: the engine-versions check and the solvent-table comparison with GPU4PySCF's own table. No numerical test failed, so no tolerance changed.
- With those tests made variant-aware, [run 48283689302](https://github.com/quachem/quachem-workbench/actions/runs/48283689302) passed on 9 December 2026: 245 passed, 9 skipped, 1 xfailed (the known one) on the cpu image, 25 passed and 7 skipped in the image tests of the cpu-full image, and the layer check found the core and add-on layers identical in both images. The job took 19 minutes with 115 GB free for Docker after freeing disk.
- In the same run the amd64 job passed in 38 minutes: 251 passed, 3 skipped, 1 xfailed on the gpu image without a GPU, the image tests of cpu-full (25 passed) and gpu-full (30 passed), and the layer check across cpu, gpu, cpu-full and gpu-full.
