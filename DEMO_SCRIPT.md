# VillageCare demonstration script

Allow about 10 minutes. Use a local test installation and synthetic records. Do not enter real patient information during a public demonstration.

## Prepare

1. Start VillageCare using the Windows or Linux steps in [README.md](README.md).
2. Confirm `/health` reports a connected database. Confirm Tesseract and Hindi language data if demonstrating OCR.
3. Use the demo logins listed in README. The patient, worker, and administrator accounts are seeded for demonstration; change their passwords before shared or deployed use.
4. Keep `SECRET_KEY`, `DATABASE_URL`, `VISION_API_KEY`, and webhook URLs private. Online handwriting reading remains disabled unless `VISION_PROVIDER` is configured, and every upload still needs consent.

## Walkthrough

1. **Patient:** sign in, open Help, switch to Hindi and back to English, and use Listen. Show the upload/check/understand sequence with a synthetic sample prescription. Review the extracted draft before opening its explanation.
2. **Patient:** show a medicine reminder and mark one dose taken or skipped. Explain that this records the user's action and cannot verify that a dose was taken.
3. **Worker:** sign in, open Medical Translation, and select **Load sample record**. Point out the visible sample-record notice, then translate the practice text. This is not a patient's scan.
4. **Worker:** open health education and follow-up tools. Explain that assigned patients appear according to the worker account and that recommendations are limited prompts.
5. **Administrator:** show account/content management and system status. Explain that administrator access does not include patient medical records.
6. **Patient:** open Health Guides and Emergency Assistance. Explain that facility locations are sample data and phone/service details should be confirmed locally.

## Limitations to say aloud

- OCR and translation can be wrong. A person must compare medicine details with the original prescription.
- The app does not diagnose, prescribe, dispatch an ambulance, or confirm delivery of reminder messages.
- Optional webhook notifications are untested. Browser reminders require the patient page to stay open.
- Health content, emergency process details, vaccine dates, and facilities need local clinician or authority review before real use.
- Hindi and ten additional phrase packs remain drafts that need native-speaker review. The app's English/Hindi Help guide has not had independent language review.
- The standard PDF is English. Print the Hindi Help page from a device with a Devanagari font installed.
