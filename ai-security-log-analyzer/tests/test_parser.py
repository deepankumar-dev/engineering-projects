from src.parser import line_hash, parse_line

ACCEPTED = "Sep  3 14:22:07 prod-web-01 sshd[10234]: Accepted password for deploy from 10.0.1.5 port 51515 ssh2"
FAILED = "Sep  3 14:22:09 prod-web-01 sshd[10235]: Failed password for root from 203.0.113.5 port 51516 ssh2"
FAILED_INVALID = (
    "Sep  3 14:22:11 prod-web-01 sshd[10236]: Failed password for invalid user admin "
    "from 203.0.113.5 port 51517 ssh2"
)
MALFORMED = "this is not a valid sshd line at all"


def test_parse_accepted_login():
    result = parse_line(ACCEPTED, year=2026)
    assert result is not None
    assert result["action"] == "login_success"
    assert result["success"] is True
    assert result["source_ip"] == "10.0.1.5"
    assert result["username"] == "deploy"
    assert result["timestamp"].month == 9
    assert result["timestamp"].day == 3


def test_parse_failed_login():
    result = parse_line(FAILED, year=2026)
    assert result is not None
    assert result["action"] == "login_failure"
    assert result["success"] is False
    assert result["username"] == "root"


def test_parse_failed_invalid_user():
    result = parse_line(FAILED_INVALID, year=2026)
    assert result is not None
    assert result["action"] == "invalid_user"
    assert result["success"] is False
    assert result["username"] == "admin"


def test_parse_malformed_line_returns_none():
    assert parse_line(MALFORMED) is None


def test_line_hash_is_stable_and_distinct():
    assert line_hash(ACCEPTED) == line_hash(ACCEPTED)
    assert line_hash(ACCEPTED) != line_hash(FAILED)
