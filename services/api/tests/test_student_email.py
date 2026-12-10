"""Institutional email domain rules (ADR 0023). Pure functions, no database."""

from __future__ import annotations

import pytest

from mealmind_api.modules.identity.student_email import domain_is_accepted, email_domain

DU = ["du.ac.bd"]


@pytest.mark.parametrize(
    "email",
    ["student@du.ac.bd", "Student@DU.AC.BD", "a.b-c@cse.du.ac.bd", "x@pharmacy.du.ac.bd"],
)
def test_accepted_domain_and_its_subdomains(email: str) -> None:
    assert domain_is_accepted(email, DU)


@pytest.mark.parametrize(
    "email",
    [
        "someone@gmail.com",
        "fake@evildu.ac.bd",  # not a subdomain, just a similar name
        "trick@du.ac.bd.example.com",
        "x@du.ac.bdx",
        "x@ac.bd",
        "no-at-sign",
        "",
        "x@",
    ],
)
def test_other_and_lookalike_domains_are_rejected(email: str) -> None:
    assert not domain_is_accepted(email, DU)


def test_no_domains_means_nobody_qualifies() -> None:
    assert not domain_is_accepted("student@du.ac.bd", [])


def test_email_domain_is_lowercase_and_uses_the_last_at() -> None:
    assert email_domain("Weird@Name@CSE.DU.AC.BD") == "cse.du.ac.bd"
    assert email_domain("x@du.ac.bd.") == "du.ac.bd"
