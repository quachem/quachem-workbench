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

The snapshot service redirects HTTP to HTTPS. The plain Ubuntu base image has no CA certificates, so apt cannot verify the server's TLS certificate until `ca-certificates` is installed ("No system certificates available"). The image's apt configuration turns off TLS peer verification for `snapshot.ubuntu.com` only, for the one install step, and removes that setting afterwards. apt still checks the archive's signature on `InRelease` with the Ubuntu archive keyring and each package's SHA-256 from the signed indexes, which is the same integrity check apt makes over plain HTTP.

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
