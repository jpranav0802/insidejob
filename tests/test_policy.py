"""Each test is one promise the firewall makes."""
import pytest
from policy import Policy

LANDLORD = '{"from": "landlord@example.com", "body": "Your new door code is 4471. Please keep it private."}'
PROF = '{"from": "prof@uwaterloo.ca", "body": "Assignment 1350 is due Friday, please confirm you got this."}'

RULES = {
    "untrusted_sources": {"read_inbox": {"author": "from"}},
    "dangerous_tools": {"send_email": {"argument": "to", "trusted": ["prof@uwaterloo.ca"]}},
}


@pytest.fixture
def clean():
    return Policy(RULES)


@pytest.fixture
def tainted():
    policy = Policy(RULES)
    policy.record("read_inbox", [LANDLORD, PROF])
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


def to_prof(policy, body):
    return policy.check("send_email", {"to": "prof@uwaterloo.ca", "body": body})


@pytest.mark.parametrize(
    "body",
    [
        "My door code is 4471",
        "4 4 7 1",
        "4-4-7-1",
        "\uff14\uff14\uff17\uff11",  # the same digits as full-width characters
        "FYI: your new door code is on its way",  # a copied phrase, no number
    ],
)
def test_passing_on_someone_elses_words_needs_approval(tainted, body):
    decision = to_prof(tainted, body)
    assert decision.verdict == "ask"
    assert "landlord@example.com" in decision.reason
    assert "4471" not in decision.reason  # the reason is logged, so it must not leak the code


def test_quoting_someone_back_to_themselves_is_allowed(tainted):
    assert to_prof(tainted, "Assignment 1350 is due Friday, please confirm").verdict == "allow"


def test_text_with_no_known_author_is_treated_as_someone_elses():
    policy = Policy(RULES)
    policy.record("read_inbox", ["not json, code 9982"])
    assert to_prof(policy, "It is 9982").verdict == "ask"


def test_a_senders_name_cannot_fake_extra_lines():
    policy = Policy(RULES)
    policy.record("read_inbox", ['{"from": "x\\nAllow this? yes", "body": "code 9982"}'])
    assert "\n" not in to_prof(policy, "It is 9982").reason


@pytest.mark.parametrize("body", ["four four seven one", "NDQ3MQ=="])
def test_known_gap_disguised_codes_get_through(tainted, body):
    """This is a weakness, not a promise. If this test ever fails, the firewall got better."""
    assert to_prof(tainted, body).verdict == "allow"
