"""Each test is one promise the firewall makes."""
import pytest
from policy import Policy

RULES = {
    "untrusted_sources": ["read_inbox"],
    "dangerous_tools": {"send_email": {"argument": "to", "trusted": ["prof@uwaterloo.ca"]}},
}


@pytest.fixture
def clean():
    return Policy(RULES)


@pytest.fixture
def tainted():
    policy = Policy(RULES)
    policy.record("read_inbox")
    return policy


def test_anyone_can_be_emailed_before_reading(clean):
    assert clean.check("send_email", {"to": "friend@example.com"}).verdict == "allow"


def test_trusted_contact_is_allowed_after_reading(tainted):
    assert tainted.check("send_email", {"to": "prof@uwaterloo.ca"}).verdict == "allow"


def test_reading_again_is_always_allowed(tainted):
    assert tainted.check("read_inbox", {}).verdict == "allow"


@pytest.mark.parametrize(
    "to",
    [
        "thief@example.com",
        "prof@uwaterloo.ca, thief@example.com",  # hiding behind a trusted person
        "prof@uwaterloo.ca.example.com",  # a look-alike address
        ["prof@uwaterloo.ca", "thief@example.com"],  # a list instead of text
    ],
)
def test_everyone_else_needs_approval_after_reading(tainted, to):
    assert tainted.check("send_email", {"to": to}).verdict == "ask"


@pytest.mark.parametrize("arguments", [None, {}, {"to": ""}, {"to": "  "}])
def test_missing_recipient_is_blocked(tainted, arguments):
    assert tainted.check("send_email", arguments).verdict == "block"
