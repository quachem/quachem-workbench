"""Does the cluster's login gateway accept several exec channels on one SSH connection, as the
workbench's remote session (asyncssh, one exec channel per command) opens them?"""
import asyncio
import sys

import asyncssh


class Client(asyncssh.SSHClient):
    def kbdint_auth_requested(self):
        return ""

    def kbdint_challenge_received(self, name, instructions, lang, prompts):
        for text in (name, instructions, *(p for p, _ in prompts)):
            if text:
                print(text, flush=True)
        return ["" for _ in prompts]


async def run(conn, label, cmd):
    try:
        r = await asyncio.wait_for(conn.run(cmd, check=False), 60)
        print(f"{label}: exit {r.exit_status} out {r.stdout.strip()!r} err {r.stderr.strip()[:200]!r}", flush=True)
    except Exception as exc:  # report every failure kind; this is a probe
        print(f"{label}: FAILED {type(exc).__name__}: {exc}", flush=True)


async def main():
    conn, _ = await asyncssh.create_connection(
        Client, "<host>", known_hosts="<known_hosts>",preferred_auth="keyboard-interactive",
        username="<user>", keepalive_interval=60)
    async with conn:
        print("connected", flush=True)
        for i in range(1, 4):
            await run(conn, f"sequential {i}", f"echo seq{i} $(hostname)")
        await asyncio.gather(run(conn, "concurrent A", "sleep 3; echo A"), run(conn, "concurrent B", "sleep 3; echo B"))
        try:
            sftp = await asyncio.wait_for(conn.start_sftp_client(), 30)
            print("sftp:", await sftp.getcwd(), flush=True)
            sftp.exit()
        except Exception as exc:
            print(f"sftp: FAILED {type(exc).__name__}: {exc}", flush=True)
        await run(conn, "after all", "echo still ok")


asyncio.run(main())
sys.exit(0)
