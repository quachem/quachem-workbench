"""Desktop notifications, and optional email, when a job or job set ends or jobs wait for
approval (spec section 3, Scheduling).

Desktop notices and emails are delivered by two separate workers, so a mail server that does
not answer never holds up a desktop notice, and neither ever delays the scheduler or a request.
Each worker gathers the notices of one kind over a short window and delivers them as one
digest ("12 workbench jobs finished"), so a batch of hundreds of jobs gives one email per window
and kind. Each delivery has an overall deadline; a delivery that passes it is abandoned on its
own daemon thread, and the worker goes on with the next one. The SMTP password is kept in the
operating system's keyring (Windows Credential Manager, the macOS Keychain or the Secret Service
on Linux); it is never written to the settings file, the change log or the service log.
"""

import logging
import re
import smtplib
import ssl
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from email.message import EmailMessage

from ..jobs.manager import Notice
from .settings import EmailSettings, SettingsStore

log = logging.getLogger("qchem_workbench.notify")
KEYRING_SERVICE = "qchem-workbench-smtp"
SMTP_TIMEOUT_SECONDS = 30  # for each step of the SMTP conversation
EMAIL_DEADLINE_SECONDS = 90.0  # for one whole email, from connecting to QUIT
DESKTOP_DEADLINE_SECONDS = 10.0
EMAIL_WINDOW_SECONDS = 60.0  # notices of one kind gathered into one email
DESKTOP_WINDOW_SECONDS = 5.0  # notices of one kind gathered into one desktop notice
# Deliveries that passed their deadline and still run on their threads. While a worker has this
# many, it folds new notices into its pending digests instead of starting more threads.
MAX_ABANDONED = 3
NAMES_SHOWN = 5
IDS_SHOWN = 20

KIND_TEXT = {
    "job_finished": "A workbench job finished",
    "job_failed": "A workbench job failed",
    "job_cancelled": "A workbench job was cancelled",
    "set_ended": "A workbench job set ended",
    "approval_needed": "Workbench jobs wait for your approval",
}
# The title of a digest of n notices of one kind.
DIGEST_TEXT = {
    "job_finished": "{n} workbench jobs finished",
    "job_failed": "{n} workbench jobs failed",
    "job_cancelled": "{n} workbench jobs were cancelled",
    "set_ended": "{n} workbench job sets ended",
    "approval_needed": "{n} workbench submissions wait for your approval",
}
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def _clean(text: str) -> str:
    """Text with each control character replaced by a space, so a name with a line break can
    neither break an email header nor start a line of its own."""
    return _CONTROL.sub(" ", text)


def _listed(items: list[str], total: int) -> str:
    more = total - len(items)
    return ", ".join(items) + (f" and {more} more" if more > 0 else "")


@dataclass
class Digest:
    """The notices of one kind gathered in one window. It keeps the first notices whole and
    only counts the rest, so a digest stays small however many notices it holds."""

    kind: str
    count: int = 0
    first: list[Notice] = field(default_factory=list)
    names: list[str] = field(default_factory=list)
    names_total: int = 0
    job_ids: list[str] = field(default_factory=list)
    job_ids_total: int = 0
    project_ids: list[str] = field(default_factory=list)

    @classmethod
    def of(cls, notice: Notice) -> "Digest":
        digest = cls(notice.kind)
        digest.add(notice)
        return digest

    def add(self, notice: Notice) -> None:
        self.count += 1
        if len(self.first) < NAMES_SHOWN:
            self.first.append(notice)
        for name in notice.names:
            self.names_total += 1
            if len(self.names) < NAMES_SHOWN:
                self.names.append(_clean(name))
        for job_id in notice.job_ids:
            self.job_ids_total += 1
            if len(self.job_ids) < IDS_SHOWN:
                self.job_ids.append(job_id)
        if notice.project_id not in self.project_ids:
            self.project_ids.append(notice.project_id)

    @property
    def title(self) -> str:
        if self.count == 1:
            return _clean(self.first[0].title)
        return DIGEST_TEXT[self.kind].format(n=self.count)

    @property
    def message(self) -> str:
        if self.count == 1:
            return _clean(self.first[0].message)
        return f"{self.title}: {_listed(self.names, self.names_total)}."


class KeyringUnavailable(Exception):
    """The operating system's keyring cannot store or read the SMTP password."""


class SystemKeyring:
    """The SMTP password in the operating system's keyring, by user name. A locked keyring may
    ask the researcher to unlock it, and the call waits for that answer."""

    @staticmethod
    def _call(what: str, action):
        import keyring
        from keyring.errors import KeyringError

        try:
            return action(keyring)
        except KeyringError as exc:
            # `from None`: the keyring's own traceback holds the call's arguments, the password
            # among them, so it is never chained to an error that may be logged.
            raise KeyringUnavailable(
                f"the system keyring cannot {what} the SMTP password ({type(exc).__name__}: "
                f"{exc}); on Linux, start a Secret Service such as GNOME Keyring or "
                "KWallet") from None

    def get(self, username: str) -> str | None:
        return self._call("read", lambda k: k.get_password(KEYRING_SERVICE, username))

    def set(self, username: str, password: str) -> None:
        self._call("store", lambda k: k.set_password(KEYRING_SERVICE, username, password))

    def delete(self, username: str) -> None:
        from keyring.errors import PasswordDeleteError

        def delete(k):
            try:
                k.delete_password(KEYRING_SERVICE, username)
            except PasswordDeleteError:
                pass  # nothing was stored

        self._call("remove", delete)


class DesktopSender:
    def __init__(self, app_name: str = "qchem-workbench"):
        self._app_name = app_name
        self._notifier = None

    def send(self, title: str, message: str) -> None:
        if self._notifier is None:
            from desktop_notifier import DesktopNotifierSync

            self._notifier = DesktopNotifierSync(app_name=self._app_name)
        self._notifier.send(title=title, message=message)


def _connect(settings: EmailSettings) -> smtplib.SMTP:
    context = ssl.create_default_context()
    if settings.security == "ssl":
        return smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port,
                                timeout=SMTP_TIMEOUT_SECONDS, context=context)
    smtp = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=SMTP_TIMEOUT_SECONDS)
    try:
        smtp.starttls(context=context)
    except BaseException:
        smtp.close()
        raise
    return smtp


def email_message(settings: EmailSettings, notice: Notice | Digest) -> EmailMessage:
    """The email for a notice or a digest of notices. Without include_names it names only the
    kind of event, the project IDs and the job IDs, because some institutions restrict sending
    unpublished compound names by email."""
    digest = notice if isinstance(notice, Digest) else Digest.of(notice)
    message = EmailMessage()
    if settings.include_names:
        message["Subject"] = f"[Quachem Workbench] {digest.title}"
        if digest.count == 1:
            body = digest.message
        else:
            body = "\n".join([digest.message, "", *(_clean(n.message) for n in digest.first)])
            if digest.count > len(digest.first):
                body += f"\n... and {digest.count - len(digest.first)} more."
    else:
        text = (KIND_TEXT[digest.kind] if digest.count == 1
                else DIGEST_TEXT[digest.kind].format(n=digest.count))
        message["Subject"] = f"[Quachem Workbench] {text}"
        projects = "Project ID" + ("s" if len(digest.project_ids) > 1 else "")
        body = (f"{text}.\n{projects}: {', '.join(digest.project_ids)}\n"
                f"Job IDs: {_listed(digest.job_ids, digest.job_ids_total)}")
    message["From"] = settings.from_address
    message["To"] = settings.to_address
    message.set_content(body + "\n\nOpen the workbench to see the details.\n")
    return message


class EmailSender:
    def __init__(self, connect: Callable[[EmailSettings], smtplib.SMTP] = _connect,
                 password: Callable[[str], str | None] | None = None):
        self._connect = connect
        self._password = password or SystemKeyring().get

    def send(self, settings: EmailSettings, notice: Notice | Digest) -> None:
        password = self._password(settings.username)
        if password is None:
            raise RuntimeError(f"no SMTP password is stored for {settings.username}; store one "
                               "with qcw settings email-password --from-env NAME")
        with self._connect(settings) as smtp:
            smtp.login(settings.username, password)
            smtp.send_message(email_message(settings, notice))


class _Worker:
    """One delivery channel: gathers notices per kind for `window` seconds, then delivers each
    kind's digest on a daemon thread and waits at most `deadline` seconds for it."""

    def __init__(self, name: str, deliver: Callable[[Digest], None], window: float,
                 deadline: float, report: Callable[[str, str | None], None]):
        self.name, self._deliver, self.window, self.deadline = name, deliver, window, deadline
        self._report = report
        self._cond = threading.Condition()
        self._pending: dict[str, tuple[float, Digest]] = {}  # kind -> (when due, digest)
        self._abandoned: list[threading.Thread] = []
        self._busy = self._flush = self._closed = False
        self._thread: threading.Thread | None = None

    def add(self, notice: Notice) -> None:
        with self._cond:
            if self._closed:
                return
            if notice.kind in self._pending:
                self._pending[notice.kind][1].add(notice)
            else:
                self._pending[notice.kind] = (time.monotonic() + self.window, Digest.of(notice))
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, daemon=True,
                                                name=f"qcw-notify-{self.name}")
                self._thread.start()
            self._cond.notify_all()

    def _next(self) -> Digest | None:
        """The next digest to deliver, waiting until one is due; None once closed and empty."""
        with self._cond:
            while True:
                self._abandoned = [t for t in self._abandoned if t.is_alive()]
                if not self._pending and self._closed:
                    return None
                now = time.monotonic()
                due = [k for k, (at, _) in self._pending.items()
                       if at <= now or self._flush or self._closed]
                if due and len(self._abandoned) < MAX_ABANDONED:
                    self._busy = True
                    return self._pending.pop(min(due, key=lambda k: self._pending[k][0]))[1]
                if due:  # too many deliveries still hang: keep folding, look again shortly
                    self._cond.wait(0.1)
                elif self._pending:
                    self._cond.wait(min(at for at, _ in self._pending.values()) - now)
                else:
                    self._cond.wait()

    def _run(self) -> None:
        while (digest := self._next()) is not None:
            def attempt(digest: Digest = digest) -> None:
                try:
                    self._deliver(digest)
                except Exception as exc:
                    self._report(self.name, f"{type(exc).__name__}: {exc}")
                else:
                    self._report(self.name, None)

            thread = threading.Thread(target=attempt, daemon=True,
                                      name=f"qcw-notify-{self.name}-send")
            thread.start()
            thread.join(self.deadline)
            with self._cond:
                if thread.is_alive():
                    self._abandoned.append(thread)
                    self._report(self.name, f"no answer within {self.deadline:g} s; the "
                                            "delivery was abandoned")
                self._busy = False
                self._cond.notify_all()

    def flush(self, timeout: float) -> bool:
        """Deliver every pending digest now; True when all were handled within timeout."""
        end = time.monotonic() + timeout
        with self._cond:
            self._flush = True
            self._cond.notify_all()
            try:
                while self._pending or self._busy:
                    left = end - time.monotonic()
                    if left <= 0:
                        return False
                    self._cond.wait(min(left, 0.1))
                return True
            finally:
                self._flush = False

    def close(self, timeout: float) -> None:
        self.flush(timeout)
        with self._cond:
            self._closed = True
            self._cond.notify_all()


class Notifier:
    def __init__(self, settings: SettingsStore, *, desktop=None, email=None, keyring=None,
                 desktop_window: float = DESKTOP_WINDOW_SECONDS,
                 email_window: float = EMAIL_WINDOW_SECONDS,
                 desktop_deadline: float = DESKTOP_DEADLINE_SECONDS,
                 email_deadline: float = EMAIL_DEADLINE_SECONDS):
        self._settings = settings
        self._desktop = desktop or DesktopSender()
        self._keyring = keyring or SystemKeyring()
        self._email = email or EmailSender(password=self._keyring.get)
        self._lock = threading.Lock()
        self._errors: dict[str, str] = {}
        self._desktop_worker = _Worker("desktop", self._send_desktop, desktop_window,
                                       desktop_deadline, self._record)
        self._email_worker = _Worker("email", self._send_email, email_window, email_deadline,
                                     self._record)

    def send(self, notice: Notice) -> None:
        """Hand the notice to the desktop and email workers when its kind is switched on. The
        job manager calls this after it releases its lock, and it returns at once."""
        settings = self._settings.load().notifications
        if notice.kind not in settings.kinds:
            return
        if settings.desktop:
            self._desktop_worker.add(notice)
        if settings.email is not None:
            self._email_worker.add(notice)

    def alert(self, title: str, message: str) -> None:
        """A desktop notification only, for a login prompt that waits in the workbench window
        (spec section 4). It is never emailed, the caller names the target and never the
        prompt's text, and it is not gathered with other notices, because the prompt expires.
        It returns at once; the notification is sent on a daemon thread, so a desktop that
        does not answer never holds up the caller."""
        if not self._settings.load().notifications.desktop:
            return

        def send() -> None:
            try:
                self._desktop.send(title, message)
            except Exception as exc:
                self._record("desktop", f"{type(exc).__name__}: {exc}")
            else:
                self._record("desktop", None)
        threading.Thread(target=send, daemon=True, name="qcw-notify-alert").start()

    def _send_desktop(self, digest: Digest) -> None:
        self._desktop.send(digest.title, digest.message)

    def _send_email(self, digest: Digest) -> None:
        email = self._settings.load().notifications.email
        if email is not None:  # email may have been switched off since the notices came
            self._email.send(email, digest)

    def _record(self, channel: str, error: str | None) -> None:
        text = {"desktop": "desktop notification failed", "email": "email failed"}[channel]
        with self._lock:
            if error is None:
                self._errors.pop(channel, None)
            else:
                # smtplib's errors carry the server's reply, never the password.
                self._errors[channel] = f"{text} ({error})"
                log.warning("%s (%s)", text, error)

    @property
    def last_error(self) -> str | None:
        with self._lock:
            errors = [self._errors[c] for c in ("desktop", "email") if c in self._errors]
        return "; ".join(errors) or None

    def store_password(self, username: str, password: str, *,
                       then: Callable[[], None] | None = None) -> None:
        """Store the SMTP password in the keyring, then run `then` (the change-log entry). When
        `then` fails, the keyring entry is put back as it was, so a failed request never leaves
        a new password stored."""
        previous = self._keyring.get(username)
        self._keyring.set(username, password)
        if then is None:
            return
        try:
            then()
        except BaseException:
            try:
                if previous is None:
                    self._keyring.delete(username)
                else:
                    self._keyring.set(username, previous)
            except KeyringUnavailable as exc:
                log.error("the SMTP password for %s could not be put back after a failed "
                          "change: %s", username, exc)
            raise

    def flush(self, timeout: float = 5.0) -> bool:
        """Deliver every gathered notice now, as if each window had ended."""
        desktop = self._desktop_worker.flush(timeout)
        email = self._email_worker.flush(timeout)
        return desktop and email

    def status(self) -> str:
        settings = self._settings.load().notifications
        channels = [name for name, on in (("desktop", settings.desktop),
                                          ("email", settings.email is not None)) if on]
        text = (f"notifications by {' and '.join(channels)}" if channels
                else "notifications are off")
        error = self.last_error
        return text + (f"; the last one failed: {error}" if error else "")

    def close(self, timeout: float = 2.0) -> None:
        """Deliver what is gathered, waiting at most timeout seconds for each worker, then stop
        taking notices. A stuck delivery is left on its daemon thread, so it never delays the
        process from ending."""
        self._desktop_worker.close(timeout)
        self._email_worker.close(timeout)
