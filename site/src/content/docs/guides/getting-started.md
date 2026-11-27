---
title: Getting started from source
description: Install Quachem Workbench from its source code and open it in your browser.
---

Until version 0.1.0 ships, you install the workbench from its source code. An installer comes with the first release.

These steps have been verified on Windows 11 with Git Bash and Docker Desktop (WSL2 backend) and an NVIDIA GPU. Linux follows the same commands, but the project has not yet recorded a verified Linux setup.

## What you need

- [Git](https://git-scm.com/), to download the source.
- Python 3.12 or later, and [uv](https://docs.astral.sh/uv/), which installs the workbench's Python packages.
- [Node.js](https://nodejs.org/) 24 or later, which builds the browser interface.
- [Docker](https://www.docker.com/), which runs the calculation engine. On Windows this is Docker Desktop with the WSL2 backend.
- An NVIDIA GPU is optional. Without one, jobs run on the CPU.

You do not need a C compiler. The engine and everything it compiles are built inside a container.

## Install

1. Download the source and open its folder:

   ```sh
   git clone https://github.com/esot321c/quachem-workbench.git
   cd quachem-workbench
   ```

2. Install the app and its Python packages:

   ```sh
   uv sync --extra app
   ```

   If your shell cannot find `uv`, type `python -m uv` in its place, here and in every later command.

3. Build the browser interface:

   ```sh
   cd web
   npm install
   npm run build
   cd ..
   ```

4. Build the engine image:

   ```sh
   uv run qcw engine build
   ```

   The first build compiles the engine's libraries and takes about half an hour. Later builds reuse the cached steps.

5. Check what the engine found:

   ```sh
   uv run qcw engine info
   ```

   The command prints the GPU it can use, if any, and how the engine will run on it.

## Open the workbench

1. Start it:

   ```sh
   uv run qcw start
   ```

   The terminal prints the service's address, and your browser opens on the Jobs page, already signed in.

2. Leave the terminal open. It prints a line for each job as it is submitted, starts and finishes.

3. If you close the browser tab, run `uv run qcw open` in a second terminal to open the workbench again.

4. To stop the workbench, press Ctrl+C in the first terminal. If jobs are running, it tells you what happens to them; press Ctrl+C again within 5 seconds to stop.

## Try it without the engine

You can explore the interface before the engine image is built:

```sh
uv run qcw start --demo
```

The demo adds a target named `stub`. Jobs sent to it finish in a few seconds with stand-in values, and every such result carries the banner "Stand-in data: no calculation was run". Use it to learn the screens, and never report its numbers.

## Keep your data apart while you try things

The workbench saves its settings and job index in a data folder. To try it without touching your normal data, point the `QCW_HOME` variable at another folder before you start it, for example `export QCW_HOME=~/qcw-tryout` in Git Bash.

Next: [your first calculation](/guides/first-calculation/).
