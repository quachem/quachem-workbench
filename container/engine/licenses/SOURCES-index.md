# Sources and licences of this engine image

This image is the Quachem engine, built from `container/engine/Dockerfile` in https://github.com/quachem/quachem-workbench. The image's label `org.opencontainers.image.revision` names the commit, and the Dockerfile at that commit rebuilds the image. Every download in the build is fetched by git commit or checked against a pinned SHA-256, the base images are pinned by digest, the Ubuntu packages come from a fixed snapshot and the Python packages install from hashed locks. You can rebuild the image with your own version of any LGPL library in it.

Each layer of the image keeps its licence files in its own folder under `/opt/qcw/licenses`: `core` in every image, `gpu` in the gpu images, and `qmmm` and `materials` in the full images. The licence files that each Python package ships are kept in its `.dist-info` folder in `/opt/venv/lib/python3.12/site-packages`, and each Ubuntu package's copyright file is in `/usr/share/doc/<package>/copyright`.

For every component under the GPL, the LGPL or the MPL, the sections below name its complete source. If a source listed here can no longer be downloaded, the developer provides it on request through https://github.com/quachem/quachem-workbench/issues for at least three years after the image's release.

The sections below are the `SOURCES.md` files of the layers this image holds.

