"""Prototype of the remote executors' SSH layer, run on 2026-11-25 (Plan 3, Task 1).

An in-process asyncssh server asks for a password and then a Duo-style passcode through
keyboard-interactive authentication; the client answers from an async callback, as the
workbench answers from the browser. The client fetches and trusts the host key, sends a tar
archive on stdin, runs a command the server refuses, and sees the server abort the connection.
"""

import asyncio
import io
import shlex
import sys
import tarfile

import asyncssh

HOST_KEY = asyncssh.generate_private_key("ssh-ed25519")
conns = []


class Server(asyncssh.SSHServer):
    def connection_made(self, conn):
        conns.append(conn)

    def begin_auth(self, username):
        return True

    def kbdint_auth_supported(self):
        return True

    def get_kbdint_challenge(self, username, lang, submethods):
        return ("", "", "", [("Password: ", False)])

    def validate_kbdint_response(self, username, responses):
        if responses == ["pw"]:
            return ("Duo two-factor login", "", "", [("Passcode or option (1-1): ", True)])
        return responses == ["1"]


async def handle(process):
    argv = shlex.split(process.command)
    if argv[:2] == ["tar", "-xf"]:
        data = await process.stdin.read()
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            names = archive.getnames()
        process.stdout.write((" ".join(names) + "\n").encode())
        process.exit(0)
    else:
        process.stderr.write(f"{argv[0]}: command not found\n".encode())
        process.exit(127)


class Client(asyncssh.SSHClient):
    def __init__(self):
        self.seen = []
        self.lost = asyncio.get_running_loop().create_future()

    def kbdint_auth_requested(self):
        return ""

    async def kbdint_challenge_received(self, name, instructions, lang, prompts):
        self.seen.append((name, [p for p, _ in prompts]))
        if not prompts:
            return []
        await asyncio.sleep(0.01)  # stands in for waiting on the browser
        answers = {"Password: ": "pw", "Passcode or option (1-1): ": "1"}
        return [answers[p] for p, _ in prompts]

    def connection_lost(self, exc):
        if not self.lost.done():
            self.lost.set_result(repr(exc))


async def main():
    server = await asyncssh.create_server(Server, "127.0.0.1", 0, server_host_keys=[HOST_KEY],
                                          process_factory=handle, encoding=None)
    port = server.sockets[0].getsockname()[1]
    key = await asyncssh.get_server_host_key("127.0.0.1", port)
    print("fingerprint", key.get_fingerprint())
    known = asyncssh.import_known_hosts(f"[127.0.0.1]:{port} "
                                        + key.export_public_key().decode())
    client = None

    def factory():
        nonlocal client
        client = Client()
        return client

    conn, _ = await asyncssh.create_connection(
        factory, "127.0.0.1", port, username="clg_x", known_hosts=known, client_keys=None,
        preferred_auth="keyboard-interactive", keepalive_interval=1, config=None,
        agent_path=None)
    print("prompts", client.seen)
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as archive:
        info = tarfile.TarInfo("bundle/job.json")
        info.size = 2
        archive.addfile(info, io.BytesIO(b"{}"))
    r = await conn.run("tar -xf - -C /x", input=buf.getvalue(), encoding=None)
    print("tar", r.exit_status, r.stdout)
    r = await conn.run("sbatch x", encoding="utf-8")
    print("sbatch", r.exit_status, r.stderr.strip())
    conns[-1].abort()
    print("lost", await asyncio.wait_for(client.lost, 5))
    server.close()
    await server.wait_closed()


asyncio.run(main())
print(sys.platform)
