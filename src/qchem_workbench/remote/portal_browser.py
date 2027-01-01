"""The researcher's own Chrome or Edge, driven through their cluster's Open OnDemand portal.

sign_in() opens a visible window at the portal. The researcher signs in there as they always do,
with their second step, and the workbench sees no password: it only waits for the portal's
dashboard to appear. The window then closes and the same browser session goes on in a hidden one.
The session is held in memory and never written to disk, so it ends with the service.

Every request goes to the portal's own address. Playwright (the "portal" extra) controls the
browser; it is imported here only, when a portal is first used.
"""

import asyncio
import logging
import time
from collections.abc import Callable
from urllib.parse import urlsplit

from .portals import PortalDescription, choose, find_value, origin_of

log = logging.getLogger("qchem_workbench.remote")

# Provisional: as for an SSH login (session.py), a sign-in may take a while.
SIGN_IN_SECONDS = 1800.0
PAGE_SECONDS = 30.0
TRANSFER_SECONDS = 600.0
BROWSERS = ("chrome", "msedge", "chromium")
NOT_INSTALLED = ("Connecting through a portal needs one more package. Install it with "
                 "uv tool install \"quachem[portal]\", then start the workbench again.")

# Runs in the hidden page: one web socket to the portal's terminal, whose data goes to Python.
_OPEN_TERMINAL = """([url]) => new Promise((resolve, reject) => {
  const socket = new WebSocket(url);
  window.qcwSocket = socket;
  const decoder = new TextDecoder();
  let last = Promise.resolve();
  socket.onmessage = (event) => { last = last.then(async () => window.qcwData(
    typeof event.data === "string" ? event.data
      : decoder.decode(await event.data.arrayBuffer(), { stream: true }))); };
  socket.onopen = () => resolve();
  socket.onerror = () => reject(new Error("the terminal page refused the connection"));
  socket.onclose = (event) => { last.then(() => window.qcwClosed(event.reason || "")); };
})"""


class PortalError(Exception):
    """The portal could not be used; the message says why in plain words."""


class SignedOut(PortalError):
    """The portal asks for a sign-in again."""


def cannot_open(origin: str, error: str) -> str:
    """Why the browser did not open the portal. The workbench never ignores a certificate
    problem, because the researcher is about to type a password into the page."""
    if "ERR_CERT_DATE_INVALID" in error:
        return (f"The security certificate of {origin} is out of date, so the browser did not "
                "open the page and nobody should sign in there yet. Ask the cluster's support "
                "to renew it. If other websites give the same warning, check this computer's "
                "clock.")
    if "ERR_CERT_" in error:
        return (f"The browser does not trust the security certificate of {origin}, so it did "
                "not open the page. Check the address, or ask the cluster's support about the "
                f"certificate. The browser's error: {error.splitlines()[0]}")
    return f"The portal {origin} could not be opened: {error.splitlines()[0]}"


class PortalBrowser:
    def __init__(self, url: str, *, own_description=None, headless_sign_in: bool = False):
        self.origin = origin_of(url)
        self._own = own_description
        self._headless_sign_in = headless_sign_in  # for tests, which sign in by themselves
        self._playwright = self._browser = self._context = self._page = None
        self.description: PortalDescription | None = None  # chosen at the sign-in
        self.version: str | None = None
        self.known_version = False

    async def _launch(self, playwright, *, headless: bool):
        from playwright.async_api import Error

        failed = None
        for channel in BROWSERS:
            try:
                return await playwright.chromium.launch(channel=channel, headless=headless)
            except Error as exc:
                log.info("the browser %s could not start: %s", channel, exc)
                if "doesn't exist" not in str(exc) and "is not found" not in str(exc):
                    failed = failed or channel
        if failed is not None:
            raise PortalError(f"The browser {failed} is installed but did not start. The service "
                              "log has its error.")
        raise PortalError("The workbench found no Chrome or Edge on this computer. Install one "
                          "of them, then connect again.")

    def _choose(self, version: str | None) -> tuple[PortalDescription, bool]:
        try:
            return choose(version, own=self._own)
        except (OSError, ValueError) as exc:  # a TOML or a validation error is a ValueError
            raise PortalError(f"The portal description {self._own} cannot be used: {exc}"
                              ) from None

    async def sign_in(self, fill: Callable | None = None) -> None:
        """Wait for the researcher to sign in, then keep the session in a hidden browser. fill,
        for tests, completes the sign-in page."""
        try:
            from playwright.async_api import Error, async_playwright
        except ImportError:
            raise PortalError(NOT_INSTALLED) from None
        self.description, _ = self._choose(None)
        self._playwright = await async_playwright().start()
        window = await self._launch(self._playwright, headless=self._headless_sign_in)
        try:
            context = await window.new_context()
            page = await context.new_page()
            await page.goto(self.origin + self.description.pages.dashboard)
            if fill is not None:
                await fill(page)
            html = await self._dashboard(context, page)
            agent = await page.evaluate("navigator.userAgent")
            state = await context.storage_state()
        except Error as exc:
            if "closed" in str(exc):
                raise PortalError("The sign-in window was closed before you had signed in."
                                  ) from None
            raise PortalError(cannot_open(self.origin, str(exc))) from None
        finally:
            await window.close()
        self.version = find_value(self.description.find.version, html)
        self.description, self.known_version = self._choose(self.version)
        self._browser = await self._launch(self._playwright, headless=True)
        # The portal may tie a session to its browser, so the hidden one gives the same name.
        self._context = await self._browser.new_context(storage_state=state, user_agent=agent)
        self._page = await self._context.new_page()
        await self._page.goto(self.origin + self.description.pages.dashboard)
        await self._token()  # fails here when the portal did not accept the moved session

    async def _dashboard(self, context, page) -> str:
        """The dashboard's HTML, once the researcher has signed in."""
        deadline = time.monotonic() + SIGN_IN_SECONDS
        while time.monotonic() < deadline:
            here = urlsplit(page.url)
            if (f"{here.scheme}://{here.netloc}" == self.origin
                    and here.path.startswith(self.description.pages.dashboard)):
                html = await page.content()
                if find_value(self.description.find.page_token, html):
                    return html
            await page.wait_for_timeout(300)
        raise PortalError("Nobody signed in to the portal within half an hour.")

    async def _html(self, path: str) -> str:
        response = await self._context.request.get(self.origin + path,
                                                   timeout=PAGE_SECONDS * 1000)
        if not response.url.startswith(self.origin + path):
            raise SignedOut("Your sign-in to the portal has ended.")
        if not response.ok:
            raise PortalError(f"The portal answered {response.status} for {path}.")
        return await response.text()

    async def _token(self) -> str:
        token = find_value(self.description.find.page_token,
                           await self._html(self.description.pages.dashboard))
        if token is None:
            raise SignedOut("Your sign-in to the portal has ended.")
        return token

    async def upload(self, folder: str, name: str, data: bytes) -> None:
        fields = {key: value.replace("{folder}", folder).replace("{name}", name)
                  for key, value in self.description.upload_fields.items()}
        response = await self._context.request.post(
            self.origin + self.description.pages.upload, timeout=TRANSFER_SECONDS * 1000,
            headers={"X-CSRF-Token": await self._token(), "Accept": "application/json"},
            multipart={**fields, "file": {"name": name, "mimeType": "application/octet-stream",
                                          "buffer": data}})
        if response.status == 404:
            raise PortalError("This portal does not accept uploads. Its administrators may have "
                              "turned them off.")
        if not response.ok:
            raise PortalError(f"The portal refused an upload (answer {response.status}).")

    async def open_terminal(self, on_data: Callable[[str], None],
                            on_close: Callable[[str], None]) -> "Terminal":
        path = self.description.pages.terminal
        token = find_value(self.description.find.terminal_token, await self._html(path))
        if token is None:
            raise PortalError("The workbench could not read this portal's terminal page.")
        page = await self._context.new_page()
        await page.expose_function("qcwData", on_data)
        await page.expose_function("qcwClosed", on_close)
        await page.goto(self.origin + self.description.pages.dashboard)
        socket = self.origin.replace("http", "ws", 1) + f"{path}?csrf={token}"
        from playwright.async_api import Error
        try:
            await asyncio.wait_for(page.evaluate(_OPEN_TERMINAL, [socket]), PAGE_SECONDS)
        except (Error, TimeoutError):
            await page.close()
            raise PortalError("The portal's terminal did not open.") from None
        return Terminal(page)

    async def close(self) -> None:
        for part in (self._browser, self._playwright):
            if part is not None:
                try:
                    await (part.stop() if part is self._playwright else part.close())
                except Exception:
                    log.debug("closing the portal's browser failed", exc_info=True)
        self._browser = self._playwright = self._context = self._page = None


class Terminal:
    def __init__(self, page):
        self._page = page

    async def send(self, text: str) -> None:
        await self._page.evaluate(
            "(input) => window.qcwSocket.send(JSON.stringify({ input }))", text)

    async def close(self) -> None:
        try:
            await self._page.close()
        except Exception:
            log.debug("closing the portal's terminal failed", exc_info=True)
