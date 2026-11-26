from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest

from claims_core.db.claims_repo import ClaimNotFound, ClaimRepository
from claims_core.domain.enums import ClaimStatus as S
from claims_core.domain.lifecycle import IllegalTransition

pytestmark = pytest.mark.integration


def new_claim(repo: ClaimRepository, claim_id: str = "CLM-0001"):
    return repo.create_claim(
        claim_id=claim_id,
        policy_number="HO3-1000001",
        reported_date=date(2026, 2, 16),
        cat_event_code="FREEZE-2026-02",
        actor="system:test",
    )


def test_create_claim_starts_received_with_an_event(pool):
    repo = ClaimRepository(pool)
    claim = new_claim(repo)
    assert claim.status == S.RECEIVED
    history = repo.status_history("CLM-0001")
    assert [(e.from_status, e.to_status) for e in history] == [(None, S.RECEIVED)]


def test_transition_updates_status_and_appends_event(pool):
    repo = ClaimRepository(pool)
    new_claim(repo)
    claim = repo.transition("CLM-0001", S.EXTRACTED, actor="system:test", reason="ok")
    assert claim.status == S.EXTRACTED
    assert repo.get_claim("CLM-0001").status == S.EXTRACTED
    assert repo.status_history("CLM-0001")[-1].reason == "ok"


def test_illegal_transition_changes_nothing(pool):
    repo = ClaimRepository(pool)
    new_claim(repo)
    with pytest.raises(IllegalTransition):
        repo.transition("CLM-0001", S.CHECKED, actor="system:test")
    assert repo.get_claim("CLM-0001").status == S.RECEIVED
    assert len(repo.status_history("CLM-0001")) == 1


def test_transition_unknown_claim_raises(pool):
    with pytest.raises(ClaimNotFound):
        ClaimRepository(pool).transition("nope", S.EXTRACTED, actor="system:test")


def test_failed_increments_attempts_and_requeue_returns_to_failed_from(pool):
    repo = ClaimRepository(pool)
    new_claim(repo)
    repo.transition("CLM-0001", S.EXTRACTED, actor="system:test")
    failed = repo.transition("CLM-0001", S.FAILED, actor="system:test", reason="llm timeout")
    assert failed.attempts == 1
    assert repo.requeue_failed(max_attempts=3, actor="system:test") == ["CLM-0001"]
    assert repo.get_claim("CLM-0001").status == S.EXTRACTED


def test_requeue_skips_claims_over_max_attempts(pool):
    repo = ClaimRepository(pool)
    new_claim(repo)
    repo.transition("CLM-0001", S.FAILED, actor="system:test")
    assert repo.requeue_failed(max_attempts=1, actor="system:test") == []
    assert repo.get_claim("CLM-0001").status == S.FAILED


def test_lease_next_hands_out_each_claim_once(pool):
    repo = ClaimRepository(pool)
    for i in range(3):
        new_claim(repo, f"CLM-000{i}")
    leased = [repo.lease_next([S.RECEIVED], owner="w1") for _ in range(4)]
    ids = [c.claim_id for c in leased if c is not None]
    assert sorted(ids) == ["CLM-0000", "CLM-0001", "CLM-0002"]
    assert leased[-1] is None


def test_lease_next_is_safe_under_concurrency(pool):
    repo = ClaimRepository(pool)
    for i in range(5):
        new_claim(repo, f"CLM-{i:04d}")
    with ThreadPoolExecutor(max_workers=5) as ex:
        results = list(ex.map(lambda n: repo.lease_next([S.RECEIVED], owner=f"w{n}"), range(5)))
    ids = [c.claim_id for c in results if c is not None]
    assert len(ids) == len(set(ids)) == 5


def test_transition_clears_lease_so_next_stage_can_lease(pool):
    repo = ClaimRepository(pool)
    new_claim(repo)
    assert repo.lease_next([S.RECEIVED], owner="w1") is not None
    repo.transition("CLM-0001", S.EXTRACTED, actor="system:test")
    assert repo.lease_next([S.EXTRACTED], owner="w2").claim_id == "CLM-0001"


def test_transition_inside_caller_transaction_rolls_back_together(pool):
    repo = ClaimRepository(pool)
    new_claim(repo)
    with pytest.raises(RuntimeError), pool.connection() as conn, conn.transaction():
        repo.transition("CLM-0001", S.EXTRACTED, actor="system:test", conn=conn)
        raise RuntimeError("boom")
    assert repo.get_claim("CLM-0001").status == S.RECEIVED
