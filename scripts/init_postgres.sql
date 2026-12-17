-- VillageCare PostgreSQL schema generated from app/models.py.
-- Safe for creating a new empty database. This file contains no DROP statements.
-- Application startup also applies additive columns for databases from older versions.

CREATE TABLE users (
	id SERIAL NOT NULL, 
	username VARCHAR(100) NOT NULL, 
	email VARCHAR(150), 
	hashed_password VARCHAR(255) NOT NULL, 
	full_name VARCHAR(150) NOT NULL, 
	role VARCHAR(50) NOT NULL, 
	preferred_language VARCHAR(10) NOT NULL, 
	is_active BOOLEAN, 
	created_at TIMESTAMP WITHOUT TIME ZONE, 
	updated_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id)
);

CREATE INDEX ix_users_id ON users (id);

CREATE UNIQUE INDEX ix_users_username ON users (username);

CREATE TABLE healthcare_content (
	id SERIAL NOT NULL, 
	category VARCHAR(50) NOT NULL, 
	title_en VARCHAR(200) NOT NULL, 
	title_hi VARCHAR(200) NOT NULL, 
	content_en TEXT NOT NULL, 
	content_hi TEXT NOT NULL, 
	emergency_warning_en TEXT, 
	emergency_warning_hi TEXT, 
	icon VARCHAR(50), 
	is_active BOOLEAN, 
	seed_key VARCHAR(100), 
	created_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id)
);

CREATE UNIQUE INDEX ix_healthcare_content_seed_key ON healthcare_content (seed_key);

CREATE INDEX ix_healthcare_content_id ON healthcare_content (id);

CREATE INDEX ix_healthcare_content_category ON healthcare_content (category);

CREATE TABLE recommendation_rules (
	id SERIAL NOT NULL, 
	rule_key VARCHAR(80) NOT NULL, 
	enabled BOOLEAN NOT NULL, 
	PRIMARY KEY (id)
);

CREATE INDEX ix_recommendation_rules_id ON recommendation_rules (id);

CREATE UNIQUE INDEX ix_recommendation_rules_rule_key ON recommendation_rules (rule_key);

CREATE TABLE facilities (
	id SERIAL NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	facility_type VARCHAR(40) NOT NULL, 
	district VARCHAR(120) NOT NULL, 
	locality VARCHAR(150) NOT NULL, 
	address TEXT, 
	latitude FLOAT, 
	longitude FLOAT, 
	open_24x7 BOOLEAN NOT NULL, 
	services TEXT NOT NULL, 
	phone VARCHAR(30), 
	sample_data BOOLEAN NOT NULL, 
	verified BOOLEAN NOT NULL DEFAULT TRUE, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);

CREATE UNIQUE INDEX ix_facility_name_district ON facilities (name, district);

CREATE INDEX ix_facilities_id ON facilities (id);

CREATE TABLE healthcare_workers (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	worker_code VARCHAR(50) NOT NULL, 
	qualification VARCHAR(150), 
	phc_center VARCHAR(150), 
	assigned_village VARCHAR(150), 
	phone VARCHAR(20), 
	PRIMARY KEY (id), 
	UNIQUE (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_healthcare_workers_id ON healthcare_workers (id);

CREATE UNIQUE INDEX ix_healthcare_workers_worker_code ON healthcare_workers (worker_code);

CREATE TABLE admins (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	admin_code VARCHAR(50) NOT NULL, 
	department VARCHAR(150), 
	phone VARCHAR(20), 
	PRIMARY KEY (id), 
	UNIQUE (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	UNIQUE (admin_code)
);

CREATE INDEX ix_admins_id ON admins (id);

CREATE TABLE activity_logs (
	id SERIAL NOT NULL, 
	user_id INTEGER, 
	action VARCHAR(100) NOT NULL, 
	description TEXT NOT NULL, 
	ip_address VARCHAR(50), 
	timestamp TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_activity_logs_action ON activity_logs (action);

CREATE INDEX ix_activity_logs_timestamp ON activity_logs (timestamp);

CREATE INDEX ix_activity_logs_id ON activity_logs (id);

CREATE TABLE voice_interactions (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	language VARCHAR(10) NOT NULL, 
	transcript TEXT NOT NULL, 
	intent VARCHAR(50) NOT NULL, 
	answer_text TEXT NOT NULL, 
	is_emergency BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_voice_interactions_id ON voice_interactions (id);

CREATE INDEX ix_voice_interactions_created_at ON voice_interactions (created_at);

CREATE INDEX ix_voice_interactions_user_id ON voice_interactions (user_id);

CREATE TABLE patients (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	patient_code VARCHAR(50) NOT NULL, 
	age INTEGER, 
	gender VARCHAR(20), 
	village VARCHAR(150), 
	phone VARCHAR(20), 
	preferred_language VARCHAR(10), 
	emergency_contact VARCHAR(100), 
	caregiver_name VARCHAR(150), 
	caregiver_phone VARCHAR(30), 
	caregiver_consent BOOLEAN NOT NULL DEFAULT FALSE, 
	assigned_worker_id INTEGER, 
	care_notes TEXT, 
	PRIMARY KEY (id), 
	UNIQUE (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(assigned_worker_id) REFERENCES healthcare_workers (id)
);

CREATE INDEX ix_patients_id ON patients (id);

CREATE UNIQUE INDEX ix_patients_patient_code ON patients (patient_code);

CREATE TABLE medical_documents (
	id SERIAL NOT NULL, 
	patient_id INTEGER NOT NULL, 
	uploaded_by_user_id INTEGER NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	document_type VARCHAR(50), 
	file_path VARCHAR(500) NOT NULL, 
	file_name VARCHAR(255) NOT NULL, 
	file_size INTEGER, 
	mime_type VARCHAR(100), 
	status VARCHAR(50), 
	notes TEXT, 
	created_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE, 
	FOREIGN KEY(uploaded_by_user_id) REFERENCES users (id)
);

CREATE INDEX ix_medical_documents_id ON medical_documents (id);

CREATE TABLE ocr_results (
	id SERIAL NOT NULL, 
	document_id INTEGER NOT NULL, 
	raw_text TEXT NOT NULL, 
	corrected_text TEXT, 
	confidence_score FLOAT, 
	is_verified BOOLEAN, 
	verified_by_role VARCHAR(40), 
	verified_at TIMESTAMP WITHOUT TIME ZONE, 
	correction_history_json TEXT, 
	language_detected VARCHAR(50), 
	ocr_engine VARCHAR(50), 
	created_at TIMESTAMP WITHOUT TIME ZONE, 
	updated_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	UNIQUE (document_id), 
	FOREIGN KEY(document_id) REFERENCES medical_documents (id) ON DELETE CASCADE
);

CREATE INDEX ix_ocr_results_id ON ocr_results (id);

CREATE TABLE translated_medical_information (
	id SERIAL NOT NULL, 
	document_id INTEGER NOT NULL, 
	extracted_medicines_json TEXT, 
	doctor_notes TEXT, 
	warnings TEXT, 
	simplified_english TEXT, 
	simplified_hindi TEXT, 
	created_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	UNIQUE (document_id), 
	FOREIGN KEY(document_id) REFERENCES medical_documents (id) ON DELETE CASCADE
);

CREATE INDEX ix_translated_medical_information_id ON translated_medical_information (id);

CREATE TABLE medication_schedules (
	id SERIAL NOT NULL, 
	patient_id INTEGER NOT NULL, 
	document_id INTEGER, 
	medicine_name VARCHAR(150) NOT NULL, 
	dosage VARCHAR(100) NOT NULL, 
	frequency VARCHAR(100) NOT NULL, 
	timing VARCHAR(150), 
	start_date VARCHAR(50), 
	end_date VARCHAR(50), 
	reminder_time VARCHAR(100), 
	status VARCHAR(50), 
	is_taken_today BOOLEAN, 
	last_taken_at TIMESTAMP WITHOUT TIME ZONE, 
	notes TEXT, 
	duration_days INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE, 
	FOREIGN KEY(document_id) REFERENCES medical_documents (id) ON DELETE SET NULL
);

CREATE INDEX ix_medication_schedules_id ON medication_schedules (id);

CREATE TABLE dose_events (
	id SERIAL NOT NULL, 
	schedule_id INTEGER NOT NULL, 
	patient_id INTEGER NOT NULL, 
	due_at_utc TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	snoozed_until_utc TIMESTAMP WITHOUT TIME ZONE, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(schedule_id) REFERENCES medication_schedules (id) ON DELETE CASCADE, 
	FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE
);

CREATE UNIQUE INDEX ix_dose_event_schedule_due ON dose_events (schedule_id, due_at_utc);

CREATE INDEX ix_dose_events_id ON dose_events (id);

CREATE TABLE dose_logs (
	id SERIAL NOT NULL, 
	event_id INTEGER NOT NULL, 
	patient_id INTEGER NOT NULL, 
	action VARCHAR(20) NOT NULL, 
	action_at_utc TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	note VARCHAR(250), 
	PRIMARY KEY (id), 
	UNIQUE (event_id), 
	FOREIGN KEY(event_id) REFERENCES dose_events (id) ON DELETE CASCADE, 
	FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE
);

CREATE INDEX ix_dose_logs_id ON dose_logs (id);

CREATE TABLE caregiver_alerts (
	id SERIAL NOT NULL, 
	patient_id INTEGER NOT NULL, 
	event_id INTEGER NOT NULL, 
	message VARCHAR(500) NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	acknowledged_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE, 
	UNIQUE (event_id), 
	FOREIGN KEY(event_id) REFERENCES dose_events (id) ON DELETE CASCADE
);

CREATE INDEX ix_caregiver_alerts_id ON caregiver_alerts (id);

CREATE TABLE shared_health_guides (
	id SERIAL NOT NULL, 
	patient_id INTEGER NOT NULL, 
	worker_id INTEGER NOT NULL, 
	content_id INTEGER NOT NULL, 
	note TEXT, 
	is_read BOOLEAN NOT NULL DEFAULT FALSE, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE, 
	FOREIGN KEY(worker_id) REFERENCES healthcare_workers (id) ON DELETE CASCADE, 
	FOREIGN KEY(content_id) REFERENCES healthcare_content (id) ON DELETE CASCADE
);

CREATE INDEX ix_shared_health_guides_id ON shared_health_guides (id);
CREATE INDEX ix_shared_health_guides_patient_id ON shared_health_guides (patient_id);
CREATE INDEX ix_shared_health_guides_worker_id ON shared_health_guides (worker_id);

CREATE TABLE password_reset_requests (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	username_snapshot VARCHAR(100) NOT NULL, 
	reason TEXT, 
	status VARCHAR(30) NOT NULL DEFAULT 'pending', 
	reset_token_hash VARCHAR(128), 
	expires_at TIMESTAMP WITHOUT TIME ZONE, 
	reviewed_by_user_id INTEGER, 
	admin_note VARCHAR(300), 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	reviewed_at TIMESTAMP WITHOUT TIME ZONE, 
	completed_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(reviewed_by_user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_password_reset_requests_id ON password_reset_requests (id);
CREATE INDEX ix_password_reset_requests_user_id ON password_reset_requests (user_id);

CREATE TABLE patient_assignment_history (
	id SERIAL NOT NULL, 
	patient_id INTEGER NOT NULL, 
	worker_id INTEGER, 
	previous_worker_id INTEGER, 
	action VARCHAR(30) NOT NULL, 
	assigned_by_user_id INTEGER, 
	note TEXT, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE, 
	FOREIGN KEY(worker_id) REFERENCES healthcare_workers (id) ON DELETE SET NULL, 
	FOREIGN KEY(previous_worker_id) REFERENCES healthcare_workers (id) ON DELETE SET NULL, 
	FOREIGN KEY(assigned_by_user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_patient_assignment_history_id ON patient_assignment_history (id);
CREATE INDEX ix_patient_assignment_history_patient_id ON patient_assignment_history (patient_id);
CREATE INDEX ix_patient_assignment_history_worker_id ON patient_assignment_history (worker_id);

CREATE TABLE worker_availability_slots (
	id SERIAL NOT NULL, 
	worker_id INTEGER NOT NULL, 
	slot_date VARCHAR(20) NOT NULL, 
	start_time VARCHAR(20) NOT NULL, 
	end_time VARCHAR(20) NOT NULL, 
	consultation_type VARCHAR(30) NOT NULL DEFAULT 'any', 
	is_available BOOLEAN NOT NULL DEFAULT TRUE, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(worker_id) REFERENCES healthcare_workers (id) ON DELETE CASCADE
);

CREATE INDEX ix_worker_availability_slots_id ON worker_availability_slots (id);
CREATE INDEX ix_worker_availability_slots_worker_id ON worker_availability_slots (worker_id);
CREATE INDEX ix_worker_availability_slots_slot_date ON worker_availability_slots (slot_date);

CREATE TABLE appointments (
	id SERIAL NOT NULL, 
	patient_id INTEGER NOT NULL, 
	worker_id INTEGER NOT NULL, 
	slot_id INTEGER, 
	appointment_date VARCHAR(20) NOT NULL, 
	appointment_time VARCHAR(20) NOT NULL, 
	consultation_type VARCHAR(30) NOT NULL, 
	reason TEXT, 
	status VARCHAR(30) NOT NULL DEFAULT 'pending', 
	worker_remarks TEXT, 
	meeting_room_code VARCHAR(64), 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE, 
	FOREIGN KEY(worker_id) REFERENCES healthcare_workers (id) ON DELETE CASCADE, 
	FOREIGN KEY(slot_id) REFERENCES worker_availability_slots (id) ON DELETE SET NULL
);

CREATE INDEX ix_appointments_id ON appointments (id);
CREATE INDEX ix_appointments_patient_id ON appointments (patient_id);
CREATE INDEX ix_appointments_worker_id ON appointments (worker_id);
CREATE INDEX ix_appointments_appointment_date ON appointments (appointment_date);

CREATE TABLE messages (
	id SERIAL NOT NULL, 
	patient_id INTEGER NOT NULL, 
	worker_id INTEGER NOT NULL, 
	sender_user_id INTEGER NOT NULL, 
	body TEXT, 
	attachment_path VARCHAR(500), 
	attachment_name VARCHAR(255), 
	attachment_mime VARCHAR(100), 
	is_read BOOLEAN NOT NULL DEFAULT FALSE, 
	read_at TIMESTAMP WITHOUT TIME ZONE, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE, 
	FOREIGN KEY(worker_id) REFERENCES healthcare_workers (id) ON DELETE CASCADE, 
	FOREIGN KEY(sender_user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_messages_id ON messages (id);
CREATE INDEX ix_messages_patient_id ON messages (patient_id);
CREATE INDEX ix_messages_worker_id ON messages (worker_id);

CREATE TABLE consultation_records (
	id SERIAL NOT NULL, 
	patient_id INTEGER NOT NULL, 
	worker_id INTEGER NOT NULL, 
	appointment_id INTEGER, 
	symptoms TEXT, 
	observations TEXT, 
	clinical_remarks TEXT, 
	follow_up_instructions TEXT, 
	next_follow_up_date VARCHAR(20), 
	linked_document_ids TEXT, 
	status VARCHAR(30) NOT NULL DEFAULT 'open', 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE, 
	FOREIGN KEY(worker_id) REFERENCES healthcare_workers (id) ON DELETE CASCADE, 
	FOREIGN KEY(appointment_id) REFERENCES appointments (id) ON DELETE SET NULL
);

CREATE INDEX ix_consultation_records_id ON consultation_records (id);
CREATE INDEX ix_consultation_records_patient_id ON consultation_records (patient_id);
CREATE INDEX ix_consultation_records_worker_id ON consultation_records (worker_id);

CREATE TABLE emergency_cases (
	id SERIAL NOT NULL, 
	patient_id INTEGER NOT NULL, 
	assigned_worker_id INTEGER, 
	urgency_level VARCHAR(20) NOT NULL DEFAULT 'high', 
	symptoms_summary TEXT, 
	contact_phone VARCHAR(30), 
	location_text VARCHAR(255), 
	status VARCHAR(30) NOT NULL DEFAULT 'open', 
	worker_remarks TEXT, 
	admin_notes TEXT, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	resolved_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(patient_id) REFERENCES patients (id) ON DELETE CASCADE, 
	FOREIGN KEY(assigned_worker_id) REFERENCES healthcare_workers (id) ON DELETE SET NULL
);

CREATE INDEX ix_emergency_cases_id ON emergency_cases (id);
CREATE INDEX ix_emergency_cases_patient_id ON emergency_cases (patient_id);
CREATE INDEX ix_emergency_cases_assigned_worker_id ON emergency_cases (assigned_worker_id);

CREATE TABLE webrtc_signals (
	id SERIAL NOT NULL, 
	appointment_id INTEGER NOT NULL, 
	sender_user_id INTEGER NOT NULL, 
	signal_type VARCHAR(30) NOT NULL, 
	payload_json TEXT NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(appointment_id) REFERENCES appointments (id) ON DELETE CASCADE, 
	FOREIGN KEY(sender_user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_webrtc_signals_id ON webrtc_signals (id);
CREATE INDEX ix_webrtc_signals_appointment_id ON webrtc_signals (appointment_id);
