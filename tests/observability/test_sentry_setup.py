"""Sentry is optional: no SENTRY_DSN means nothing happens; with one, customer text never leaves."""
from observability.sentry import init_sentry, scrub_event, sentry_options


def test_no_dsn_means_sentry_stays_off():
    called = []
    assert sentry_options({}) is None
    assert sentry_options({"SENTRY_DSN": "   "}) is None
    assert init_sentry({}, init=lambda **kw: called.append(kw)) is False
    assert called == []


def test_with_a_dsn_the_safe_options_are_used():
    env = {"SENTRY_DSN": "https://key@o1.ingest.sentry.io/1"}
    options = sentry_options(env)
    assert options["dsn"] == env["SENTRY_DSN"]
    assert options["send_default_pii"] is False
    assert options["max_request_body_size"] == "never"
    assert options["environment"] == "development"
    assert options["traces_sample_rate"] == 1.0
    assert options["before_send"] is scrub_event


def test_staging_runs_in_production_mode_but_reports_as_staging():
    base = {"SENTRY_DSN": "https://key@o1.ingest.sentry.io/1", "APP_ENV": "production"}
    options = sentry_options({**base, "SENTRY_ENVIRONMENT": "Staging"})
    assert options["environment"] == "staging"
    assert options["traces_sample_rate"] == 1.0  # every staging trace, so a test run can be followed
    assert sentry_options({**base, "SENTRY_ENVIRONMENT": "  "})["environment"] == "production"


def test_production_samples_fewer_traces_and_an_override_wins():
    base = {"SENTRY_DSN": "https://key@o1.ingest.sentry.io/1"}
    assert sentry_options({**base, "APP_ENV": "production"})["traces_sample_rate"] == 0.1
    assert sentry_options({**base, "SENTRY_TRACES_SAMPLE_RATE": "0.5"})["traces_sample_rate"] == 0.5
    assert sentry_options({**base, "SENTRY_TRACES_SAMPLE_RATE": "nonsense"})["traces_sample_rate"] == 1.0


def test_init_passes_the_options_through_and_reports_on():
    called = []
    on = init_sentry({"SENTRY_DSN": "https://key@o1.ingest.sentry.io/1"}, init=lambda **kw: called.append(kw))
    assert on is True and called[0]["dsn"].startswith("https://")


def test_scrub_removes_bodies_cookies_credentials_emails_and_keys():
    event = {
        "request": {
            "data": {"message": "where is my order, I am jane@example.com"},
            "cookies": {"session": "abc"},
            "headers": {"Authorization": "Bearer xyz", "X-Api-Key": "k", "User-Agent": "curl"},
            "url": "http://127.0.0.1:8000/v1/chat",
        },
        "extra": {"email": "jane@example.com", "case": "c1"},
        "exception": {"values": [{"type": "ValueError", "value": "bad key sk_test_abc123 for jane@example.com"}]},
        "logentry": {"message": "failed for jane@example.com"},
        "user": {"email": "jane@example.com", "ip_address": "1.2.3.4"},
    }
    clean = scrub_event(event, {})
    assert "data" not in clean["request"] and "cookies" not in clean["request"]
    assert "Authorization" not in clean["request"]["headers"] and "X-Api-Key" not in clean["request"]["headers"]
    assert clean["request"]["headers"]["User-Agent"] == "curl"
    assert clean["request"]["url"].endswith("/v1/chat")
    assert clean["extra"]["email"] == "[redacted]" and clean["extra"]["case"] == "c1"
    assert "sk_test_abc123" not in str(clean) and "jane@example.com" not in str(clean)
    assert "user" not in clean


def test_scrub_never_drops_an_event_it_cannot_parse():
    assert scrub_event({"weird": object()}, {}) is not None
    assert scrub_event({}, {}) == {}


def test_the_test_suite_can_never_report_to_sentry():
    """Some evaluation modules call load_dotenv() on import, which would pull the developer's real
    DSN into the test process and post deliberate test errors into their real Sentry project.
    conftest pins SENTRY_DSN to empty first, and load_dotenv never overwrites a variable that is set."""
    import os

    from dotenv import load_dotenv

    load_dotenv(override=False)
    assert os.environ.get("SENTRY_DSN") == ""
    assert sentry_options(os.environ) is None
