from datetime import datetime, timedelta

from app.database import SessionLocal
from app.config import SCHEDULER_ENABLED
from app.main import app  # initializes the isolated test schema and demo patient
from app.models import DoseEvent, MedicationSchedule, Patient, User
from app.services.reminder_scheduler import log_dose_action, run_reminder_tick


def test_background_scheduler_is_disabled_in_test_environment():
    assert SCHEDULER_ENABLED is False


def _utc(ist_day, hour, minute):
    local = datetime.fromisoformat(f"{ist_day}T{hour:02d}:{minute:02d}:00")
    return local - timedelta(hours=5, minutes=30)


def _new_schedule(db, reminder_time, created_at, start_date="2026-12-07", end_date="2026-12-09"):
    patient = db.query(Patient).join(User).filter(User.username == "patient1").one()
    schedule = MedicationSchedule(
        patient_id=patient.id,
        medicine_name="Scheduler test medicine",
        dosage="one tablet",
        frequency="once daily",
        reminder_time=reminder_time,
        start_date=start_date,
        end_date=end_date,
        status="active",
        created_at=created_at,
    )
    db.add(schedule)
    db.commit()
    db.refresh(schedule)
    return schedule


def _remove_schedule(db, schedule):
    db.query(DoseEvent).filter_by(schedule_id=schedule.id).delete(synchronize_session=False)
    db.delete(schedule)
    db.commit()


def test_activation_boundary_and_restart_idempotency():
    db = SessionLocal()
    schedule = None
    try:
        # Created at 15:00 IST: today's 08:00 occurrence predates activation.
        schedule = _new_schedule(db, "08:00 AM", _utc("2026-12-07", 15, 0))
        assert run_reminder_tick(db, now_utc=_utc("2026-12-07", 15, 0), grace_minutes=60) == 0
        assert db.query(DoseEvent).filter_by(schedule_id=schedule.id).count() == 0

        next_morning = _utc("2026-12-08", 8, 0)
        assert run_reminder_tick(db, now_utc=next_morning, grace_minutes=60) == 1
        assert run_reminder_tick(db, now_utc=next_morning, grace_minutes=60) == 0
        expected_due = _utc("2026-12-08", 8, 0)
        event = db.query(DoseEvent).filter_by(schedule_id=schedule.id).one()
        assert event.due_at_utc == expected_due
        assert event.status == "due"

        # A fresh session represents a process restart. The unique persisted
        # schedule/time pair still prevents a duplicate event.
        schedule_id = schedule.id
        db.close()
        db = SessionLocal()
        assert run_reminder_tick(db, now_utc=next_morning, grace_minutes=60) == 0
        event = db.query(DoseEvent).filter_by(schedule_id=schedule_id).one()
        log_dose_action(db, event, "taken", now_utc=next_morning)
        assert event.status == "taken"
    finally:
        if schedule is not None:
            schedule = db.get(MedicationSchedule, schedule.id)
            if schedule:
                _remove_schedule(db, schedule)
        db.close()


def test_day_boundaries_grace_and_stale_occurrences():
    db = SessionLocal()
    schedule = None
    try:
        schedule = _new_schedule(
            db,
            "12:00 AM, 08:00 AM, 11:55 PM",
            _utc("2026-12-06", 0, 0),
            start_date="2026-12-06",
            end_date="2026-12-08",
        )
        # At 00:05 the midnight dose and 23:55 dose from the prior local day
        # are within the grace period and are created, not missed.
        assert run_reminder_tick(db, now_utc=_utc("2026-12-07", 0, 5), grace_minutes=60) == 2
        events = db.query(DoseEvent).filter_by(schedule_id=schedule.id).all()
        assert len(events) == 2
        assert all(event.status == "due" for event in events)

        # 23:55 produces its event. The 08:00 dose was stale by many hours and
        # cannot be called missed because no due event existed during its grace.
        assert run_reminder_tick(db, now_utc=_utc("2026-12-07", 23, 55), grace_minutes=60) == 1
        assert db.query(DoseEvent).filter_by(schedule_id=schedule.id).count() == 3
        # The next local midnight occurrence is also within grace.
        assert run_reminder_tick(db, now_utc=_utc("2026-12-08", 0, 54), grace_minutes=60) == 1
        late_event = db.query(DoseEvent).filter_by(
            schedule_id=schedule.id, due_at_utc=_utc("2026-12-07", 23, 55)
        ).one()
        assert late_event.status == "due"
        run_reminder_tick(db, now_utc=_utc("2026-12-08", 0, 56), grace_minutes=60)
        assert late_event.status == "missed"
    finally:
        if schedule is not None:
            schedule = db.get(MedicationSchedule, schedule.id)
            if schedule:
                _remove_schedule(db, schedule)
        db.close()
