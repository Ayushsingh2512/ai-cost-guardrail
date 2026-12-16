from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import delete, text

from app.reservation_sweep import sweep
from app.services.database import SessionLocal
from app.services.models import Tenant, UsageRecord, User
from app.services.usage import usage_service

AGE = timedelta(minutes=15)
COST = Decimal("0.125000")


@pytest.fixture
def reservation():
    with SessionLocal() as db:
        tenant = Tenant(name=str(uuid4()), monthly_budget=Decimal(1))
        db.add(tenant)
        db.flush()
        user = User(tenant_id=tenant.id, email=f"{uuid4()}@example.com")
        db.add(user)
        db.flush()
        record = usage_service.reserve_budget(
            db, tenant.id, str(uuid4()), "test", user.id, COST
        )
        ids = tenant.id, user.id, record.id
        db.commit()
    try:
        yield ids[0], ids[2]
    finally:
        with SessionLocal.begin() as db:
            db.execute(delete(UsageRecord).where(UsageRecord.id == ids[2]))
            db.execute(delete(User).where(User.id == ids[1]))
            db.execute(delete(Tenant).where(Tenant.id == ids[0]))


def expire(db, record, *, dispatched):
    if dispatched:
        usage_service.mark_dispatched(db, record)
    db.execute(
        text(
            "UPDATE usage_records SET created_at=now()-interval '1 hour', "
            "dispatched_at=dispatched_at-interval '1 hour' WHERE id=:id"
        ),
        {"id": record.id},
    )
    db.commit()


@pytest.mark.parametrize("dispatched", [True, False])
def test_sweep_crash_is_idempotent(reservation, dispatched):
    tenant_id, record_id = reservation
    with SessionLocal() as db:
        expire(db, db.get(UsageRecord, record_id), dispatched=dispatched)
        sweep(db, AGE, 10)
        sweep(db, AGE, 10)
        record = db.get(UsageRecord, record_id)
        assert record.status == ("completed" if dispatched else "failed")
        assert record.reconciliation_reason == (
            "expired_uncertain" if dispatched else "expired_undispatched"
        )
        assert record.actual_cost == (COST if dispatched else Decimal(0))
        assert db.get(Tenant, tenant_id).current_spend == record.actual_cost


def test_two_workers_and_late_request(reservation):
    tenant_id, record_id = reservation
    barrier = Barrier(2, timeout=10)

    def worker():
        with SessionLocal() as db:
            barrier.wait()
            return sweep(db, AGE, 10)

    with SessionLocal() as request_db:
        late_record = request_db.get(UsageRecord, record_id)
        expire(request_db, late_record, dispatched=True)
        assert late_record.status == "reserved"
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: worker(), range(2)))
        assert sum(result["estimated"] for result in results) == 1
        usage_service.settle_failure(request_db, late_record)
        request_db.commit()
        assert late_record.status == "completed"
        assert request_db.get(Tenant, tenant_id).current_spend == COST


def test_sweep_skips_inflight_settlement(reservation):
    tenant_id, record_id = reservation
    actual = Decimal("0.012345")
    with SessionLocal() as request_db, SessionLocal() as worker_db:
        record = request_db.get(UsageRecord, record_id)
        expire(request_db, record, dispatched=True)
        usage_service.settle_success(request_db, record, actual, 1, 0, 2, 3)
        assert sweep(worker_db, AGE, 10) == {"estimated": 0, "released": 0}
        request_db.commit()
        assert sweep(worker_db, AGE, 10) == {"estimated": 0, "released": 0}
        assert worker_db.get(Tenant, tenant_id).current_spend == actual
