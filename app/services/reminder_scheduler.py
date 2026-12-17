from datetime import datetime, timedelta, time
from datetime import timezone
from sqlalchemy.orm import Session
from app.config import REMINDER_GRACE_MINUTES
from app.models import MedicationSchedule, DoseEvent, DoseLog, CaregiverAlert, Patient

IST = timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")
UTC = timezone.utc


def _times(value):
    result = []
    for raw in (value or "").split(","):
        raw = raw.strip()
        if not raw or "needed" in raw.lower() or "sos" in raw.lower():
            continue
        for fmt in ("%I:%M %p", "%H:%M"):
            try:
                result.append(datetime.strptime(raw, fmt).time())
                break
            except ValueError:
                continue
    return result


def run_reminder_tick(db: Session, now_utc=None, grace_minutes=None):
    """Create due events and mark overdue events once; now_utc is injectable and naive UTC."""
    now = now_utc or datetime.utcnow()
    grace = grace_minutes if grace_minutes is not None else REMINDER_GRACE_MINUTES
    local_now = now.replace(tzinfo=UTC).astimezone(IST)
    created = 0
    schedules = db.query(MedicationSchedule).filter(MedicationSchedule.status == "active").all()
    for schedule in schedules:
        # created_at is stored as naive UTC. It is the activation boundary for
        # legacy schedules too, so the scheduler never invents doses from
        # before a reminder was configured.
        activated_at = schedule.created_at
        try:
            start = datetime.strptime(schedule.start_date or local_now.date().isoformat(), "%Y-%m-%d").date()
        except ValueError:
            continue
        end = None
        if schedule.end_date:
            try:
                end = datetime.strptime(schedule.end_date, "%Y-%m-%d").date()
            except ValueError:
                try:
                    end = start + timedelta(days=max(0, int(schedule.duration_days or schedule.end_date) - 1))
                except (ValueError, TypeError):
                    end = None
        for day_offset in (0, -1):
            due_day = local_now.date() + timedelta(days=day_offset)
            if due_day < start or (end and due_day > end):
                continue
            for due_time in _times(schedule.reminder_time):
                local_due = datetime.combine(due_day, due_time, tzinfo=IST)
                due_utc = local_due.astimezone(UTC).replace(tzinfo=None)
                if due_utc > now:
                    continue
                if activated_at and due_utc < activated_at:
                    continue
                event = db.query(DoseEvent).filter_by(schedule_id=schedule.id, due_at_utc=due_utc).first()
                if not event:
                    # A tick that starts after the grace period cannot prove
                    # that the person had a chance to act. Skip that stale
                    # occurrence instead of creating a false missed alert.
                    if now >= due_utc + timedelta(minutes=grace):
                        continue
                    event = DoseEvent(schedule_id=schedule.id, patient_id=schedule.patient_id, due_at_utc=due_utc)
                    db.add(event)
                    db.flush()
                    created += 1
                if event.status == "due" and now >= due_utc + timedelta(minutes=grace):
                    event.status = "missed"
                    if not db.query(DoseLog).filter_by(event_id=event.id).first():
                        db.add(DoseLog(event_id=event.id, patient_id=event.patient_id, action="missed", action_at_utc=now))
                    if not db.query(CaregiverAlert).filter_by(event_id=event.id).first():
                        db.add(CaregiverAlert(patient_id=event.patient_id, event_id=event.id,
                                              message=f"A scheduled dose of {schedule.medicine_name} was missed."))
                        from app.services.reminder_notifier import get_notifier, WebhookNotifier
                        notifier = get_notifier()
                        patient_row = db.query(Patient).filter_by(id=event.patient_id).first()
                        if not isinstance(notifier, WebhookNotifier) or (patient_row and bool(patient_row.caregiver_consent)):
                            notifier.notify(event.id, event.patient_id)
    db.commit()
    return created


def list_open_events(db: Session, patient_id: int, now_utc=None):
    now = now_utc or datetime.utcnow()
    return db.query(DoseEvent).filter(
        DoseEvent.patient_id == patient_id,
        DoseEvent.status.in_(["due", "missed"]),
        (DoseEvent.snoozed_until_utc.is_(None) | (DoseEvent.snoozed_until_utc <= now)),
    ).order_by(DoseEvent.due_at_utc.asc()).all()


def log_dose_action(db: Session, event: DoseEvent, action: str, now_utc=None):
    now = now_utc or datetime.utcnow()
    if action == "snooze10":
        event.snoozed_until_utc = now + timedelta(minutes=10)
    elif action == "snooze30":
        event.snoozed_until_utc = now + timedelta(minutes=30)
    elif action in {"taken", "skip"}:
        event.status = action
        db.add(DoseLog(event_id=event.id, patient_id=event.patient_id, action=action, action_at_utc=now))
    else:
        raise ValueError("Unsupported dose action")
    db.commit()
