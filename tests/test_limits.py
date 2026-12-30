from app.limits import DailyCap, RateLimit


def test_rate_limit_is_per_visitor_and_recovers():
    rate = RateLimit(2, window=60)
    assert rate.allow("a", now=0) and rate.allow("a", now=1)
    assert not rate.allow("a", now=59)
    assert rate.allow("b", now=59)
    assert rate.allow("a", now=60)


def test_daily_cap_survives_a_restart_and_resets_the_next_day(tmp_path):
    path = str(tmp_path / "cap.db")
    first = DailyCap(path, 2)
    assert first.spend("2026-01-01") and first.spend("2026-01-01")
    assert not first.spend("2026-01-01")
    assert not DailyCap(path, 2).spend("2026-01-01")
    assert first.spend("2026-01-02")


def test_a_cap_of_zero_means_none():
    assert not DailyCap(":memory:", 0).spend()
