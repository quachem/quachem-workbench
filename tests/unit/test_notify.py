import errno
import json
import logging
import smtplib
import threading
import time

from qchem_workbench.jobs.manager import Notice
from qchem_workbench.service.notify import (
    EmailSender,
    KeyringUnavailable,
    Notifier,
    email_message,
)
from qchem_workbench.service.settings import EmailSettings, NotificationSettings, SettingsStore

NOTICE = Notice("set_ended", "Job set ended: tautomers",
                "Job set tautomers in project Keto ended: 2 completed, 0 failed, 0 cancelled.",
                "p-1", ("j-1", "j-2"), "s-1", names=("tautomers",))
EMAIL = EmailSettings(smtp_host="smtp.example.org", username="lab@example.org",
                      from_address="lab@example.org", to_address="me@example.org")


def _finished(i: int) -> Notice:
    return Notice("job_finished", f"Job finished: water-{i}",
                  f"water-{i} in project Keto finished.", "p-1", (f"j-{i}",),
                  names=(f"water-{i}",))


class FakeDesktop:
    def __init__(self, fail=False):
        self.sent, self.fail = [], fail

    def send(self, title, message):
        if self.fail:
            raise OSError("no notification service")
        self.sent.append((title, message))


class FakeSMTP:
    def __init__(self):
        self.logins, self.messages = [], []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def login(self, user, password):
        self.logins.append((user, password))

    def send_message(self, message):
        self.messages.append(message)


class DictKeyring:
    def __init__(self, passwords=None, fail_set=False):
        self.passwords = dict(passwords or {})
        self.fail_set = fail_set

    def get(self, username):
        return self.passwords.get(username)

    def set(self, username, password):
        if self.fail_set:
            raise KeyringUnavailable("the system keyring cannot store the SMTP password "
                                     "(NoKeyringError: No recommended backend was available)")
        self.passwords[username] = password

    def delete(self, username):
        self.passwords.pop(username, None)


def _notifier(tmp_path, passwords=None, sender=None, keyring=None, smtp=None, window=0.0,
              **settings):
    store = SettingsStore(tmp_path / "settings.json")
    store.update(notifications=NotificationSettings(**settings))
    smtp = smtp or FakeSMTP()
    keyring = keyring or DictKeyring({"lab@example.org": "s3cret-pass"} if passwords is None
                                     else passwords)
    email = EmailSender(connect=lambda s: smtp, password=keyring.get)
    notifier = Notifier(store, desktop=sender or FakeDesktop(), email=email, keyring=keyring,
                        desktop_window=window, email_window=window)
    return notifier, smtp


# Delivery -------------------------------------------------------------------------------------

def test_a_desktop_notice_carries_the_title_and_message(tmp_path):
    desktop = FakeDesktop()
    notifier, _ = _notifier(tmp_path, sender=desktop)
    notifier.send(NOTICE)
    assert notifier.flush()
    assert desktop.sent == [(NOTICE.title, NOTICE.message)]


def test_a_notice_kind_that_is_switched_off_is_not_sent(tmp_path):
    desktop = FakeDesktop()
    notifier, _ = _notifier(tmp_path, sender=desktop, kinds=("job_failed",))
    notifier.send(NOTICE)
    assert notifier.flush()
    assert desktop.sent == []


def test_an_email_without_names_states_only_the_kind_the_project_id_and_the_job_ids(tmp_path):
    notifier, smtp = _notifier(tmp_path, sender=FakeDesktop(), email=EMAIL)
    notifier.send(NOTICE)
    assert notifier.flush()
    [message] = smtp.messages
    assert message["Subject"] == "[Quachem Workbench] A workbench job set ended"
    body = message.get_content()
    assert "Project ID: p-1" in body and "Job IDs: j-1, j-2" in body
    assert "tautomers" not in body and "Keto" not in body
    assert smtp.logins == [("lab@example.org", "s3cret-pass")]


def test_an_email_with_names_includes_the_title_and_message(tmp_path):
    notifier, smtp = _notifier(tmp_path, email=EMAIL.model_copy(update={"include_names": True}))
    notifier.send(NOTICE)
    assert notifier.flush()
    [message] = smtp.messages
    assert message["Subject"] == "[Quachem Workbench] Job set ended: tautomers"
    assert NOTICE.message in message.get_content()


def test_a_missing_smtp_password_is_reported_and_no_email_is_sent(tmp_path):
    notifier, smtp = _notifier(tmp_path, passwords={}, email=EMAIL)
    notifier.send(NOTICE)
    assert notifier.flush()
    assert smtp.messages == []
    assert "no SMTP password is stored for lab@example.org" in notifier.status()


def test_a_failed_desktop_notification_is_reported_in_the_status(tmp_path):
    notifier, _ = _notifier(tmp_path, sender=FakeDesktop(fail=True))
    notifier.send(NOTICE)
    assert notifier.flush()
    assert notifier.status() == ("notifications by desktop; the last one failed: desktop "
                                 "notification failed (OSError: no notification service)")


def test_a_failed_email_is_logged_and_reported_without_the_password(tmp_path, caplog):
    class RefusingSMTP(FakeSMTP):
        def login(self, user, password):
            raise smtplib.SMTPAuthenticationError(535, b"5.7.8 Authentication failed")

    notifier, _ = _notifier(tmp_path, smtp=RefusingSMTP(), email=EMAIL, desktop=False)
    with caplog.at_level(logging.WARNING, logger="qchem_workbench.notify"):
        notifier.send(NOTICE)
        assert notifier.flush()
    assert "email failed (SMTPAuthenticationError" in notifier.status()
    assert "s3cret-pass" not in notifier.status() and "s3cret-pass" not in caplog.text
    assert "Authentication failed" in caplog.text


# Separate workers, deadlines and digests --------------------------------------------------------

def test_desktop_notices_arrive_promptly_while_the_mail_server_never_answers(tmp_path):
    never = threading.Event()

    class HangingSMTP(FakeSMTP):
        def login(self, user, password):
            never.wait()  # a server that accepts the connection and then says nothing

    desktop = FakeDesktop()
    store = SettingsStore(tmp_path / "settings.json")
    store.update(notifications=NotificationSettings(email=EMAIL))
    keyring = DictKeyring({"lab@example.org": "s3cret-pass"})
    notifier = Notifier(store, desktop=desktop, keyring=keyring,
                        email=EmailSender(connect=lambda s: HangingSMTP(), password=keyring.get),
                        desktop_window=0.0, email_window=0.0, email_deadline=0.2)
    started = time.monotonic()
    for i in range(10):
        notifier.send(_finished(i))
        notifier._desktop_worker.flush(2)  # each one is shown before the next comes
    assert time.monotonic() - started < 2
    assert desktop.sent == [(f"Job finished: water-{i}", f"water-{i} in project Keto finished.")
                            for i in range(10)]
    closed = time.monotonic()
    notifier.close(timeout=0.5)  # does not wait for the stuck email
    assert time.monotonic() - closed < 2
    assert "email failed (no answer within 0.2 s" in notifier.status()
    never.set()


def test_a_hung_desktop_call_does_not_hold_up_the_next_notices(tmp_path):
    release = threading.Event()

    class FirstCallHangs(FakeDesktop):
        def send(self, title, message):
            if not self.sent and not release.is_set():
                release.set()
                self.sent.append(("hung", ""))
                threading.Event().wait(30)  # never returns within the test
            self.sent.append((title, message))

    desktop = FirstCallHangs()
    store = SettingsStore(tmp_path / "settings.json")
    notifier = Notifier(store, desktop=desktop, email=EmailSender(connect=None, password=None),
                        keyring=DictKeyring(), desktop_window=0.0, desktop_deadline=0.1)
    notifier.send(_finished(1))
    assert notifier.flush(2)
    notifier.send(_finished(2))
    assert notifier.flush(2)
    assert ("Job finished: water-2", "water-2 in project Keto finished.") in desktop.sent


def test_five_hundred_finished_jobs_in_one_window_give_one_email_with_the_count(tmp_path):
    named = EMAIL.model_copy(update={"include_names": True})
    notifier, smtp = _notifier(tmp_path, email=named, desktop=False, window=60.0)
    for i in range(1, 501):
        notifier.send(_finished(i))
    assert smtp.messages == []  # gathered until the window ends
    assert notifier.flush()
    [message] = smtp.messages
    assert message["Subject"] == "[Quachem Workbench] 500 workbench jobs finished"
    body = message.get_content()
    assert body.startswith("500 workbench jobs finished: water-1, water-2, water-3, water-4, "
                           "water-5 and 495 more.")
    assert "... and 495 more." in body


def test_a_digest_without_names_counts_the_jobs_and_lists_the_first_ids(tmp_path):
    notifier, smtp = _notifier(tmp_path, email=EMAIL, desktop=False, window=60.0)
    for i in range(1, 31):
        notifier.send(_finished(i))
    assert notifier.flush()
    [message] = smtp.messages
    assert message["Subject"] == "[Quachem Workbench] 30 workbench jobs finished"
    body = message.get_content()
    assert "Job IDs: j-1, j-2" in body and "j-20 and 10 more" in body and "water" not in body


def test_desktop_notices_of_one_kind_in_one_window_are_folded_into_one(tmp_path):
    desktop = FakeDesktop()
    notifier, _ = _notifier(tmp_path, sender=desktop, window=60.0)
    for i in range(1, 13):
        notifier.send(_finished(i))
    notifier.send(NOTICE)
    assert notifier.flush()
    assert sorted(desktop.sent) == sorted([
        ("12 workbench jobs finished",
         "12 workbench jobs finished: water-1, water-2, water-3, water-4, water-5 and 7 more."),
        (NOTICE.title, NOTICE.message)])


def test_a_name_with_a_line_break_still_gives_a_valid_email(tmp_path):
    named = EMAIL.model_copy(update={"include_names": True})
    notice = Notice("job_finished", "Job finished: keto\nBcc: x@example.org",
                    "keto\nBcc: x@example.org in project Keto finished.", "p-1", ("j-1",),
                    names=("keto\nBcc: x@example.org",))
    message = email_message(named, notice)
    assert message["Subject"] == "[Quachem Workbench] Job finished: keto Bcc: x@example.org"
    assert message["Bcc"] is None
    assert message.get_content().startswith("keto Bcc: x@example.org in project Keto finished.")


# The SMTP password ------------------------------------------------------------------------------

def test_the_smtp_password_set_through_the_api_goes_to_the_keyring_not_the_settings(
    api_env, tmp_path,
):
    keyring = DictKeyring()
    notifier, _ = _notifier(tmp_path, keyring=keyring, email=EMAIL)
    api_env.ctx.notifier = notifier
    api_env.ctx.settings.update(notifications=NotificationSettings(email=EMAIL))
    r = api_env.client.put("/api/v1/settings/email-password", json={"password": "s3cret-pass"},
                           headers=api_env.auth())
    assert r.status_code == 204
    assert keyring.passwords == {"lab@example.org": "s3cret-pass"}
    assert "s3cret-pass" not in api_env.ctx.home.settings.read_text()


def test_the_smtp_password_route_is_refused_with_409_when_email_is_not_set_up(api_env, tmp_path):
    keyring = DictKeyring()
    notifier, _ = _notifier(tmp_path, keyring=keyring)
    api_env.ctx.notifier = notifier
    r = api_env.client.put("/api/v1/settings/email-password", json={"password": "s3cret-pass"},
                           headers=api_env.auth())
    assert r.status_code == 409 and "not set up" in r.json()["detail"]
    assert keyring.passwords == {}


def test_the_change_log_records_who_set_the_smtp_password_but_never_the_password(api_env,
                                                                                  tmp_path):
    notifier, _ = _notifier(tmp_path, keyring=DictKeyring(), email=EMAIL)
    api_env.ctx.notifier = notifier
    api_env.ctx.settings.update(notifications=NotificationSettings(email=EMAIL))
    api_env.client.put("/api/v1/settings/email-password", json={"password": "s3cret-pass"},
                       headers=api_env.auth("agent-1"))
    text = api_env.ctx.home.changes.read_text(encoding="utf-8")
    [change] = [json.loads(line) for line in text.splitlines()]
    assert (change["kind"], change["actor"], change["data"]) == (
        "email-password", "agent-1", {"username": "lab@example.org"})
    assert "s3cret-pass" not in text


def test_a_keyring_that_cannot_store_the_password_is_a_503_that_does_not_echo_it(api_env,
                                                                                tmp_path):
    notifier, _ = _notifier(tmp_path, keyring=DictKeyring(fail_set=True), email=EMAIL)
    api_env.ctx.notifier = notifier
    api_env.ctx.settings.update(notifications=NotificationSettings(email=EMAIL))
    r = api_env.client.put("/api/v1/settings/email-password", json={"password": "s3cret-pass"},
                           headers=api_env.auth())
    assert r.status_code == 503 and "keyring" in r.json()["detail"]
    assert "s3cret-pass" not in r.text


def test_a_change_log_on_a_full_disk_is_507_and_puts_the_old_password_back(api_env, tmp_path,
                                                                          monkeypatch):
    from qchem_workbench.api import app as app_module

    def full(*args, **kwargs):
        raise OSError(errno.ENOSPC, "No space left on device", "changes.jsonl")

    keyring = DictKeyring({"lab@example.org": "old-pass"})
    notifier, _ = _notifier(tmp_path, keyring=keyring, email=EMAIL)
    api_env.ctx.notifier = notifier
    api_env.ctx.settings.update(notifications=NotificationSettings(email=EMAIL))
    monkeypatch.setattr(app_module, "record_change", full)
    r = api_env.client.put("/api/v1/settings/email-password", json={"password": "new-pass"},
                           headers=api_env.auth())
    assert r.status_code == 507
    assert keyring.passwords == {"lab@example.org": "old-pass"}
    keyring.passwords.clear()
    r = api_env.client.put("/api/v1/settings/email-password", json={"password": "new-pass"},
                           headers=api_env.auth())
    assert r.status_code == 507 and keyring.passwords == {}  # nothing stored before: removed


# Login-prompt alerts (Plan 3, Task 13) --------------------------------------------------------

def _wait_for(condition, seconds=5.0):
    deadline = time.monotonic() + seconds
    while not condition() and time.monotonic() < deadline:
        time.sleep(0.01)
    return condition()


def test_a_login_alert_goes_to_the_desktop_at_once_and_never_by_email(tmp_path):
    desktop = FakeDesktop()
    notifier, smtp = _notifier(tmp_path, sender=desktop, window=60.0, email=EMAIL)
    notifier.alert("Login needed for hpc", "The workbench window asks for your answer.")
    assert _wait_for(lambda: desktop.sent)
    assert desktop.sent == [("Login needed for hpc",
                             "The workbench window asks for your answer.")]
    assert notifier.flush() and smtp.messages == []


def test_a_login_alert_is_not_sent_when_desktop_notifications_are_off(tmp_path):
    desktop = FakeDesktop()
    notifier, _ = _notifier(tmp_path, sender=desktop, desktop=False)
    notifier.alert("Login needed for hpc", "The workbench window asks for your answer.")
    time.sleep(0.1)
    assert desktop.sent == []


def test_a_login_alert_that_fails_is_reported_in_the_status(tmp_path):
    notifier, _ = _notifier(tmp_path, sender=FakeDesktop(fail=True))
    notifier.alert("Login needed for hpc", "The workbench window asks for your answer.")
    assert _wait_for(lambda: notifier.last_error)
    assert notifier.last_error == "desktop notification failed (OSError: no notification service)"
