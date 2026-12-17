# VillageCare — AI Model, NLP, RAG & OCR Documentation

## 1. End-to-End Document Processing Pipeline

```
Upload (JPG/PNG/WEBP/PDF <= 10 MB)
  -> Save with 12-char UUID prefix in uploads/
  -> [Image / PDF Page] -> ocr_service.py (OpenCV preprocessing + Tesseract / PyMuPDF text layer)
     |-- (Optional, requires per-upload consent + VISION_PROVIDER != none) -> vision_ocr.py
  -> Uncertain Word Detection + Confidence Score saved in `ocr_results` (is_verified=False)
  -> Human Review Step (`PUT /api/ocr/correct/{document_id}` -> sets is_verified=True)
  -> AI NLP & Simplification (`POST /api/ai/process/{document_id}`)
     -> Deterministic entity extraction (`ai_service.py`) + Phrase Packs (`en`, `hi`, `te`, `ta`, ...)
     -> Optional ChatGPT refinement (`openai_service.py` if OPENAI_API_KEY configured)
     -> Safety fact-verification (`translation_fact_mismatches`)
```

## 2. OCR & Image Preprocessing (`app/services/ocr_service.py`)

### Supported Inputs & Libraries
- **Images**: `.jpg`, `.jpeg`, `.png`, `.webp`
- **Documents**: `.pdf` (extracts native digital text via PyMuPDF `fitz` when present; renders scanned PDF pages to images at high DPI for Tesseract OCR).
- **Preprocessing**: Grayscale normalization, EXIF orientation correction, noise reduction, adaptive contrast/thresholding, deskew/rotation handling, sharpening, and scaling via OpenCV (`cv2`) + Pillow (`PIL`).
- **Engine**: Local `pytesseract` using configured languages (`TESSERACT_LANG`, e.g., `eng+hin+tel+tam`). Falls back gracefully to installed `eng` data with a warning if regional traineddata files are missing.
- **Confidence & Uncertainty Safety**:
  - Word-level confidence scores flag unclear tokens (`is_unclear=True`) in `/api/ocr/result/{document_id}` when overall confidence `< 0.70` or ambiguous tokens are detected.
  - Medicine details and OCR drafts cannot be simplified or turned into reminders (`HTTP 409`) until a patient or assigned worker reviews and confirms the text (`is_verified=True`).

### Optional Consent-Gated Vision Handwriting Reader (`app/services/vision_ocr.py`)
- Disabled by default (`VISION_PROVIDER=none`). Supports `gemini`, `ollama`, or `openai` backends via server environment variables (`VISION_API_KEY`, `VISION_MODEL`, `VISION_OLLAMA_URL`).
- Requires explicit `handwriting_mode=true` and `vision_consent=true` per upload. Strips image EXIF metadata and downscales (`<= 2000px`) before external transmission.

## 3. Structured Medical NLP Extraction (`app/services/ai_service.py`)

Supports `prescription`, `discharge_summary`, `medical_report`, `lab_report`, and `healthcare_instructions`:
- **Medicines**: `extract_medicines_from_text()` parses medicine name, strength/dosage, frequency (`1-0-1`, `twice daily`, `BD`, etc.), duration, and food timing. Incomplete entries populate `unclear_fields` instead of inventing missing dosages. `possible_match` suggests close glossary spellings only for confirmation, never auto-rewriting.
- **Document Header / Doctor Info**: `extract_document_header()` parses `patient_name`, `age`, `sex`, `doctor_name`, `hospital_name`, `visit_or_discharge_date`, `admission_date`, `follow_up_date`, and `diagnosis`.
- **Symptoms & Conditions**: `extract_symptoms()` and `extract_conditions()` extract reported symptoms (e.g., fever, weakness, dizziness, vomiting, cough) and chronic/acute conditions.
- **Lab & Vital Measurements**: `extract_lab_findings()` extracts `Blood Pressure (BP)`, `Hemoglobin (Hb)`, `WBC Count`, `Platelets`, `FBS`, `RBS`, `PPBS`, `HbA1c`, `Serum Creatinine`, `SpO2`, and `Temperature` while preserving exact numeric values and units.

## 4. Multilingual Simplification & Translation

- **Deterministic Phrase Packs** (`app/services/phrase_service.py` + `app/data/phrases/*.json`):
  - Fixed medical instruction sentence templates exist for **12 languages** (`en`, `hi`, `te`, `ta`, `bn`, `gu`, `kn`, `ml`, `mr`, `or`, `pa`, `ur`).
  - `en`, `hi`, `te`, and `ta` contain full native phrasing (`te.json` and `ta.json` marked `reviewed: false` pending clinical native-speaker sign-off).
- **Optional Neural / LLM Translation** (`app/services/multilingual_service.py` & `app/services/openai_service.py`):
  - `openai_service.py` uses `OPENAI_API_KEY` solely from backend environment variables (`gpt-4o-mini` default) with `_LAST_OPENAI_ERROR` safe non-secret error tracking (`missing_api_key`, `timeout`, `http_<code>`).
  - **Numeric & Entity Guard (`translation_fact_mismatches` in `text_safety.py`)**: Rejects any translated or LLM-simplified response that alters age, gender, numbers, dosages, or dates compared to the reviewed source text, falling back safely to verified wording.

## 5. Healthcare-Only Conversational RAG (`app/services/healthcare_rag.py`)

Used by **VillageCare Assistant** (`POST /api/voice/query`):
1. **Prompt Injection & Topic Guard**: Rejects jailbreak/secret-leak prompts (`PROMPT_INJECTION_PATTERNS`) and non-healthcare entertainment/sports/politics queries (`NON_HEALTHCARE_TERMS`), politely replying `"I can only help with healthcare-related questions."` in the user's selected language.
2. **Semantic Topic Expansion & Context Tracking**: Recognizes symptoms, first aid (including snake bites), biology/cells, water/hygiene, nutrition, and maternal/child/elderly topics across English, Hindi, Telugu, and Tamil; preserves conversation history (`history` array) so follow-ups like `"What if the person starts vomiting?"` resolve to the active context (e.g., snakebite urgency).
3. **Retrieval**: Searches active `HealthcareContent` database records and curated emergency/first-aid guides.
4. **Grounded Generation & Emergency Override**: Prioritizes 108/112 emergency guidance on red flags (chest pain, breathing difficulty, snake bites, unconsciousness). Uses `answer_rag_healthcare()` (`openai_service.py`) when `OPENAI_API_KEY` is configured or structured offline retrieval otherwise. If relevant health info is not found in the approved KB, reports that the topic is not in reviewed content rather than hallucinating.

## 6. Personalized Recommendation Engine (`app/services/recommendation_engine.py`)

`GET /api/healthcare/recommendations` evaluates `patient` profile metadata, `MedicationSchedule` / missed `DoseEvent` counts, child DOB vaccination estimates, recent symptom queries, and **all verified patient document types** (`prescription`, `discharge_summary`, `medical_report`, `lab_report`) against admin-configurable `RecommendationRule` toggles (`missed_dose`, `follow_up`, `vaccine_due`, `maternal`, `elderly`, `medicine_safety`, `symptom_followup`, `child`, `chronic_followup`). Cards return localized text (`en`, `hi`, `te`, `ta`), `is_educational_only: True`, and an explicit `educational_disclaimer`.
