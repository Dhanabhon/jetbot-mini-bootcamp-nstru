"""Loopback-only fixture. Returns canned replies and never executes shell input."""

import asyncssh
import asyncio


class Robot(asyncssh.SSHServer):
    def begin_auth(self, username):
        return True

    def password_auth_supported(self):
        return True

    def validate_password(self, username, password):
        return username == "jetson" and password == "fixture"


async def shell(p):
    if p.command:
        p.stdout.write(
            {"hostname -s": "jetbot-05\n", "fixture-check": "ok"}.get(p.command, "")
        )
    else:
        async for line in p.stdin:
            p.stdout.write(line)
    p.exit(0)


async def run():
    async with await asyncssh.create_server(
        Robot,
        "127.0.0.1",
        29876,
        server_host_keys=[asyncssh.generate_private_key("ssh-ed25519")],
        process_factory=shell,
    ):
        print("ready", flush=True)
        await asyncio.sleep(650)


asyncio.run(run())
