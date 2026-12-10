"""Email backends: dev outbox, SMTP (with a fake server, no network) and settings checks."""

from __future__ import annotations

import json
import smtplib
import ssl
from pathlib import Path
from typing import Any, ClassVar

import pytest
from pydantic import ValidationError

from mealmind_api.core.config import Settings
from mealmind_api.modules.identity import email as mail

MESSAGE = mail.EmailMessage(
    to="student@example.com",
    subject="Confirm your MealMind email address",
    body="Open http://127.0.0.1:3000/verify-email?token=abc",
    kind="email_verification",
)


def smtp_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "environment": "test",
        "email_backend": "smtp",
        "smtp_host": "smtp.example.com",
        "smtp_port": 587,
        "smtp_username": "sender@example.com",
        "smtp_password": "app-password",
        "smtp_from": "MealMind <sender@example.com>",
        **overrides,
    }
    return Settings(_env_file=None, **values)


class FakeSMTP:
    instances: ClassVar[list[FakeSMTP]] = []

    def __init__(self, host: str, port: int, timeout: float, **kwargs: Any) -> None:
        self.host, self.port, self.timeout, self.kwargs = host, port, timeout, kwargs
        self.calls: list[str] = []
        self.sent: list[Any] = []
        FakeSMTP.instances.append(self)

    def __enter__(self) -> FakeSMTP:
        return self

    def __exit__(self, *exc: object) -> None:
        self.calls.append("quit")

    def starttls(self, context: Any) -> None:
        assert context.verify_mode is not None  # certificates are verified
        self.calls.append("starttls")

    def login(self, user: str, password: str) -> None:
        self.calls.append(f"login:{user}:{password}")

    def send_message(self, message: Any) -> None:
        self.calls.append("send")
        self.sent.append(message)


@pytest.fixture(autouse=True)
def fake_smtp(monkeypatch: pytest.MonkeyPatch) -> type[FakeSMTP]:
    FakeSMTP.instances = []
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTP)
    return FakeSMTP


def test_smtp_uses_starttls_login_and_sends_a_plain_text_message() -> None:
    mail.send_email(MESSAGE, smtp_settings())
    (server,) = FakeSMTP.instances
    assert (server.host, server.port) == ("smtp.example.com", 587)
    assert server.calls == ["starttls", "login:sender@example.com:app-password", "send", "quit"]
    sent = server.sent[0]
    assert sent["To"] == "student@example.com"
    assert sent["From"] == "MealMind <sender@example.com>"
    assert sent["Subject"] == MESSAGE.subject
    assert "verify-email?token=abc" in sent.get_content()


def test_port_465_uses_implicit_tls_without_starttls() -> None:
    mail.send_email(MESSAGE, smtp_settings(smtp_port=465))
    (server,) = FakeSMTP.instances
    assert "context" in server.kwargs
    assert "starttls" not in server.calls


def test_smtp_failure_becomes_a_clear_503_without_leaking_details(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def refuse(self: FakeSMTP, user: str, password: str) -> None:
        raise smtplib.SMTPAuthenticationError(535, b"bad credentials for sender@example.com")

    monkeypatch.setattr(FakeSMTP, "login", refuse)
    with pytest.raises(mail.EmailDeliveryError) as raised:
        mail.send_email(MESSAGE, smtp_settings())
    assert raised.value.status_code == 503
    assert "student@example.com" not in caplog.text
    assert "app-password" not in caplog.text
    assert "SMTPAuthenticationError" in caplog.text


def test_dev_outbox_still_writes_files(tmp_path: Path) -> None:
    settings = Settings(_env_file=None, environment="test", dev_mail_outbox_dir=str(tmp_path))
    mail.send_email(MESSAGE, settings)
    (written,) = list(tmp_path.glob("*.json"))
    assert json.loads(written.read_text())["subject"] == MESSAGE.subject
    assert FakeSMTP.instances == []


@pytest.mark.parametrize(
    ("overrides", "problem"),
    [
        ({"smtp_host": None}, "SMTP_HOST"),
        ({"smtp_from": None}, "SMTP_FROM"),
        ({"smtp_password": None}, "SMTP_USERNAME and SMTP_PASSWORD"),
    ],
)
def test_incomplete_smtp_settings_are_rejected(overrides: dict[str, Any], problem: str) -> None:
    with pytest.raises(ValidationError, match=problem):
        smtp_settings(**overrides)


def test_smtp_is_allowed_in_production() -> None:
    settings = smtp_settings(environment="production", auth_secret_key="s" * 40)
    assert settings.email_backend == "smtp"


def test_smtp_ssl_context_falls_back_when_default_store_is_empty(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    class FakeContext:
        def __init__(self) -> None:
            self.loaded: list[str | None] = []
            self.verify_mode = ssl.CERT_REQUIRED
            self.check_hostname = True

        def cert_store_stats(self) -> dict[str, int]:
            return {"x509_ca": 0}

        def load_verify_locations(self, cafile: str | None = None) -> None:
            self.loaded.append(cafile)

    fake = FakeContext()
    ca_file = tmp_path / "cert.pem"
    ca_file.write_text("dummy", encoding="utf-8")
    monkeypatch.setattr(ssl, "create_default_context", lambda: fake)
    monkeypatch.setattr(mail, "_SYSTEM_CA_BUNDLES", (str(tmp_path / "missing.pem"), str(ca_file)))

    ctx: Any = mail._smtp_ssl_context()
    assert ctx is fake
    assert fake.loaded == [str(ca_file)]
    assert ctx.verify_mode == ssl.CERT_REQUIRED
    assert ctx.check_hostname is True
