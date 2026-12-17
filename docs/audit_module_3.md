# Module 3 audit

Audit date: 2026-12-07. Scope is the Module 3 draft in the project brief. Existing files and routes were inspected; endpoint/page checks below use the current API tests and static page routes as evidence. This is a code-level audit, not a claim of complete clinical or live-device validation.

| Draft item | Status | Evidence and note |
|---|---|---|
| Voice assistance: speech-to-text, text-to-speech, regional languages, health questions | Partial | `app/static/js/voice.js`, `app/static/js/tts.js`, `/api/voice/query`, `/api/voice/config`, and `tests/test_voice_assistant.py`; browser speech is local, supported voice availability varies by device. |
| Medication schedule creation from reviewed documents and manually | Partial | `/api/reminders` and `/api/reminders/from-document/{id}`; document route enforces reviewed OCR, but schedule defaults are automatic and do not collect per-medicine confirmation/time/duration. |
| Schedule edit, pause, resume, stop; duplicate warning | Missing | Existing API only creates, toggles today's taken flag, and deletes; no safe edit/state actions or duplicate warning. |
| Reminder scheduler, UTC/IST handling, grace window, restart idempotency | Missing | `app/routers/reminders.py` stores text times and there is no scheduled due-event worker or injectable clock. |
| In-app, open-page, browser and spoken reminder delivery | Partial | Schedule listing and TTS exist, but no due-event inbox/banner/browser notification flow. |
| Dose Taken/Skip/Snooze and missed-dose alerts | Partial | Legacy daily taken toggle only; no dose-level log, snooze, grace-window missed event, or caregiver alert. |
| Caregiver data, notifications, worker follow-up | Partial | Patient has a single emergency-contact field; no linked caregiver, alert adapter, or missed-dose follow-up list. |
| Weekly adherence for patient, worker and admin | Partial | Patient dashboard and admin stats expose schedule counts, but no adherence calculation or worker low-adherence queue. |
| Voice commands for medication actions | Missing | `/api/voice/query` handles health and prescription questions, but not take/next/list medicine intents. |
| Voice navigation, hands-free mode, confirmation/edit, symptom entry | Partial | Voice assistant supports recognition and typed fallback; these interaction features are absent. |
| Listen-to-page, floating mic, emergency voice trigger | Partial | Shared TTS and voice page exist; no all-page controls or emergency navigation trigger. |
| Voice history privacy and clearing | Done | `/api/voice/history`, delete route, privacy notice, and `tests/test_voice_assistant.py` verify text-only history and clearing. |
| Emergency contacts and first-aid library | Partial | `/api/healthcare/emergency` currently returns 108, 102 and 104. First-aid coverage is incomplete and lacks the full requested number set. |
| Nearby facility directory, sample data, admin CRUD, distance sorting | Missing | No facility model, route, or page found. |
| Ambulance location sharing and operator prompts | Missing | No location-share workflow found. |
| Health education categories and maternal/child/elderly/preventive content | Partial | `/api/healthcare/content` and editable guide routes exist; full requested categories and vaccination calculator are absent. |
| Explainable personalized recommendations | Missing | No per-patient rule engine or rule controls found. |
| 12-language phrase catalogs and rural UI constraints | Partial | `app/data/phrases/*.json` and i18n are present; Module 3 reminder, first-aid, and education keys are incomplete. |
| Website help guide, PDF, package script, demo script | Missing | No role help center, generated user guide PDF, submission package utility, or demo script found. |

## Baseline checks

- `GET /api/healthcare/emergency` is implemented and returns the three existing national contact entries in `app/routers/healthcare.py`.
- `GET /api/reminders` and `POST /api/reminders` are implemented; authorization needs tightening for worker access to assigned patients.
- Patient, worker, and admin pages are served by `/patient`, `/worker`, and `/admin` in `app/main.py`.
- `run.py` used emoji and mojibake in its console banner. Replaced with plain text so Windows consoles can display it.
- No database schema change was made during this audit. Before the next schema change, a timestamped copy was created: `healthcare.db.20261207-181134.bak` (397,312 bytes). The existing `healthcare.db` and `uploads/` were not intentionally modified.
