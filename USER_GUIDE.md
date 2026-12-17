# VillageCare User Guide

This guide explains the main tasks for patients, healthcare workers, and administrators. The English and Hindi step-by-step guide is available from each dashboard's **Help** link and is maintained in [docs/guide/content.json](docs/guide/content.json). The in-app page can read the guide aloud and open the browser print dialog.

## Sign in

For a local demonstration, use the demo accounts in [README.md](README.md). Change demo passwords before using a shared or deployed instance. Patient and worker accounts can also be registered from the welcome page; administrators are created by the deployment owner.

## Patient

1. Choose English or Hindi from Language Settings.
2. Upload a clear medical document.
3. Compare the extracted draft with the original and correct it before saving.
4. Open the plain-language explanation after the text is reviewed.
5. Set reminders only from a reviewed prescription or enter them yourself. Check the medicine label and prescriber's directions.

## Healthcare worker

1. Register a patient from Patient Registration. The patient is assigned to your worker account.
2. Open records only for patients assigned to you.
3. Compare extracted text with the source and save corrections before explaining it.
4. Use follow-up tools to review reminder events and contact details. Events do not prove that a dose was taken.
5. Use **Load sample record** only for practice. It is clearly marked and is not a patient's scan.

## Administrator

1. Maintain accounts, worker assignments, public health content, and facility details.
2. Review local health content and sample facility data before using them in a community setting.
3. Use system status to check database and text-reading availability. Administrators do not have access to patient medical records.
4. Keep `SECRET_KEY`, database credentials, and optional handwriting provider keys private on the server.

## Medical safety and privacy

VillageCare is a communication and learning aid. It does not diagnose illness or replace a doctor, pharmacist, or health worker. Confirm medicine name, amount, timing, and duration against the original prescription. Never guess an unreadable field or change treatment based on an app suggestion. In India, call 112 or 108 for emergency help.

Printed text reading runs locally with Tesseract. Optional online handwriting reading is disabled by default and asks for consent on each upload. If enabled, the image is resized and metadata is removed before sending. No app log or API status response should contain the provider key or image contents. Hindi OCR needs `hin.traineddata`; installation steps are in [README.md](README.md).

## Printing

Use the Help page's **Print this guide** button for a role-specific copy. The generated PDF is English. For a Hindi printout, use the browser print dialog on a device with a Devanagari font installed; this distribution does not bundle a Hindi font.

## Complete Project Documentation

- Full Role-Based User Manual: [docs/USER_MANUAL.md](docs/USER_MANUAL.md)
- System Architecture: [docs/SYSTEM_ARCHITECTURE.md](docs/SYSTEM_ARCHITECTURE.md)
- AI, NLP, RAG & OCR Documentation: [docs/AI_MODEL_AND_OCR.md](docs/AI_MODEL_AND_OCR.md)
- Database Design: [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md)
- REST API Reference: [docs/REST_API.md](docs/REST_API.md)
- Installation & Deployment Guide: [docs/DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md)
- Final Demo & Acceptance Checklist: [docs/FINAL_ACCEPTANCE_AND_DEMO.md](docs/FINAL_ACCEPTANCE_AND_DEMO.md)
