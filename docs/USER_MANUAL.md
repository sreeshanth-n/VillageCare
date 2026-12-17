# VillageCare — User Manual (Patient, Healthcare Worker & Admin)

## 1. Getting Started, Login & Languages

- **Unified Login (`/`)**: Open VillageCare and sign in with your username and password. You are redirected automatically to `/patient`, `/worker`, or `/admin` according to your account role.
- **Self-Registration (`/register`)**: New patients can create an account from `/register` cleanly. Public registration does not grant Healthcare Worker or Admin privileges.
- **Supported Interface & Voice Languages**:
  - **English (`en-IN`)**, **Hindi (`hi-IN`)**, **Telugu (`te-IN`)**, and **Tamil (`ta-IN`)** across portals, buttons, navigation, and Urdu (`ur`) RTL rendering where applicable.
  - Inside **Language Settings**, you can choose your preferred language, choose an available installed Indian browser voice (with a clear `"Voice not available on this phone."` notice instead of silently switching accents if absent), adjust **Speech Speed (`0.75x – 1.5x`)**, and scale **Text Size (`Small`, `Normal`, `Large`, `Extra Large`)**.
  - Every **Listen** control pairs with a shared **Stop** button (`tts.js`) that stops current and queued speech across all pages.

---

## 2. Patient Portal (`/patient`)

### Home Dashboard
Displays sections in accessible order:
1. Greeting (`Hello, <Name>`) & Patient ID / Village pill.
2. **Next medicine due** with quick **I took it** and **Listen** actions.
3. Four quick feature tiles: **Scan prescription**, **Ask by voice**, **I feel sick**, and **My medicines**.
4. **Call ambulance 108** emergency action button.
5. **Recent prescriptions** list and **For you today** educational wellness reminders (with an explicit educational non-diagnostic notice and any health guides shared by your worker).
6. **Notification Bell** in the top header showing active/due medication reminders.

### My Prescriptions & Medical Documents
1. Upload a photo or PDF (`JPG`, `PNG`, `WEBP`, `PDF`, max `10 MB`) and select the document type (`Prescription`, `Discharge Summary`, `Medical Report`, `Lab Report`, or `Healthcare Instructions`).
2. Compare the side-by-side image/PDF preview with the OCR text draft. Words marked unclear must be reviewed manually and saved (**Save & Verify Text**).
3. View simplified plain-language explanations, **Extracted document details** (Doctor/Hospital, Symptoms, Lab & vital measurements), and use the **Translate to** dropdown (`English`, `Hindi`, `Telugu`, `Tamil`, or other Indian languages).
4. **Ask about your prescription**: Ask clarifying questions strictly grounded in the saved record (never changes dosages).

### VillageCare Assistant (Voice & Chat)
- Ask healthcare questions (symptoms, fever, dehydration/ORS, snakebite first aid, clean water, human biology, active medication reminders) by typing or tapping the microphone.
- Supports multi-turn follow-up questions in one conversation and politely declines unrelated topics (e.g., sports/movies).
- Use **Listen** / **Stop** directly on any assistant answer, or ask medication commands (`"I took my medicine"`, `"Which medicine is next"`, `"Read my medicine list"`) in `en`, `hi`, `te`, or `ta`.

### Medication Reminders & Caregiver Alerts
- Add reminders using the simplified 4-field form (**Medicine name**, **Dosage**, **Reminder time**, **Frequency**).
- Mark active doses **I took it**; discontinued or completed medicines move automatically to **Past medicines** without active mark-taken buttons.
- **Caregiver Consent**: In **My Profile**, patients can opt into **`I give permission to notify my caregiver about missed medication reminders`**. Overdue missed doses appear under **Missed-dose & caregiver alerts** with **Acknowledge** support and transparent notice of in-app vs external push/SMS limits.

### Health Guides & Emergency Assistance
- Browse guides organized by clean topic tiles (**Maternal care**, **Child health**, **Elderly care**, **First aid**, **Hygiene**, etc.) and calculate child vaccination date estimates by DOB.
- **Emergency Assistance**: Quick access to `108` / `102` / `104` / `112` numbers, urgent first-aid cards, and **Find Health Center** (`Use My Current Location` browser GPS or manual village/district/PIN search with interactive map markers and map directions).

---

## 3. Healthcare Worker Portal (`/worker`)

1. **Dashboard**: Top stat cards, assigned patients overview, and recent document stream.
2. **Patient Registration & Management**: Register rural patients directly into your assigned roster; search/open only your assigned patients.
3. **Patient Medical Records**:
   - Inspect uploaded prescriptions/reports/discharge summaries and view extracted entities/uncertain OCR warnings.
   - Record home-visit **Healthcare Worker Instruction Notes**.
   - **Share a health guide with this patient**: Select an active guide and add a patient-facing note so it appears on the patient's dashboard.
4. **Prescription Management & Medical Translation**: Review patient OCR drafts and practice translating medical phrasing into regional languages (`Load sample record` clearly labeled as practice data).
5. **Follow-up Monitoring**: Track patients with recent missed doses and weekly adherence rates to prioritize village visits.

---

## 4. Hospital Admin Portal (`/admin`)

1. **Dashboard & Analytics**: Live platform stats plus charts for **Care & AI Processing Overview** and **Community Languages & Facilities**.
2. **User Management**: Create Patient or Healthcare Worker accounts, toggle account active status, and review worker/patient rosters *(Administrators do not have access to private clinical scans or OCR contents)*.
3. **Facilities Directory**: Add, edit, delete, or verify/unverify local hospitals, PHCs, CHCs, and health centers with latitude/longitude, contact numbers, and 24x7 flags for nearby searches.
4. **Healthcare Content & Recommendation Rules**: Add, edit, or deactivate bilingual educational guides (`HealthcareContent`) and toggle personalized recommendation rules (`RecommendationRule`).
5. **System Monitoring**: Inspect real-time Tesseract OCR & language readiness, optional handwriting vision provider configuration status, and recent `ActivityLog` events.

---

## 5. Offline PWA Usage

- Tap **Install VillageCare** (Android Chrome / supported desktop browsers) to install VillageCare onto your home screen.
- **Works Offline**: Previously visited UI views, static guides/first-aid pages (`/api/healthcare/content`, `/api/healthcare/first-aid`, `/api/healthcare/symptoms`, `/api/healthcare/emergency`), and the offline status indicator (`/static/offline.html`).
- **Requires Internet**: Patient login, live GPS nearby health center search, prescription OCR uploads, reminder updates, and VillageCare Assistant AI chat (displays an honest offline message instead of fabricating answers).
