from app.llm.quota import Quota


class FakeClock:
    def __init__(self, start=1_704_067_200.0):
        self.now = start

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def _quota(clock, **overrides):
    values = dict(rpm=10, rpd=100, tpm=8000, tpd=200000, max_completion_tokens=700, clock=clock)
    values.update(overrides)
    return Quota(**values)


def test_rpm_limit_and_reset():
    clock = FakeClock()
    quota = _quota(clock, rpm=2, tpm=100000)
    assert quota.can_reserve(10, 10)
    quota.reserve(10, 10)
    quota.reserve(10, 10)
    assert not quota.can_reserve(10, 10)
    clock.advance(61)
    assert quota.can_reserve(10, 10)


def test_tpm_reservation_uses_full_completion_budget():
    clock = FakeClock()
    quota = _quota(clock, tpm=250, max_completion_tokens=100)
    assert quota.can_reserve(50)
    quota.reserve(50)
    assert not quota.can_reserve(50)
    quota.reconcile(150, 50, 20)
    assert quota.can_reserve(50)


def test_header_sync_restores_daily_remaining():
    clock = FakeClock()
    quota = _quota(clock)
    quota.sync_headers({
        "x-ratelimit-remaining-requests": "3",
        "x-ratelimit-remaining-tokens": "7500",
    })
    assert quota.header_remaining_requests == 3
    quota.header_remaining_requests = 0
    assert not quota.can_reserve(10, 10)


def test_pause_and_disable():
    clock = FakeClock()
    quota = _quota(clock)
    quota.pause(5)
    assert not quota.can_reserve(10, 10)
    clock.advance(6)
    assert quota.can_reserve(10, 10)
    quota.disable()
    assert not quota.can_reserve(10, 10)
