"""Optional reminder notification adapters. In-app alert rows remain the source of truth."""
import json
import logging
import os
from urllib.request import Request, urlopen

logger = logging.getLogger("villagecare.reminders")


class InAppNotifier:
    name = "in_app"
    tested = True

    def notify(self, event_id: int, patient_id: int) -> None:
        # The scheduler has already persisted a CaregiverAlert row.
        return None


class LogNotifier:
    name = "log"
    tested = True

    def notify(self, event_id: int, patient_id: int) -> None:
        logger.info("Missed dose alert created: event_id=%s patient_id=%s", event_id, patient_id)


class WebhookNotifier:
    name = "sms_webhook"
    tested = False

    def __init__(self, url: str):
        self.url = url

    def notify(self, event_id: int, patient_id: int) -> None:
        # This adapter only emits an event identifier. The receiving service
        # must be configured to resolve and deliver messages. Delivery is not
        # confirmed by VillageCare and this adapter is untested.
        body = json.dumps({"event": "missed_dose", "event_id": event_id, "patient_id": patient_id}).encode("utf-8")
        request = Request(self.url, data=body, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urlopen(request, timeout=3) as response:
                logger.info("Reminder webhook responded with status=%s; delivery remains unverified", response.status)
        except Exception as exc:
            logger.warning("Reminder webhook request failed: %s", type(exc).__name__)


def get_notifier():
    selected = os.getenv("REMINDER_NOTIFIER", "in_app").strip().lower()
    if selected == "log":
        return LogNotifier()
    if selected in {"webhook", "sms", "sms_webhook"}:
        url = os.getenv("REMINDER_WEBHOOK_URL", "").strip()
        if url:
            return WebhookNotifier(url)
        logger.warning("REMINDER_NOTIFIER requested webhook without REMINDER_WEBHOOK_URL; using in-app alerts")
    return InAppNotifier()
