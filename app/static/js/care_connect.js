/**
 * VillageCare Connected Care Modules (Patient, Health Worker, Admin)
 * Powers Appointments, 1-to-1 Messaging, Consultations, Unified Medical Records,
 * Emergency Cases, Assignment History, and Admin Operational Oversight.
 */
(function () {
    function tr(key, fallback) {
        if (typeof window.t === "function") {
            const val = window.t(key);
            if (val && val !== key) return val;
        }
        return fallback;
    }

    function esc(value) {
        return String(value ?? "").replace(/[&<>"']/g, ch => ({
            "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;"
        }[ch]));
    }

    function statusBadgeClass(status) {
        const s = String(status || "").toLowerCase();
        if (s === "approved" || s === "completed" || s === "resolved") return "badge-sage";
        if (s === "pending" || s === "in_progress" || s === "follow_up_needed") return "badge-gold";
        if (s === "escalated" || s === "critical" || s === "high" || s === "open") return "badge-coral";
        return "badge-cobalt";
    }

    // -------------------------------------------------------------------------
    // PATIENT CONNECTED CARE
    // -------------------------------------------------------------------------
    let patientCachedProfile = null;
    let patientSelectedSlotId = null;

    async function loadPatientAssignedWorkerAndBadges() {
        const box = document.getElementById("patient-assigned-worker-body");
        try {
            const prof = await apiRequest("/api/patient/profile");
            if (!prof) return;
            patientCachedProfile = prof;

            const msgCount = Number(prof.unread_messages_count || 0);
            const apptCount = Number(prof.upcoming_appointments_count || 0);
            const msgBadge = document.getElementById("sidebar-msg-badge");
            if (msgBadge) {
                msgBadge.textContent = String(msgCount);
                msgBadge.hidden = msgCount <= 0;
                msgBadge.setAttribute("aria-label", `${msgCount} unread messages`);
            }
            const apptBadge = document.getElementById("sidebar-appt-badge");
            if (apptBadge) {
                apptBadge.textContent = String(apptCount);
                apptBadge.hidden = apptCount <= 0;
                apptBadge.setAttribute("aria-label", `${apptCount} upcoming appointments`);
            }
            const healthApptBadge = document.getElementById("health-appt-badge");
            if (healthApptBadge) {
                healthApptBadge.textContent = String(apptCount);
                healthApptBadge.hidden = apptCount <= 0;
                healthApptBadge.setAttribute("aria-label", `${apptCount} upcoming appointments`);
            }
            const helpBadge = document.getElementById("sidebar-help-badge");
            if (helpBadge) {
                const totalHelp = msgCount + apptCount;
                helpBadge.textContent = String(totalHelp);
                helpBadge.hidden = totalHelp <= 0;
                helpBadge.setAttribute("aria-label", `${totalHelp} pending help updates`);
            }

            if (!box) return;
            const w = prof.assigned_worker;
            if (!w) {
                box.innerHTML = `<div class="worker-slots-empty"><p class="text-base text-[var(--text-muted)]">${esc(tr("patient_no_assigned_worker", "No healthcare worker is assigned yet. Ask an administrator to assign your village health worker."))}</p></div>`;
                return;
            }
            const slotsHtml = Array.isArray(w.available_slots) && w.available_slots.length
                ? `<div class="pt-3 border-t border-[var(--border)] space-y-2"><p class="text-base font-bold text-[var(--heading)]">${esc(tr("patient_worker_next_slots", "Next available slots:"))}</p><div class="flex flex-wrap gap-2">${w.available_slots.slice(0, 4).map(s => `<button type="button" class="btn btn-outline btn-sm" onclick="window.CareConnect.pickPatientSlot(${s.id}, '${esc(s.slot_date)}', '${esc(s.start_time)}', '${esc(s.consultation_type)}')">${esc(s.slot_date)} ${esc(s.start_time)} (${esc(s.consultation_type)})</button>`).join("")}</div></div>`
                : `<div class="worker-slots-empty"><p class="text-base text-[var(--text-muted)]">${esc(tr("patient_worker_no_slots", "No published slots yet — you can still request a preferred date & time."))}</p></div>`;

            box.innerHTML = `
                <div class="worker-summary-layout">
                    <div class="worker-meta-details">
                        <div class="flex flex-wrap items-center gap-2">
                            <h4 class="text-xl font-bold text-[var(--heading)]">${esc(w.name)}</h4>
                            ${w.worker_code ? `<span class="badge badge-teal">${esc(w.worker_code)}</span>` : ""}
                        </div>
                        <p class="text-base text-[var(--text-muted)]">${esc(w.qualification || "Community Health Worker")}${w.phc_center ? ` · ${esc(w.phc_center)}` : ""}</p>
                        ${w.phone ? `<p class="text-base text-[var(--heading)] font-semibold">${esc(tr("th_phone", "Phone"))}: <a href="tel:${esc(w.phone.replace(/[^+\d]/g, ""))}" class="text-[var(--primary)] font-bold hover:underline">${esc(w.phone)}</a></p>` : ""}
                    </div>
                    <div class="worker-quick-actions">
                        <button type="button" onclick="switchPatientView('appointments')" class="btn btn-primary btn-sm"><i data-lucide="calendar-clock" class="w-4 h-4"></i><span>${esc(tr("btn_book_appointment", "Request Appointment"))}</span></button>
                        <button type="button" onclick="switchPatientView('messages')" class="btn btn-outline btn-sm"><i data-lucide="message-circle" class="w-4 h-4"></i><span>${esc(tr("btn_message_worker", "Message"))}</span></button>
                        <button type="button" onclick="switchPatientView('unified-record')" class="btn btn-outline btn-sm"><i data-lucide="folder-heart" class="w-4 h-4"></i><span>${esc(tr("nav_unified_record", "Medical Record"))}</span></button>
                    </div>
                </div>
                ${slotsHtml}
            `;
            if (window.lucide?.createIcons) window.lucide.createIcons();
        } catch (_) {}
    }

    function pickPatientSlot(slotId, slotDate, startTime, cType) {
        patientSelectedSlotId = slotId;
        if (typeof window.switchPatientView === "function") window.switchPatientView("appointments");
        const dEl = document.getElementById("pat-appt-date");
        const tEl = document.getElementById("pat-appt-time");
        const typeEl = document.getElementById("pat-appt-type");
        if (dEl) dEl.value = slotDate;
        if (tEl) tEl.value = startTime;
        if (typeEl && cType && cType !== "any") typeEl.value = cType;
    }

    async function loadPatientAppointmentsView() {
        const listEl = document.getElementById("pat-appointments-list");
        const slotsBox = document.getElementById("pat-available-slots-list");
        if (!listEl) return;
        try {
            const [appts, slots] = await Promise.all([
                apiRequest("/api/appointments").catch(() => []),
                apiRequest("/api/appointments/slots").catch(() => []),
            ]);
            if (slotsBox) {
                slotsBox.innerHTML = (Array.isArray(slots) && slots.length)
                    ? slots.map(s => `<button type="button" class="btn btn-outline btn-sm" onclick="window.CareConnect.pickPatientSlot(${s.id}, '${esc(s.slot_date)}', '${esc(s.start_time)}', '${esc(s.consultation_type)}')">${esc(s.slot_date)} · ${esc(s.start_time)}–${esc(s.end_time)} (${esc(s.consultation_type)})</button>`).join("")
                    : `<p class="text-base text-[var(--text-muted)]">${esc(tr("patient_worker_no_slots", "No published slots yet — enter your preferred date & time below."))}</p>`;
            }
            if (!Array.isArray(appts) || appts.length === 0) {
                listEl.innerHTML = `<div class="empty-state hospital-card"><p class="text-base">${esc(tr("appt_empty_patient", "No appointments scheduled yet. Request one using the form above."))}</p></div>`;
                return;
            }
            listEl.innerHTML = appts.map(a => {
                const canModify = a.status === "pending" || a.status === "approved";
                const canJoin = a.status === "approved" && (a.consultation_type === "audio" || a.consultation_type === "video");
                return `
                    <article class="hospital-card space-y-2">
                        <div class="flex flex-wrap items-center justify-between gap-2">
                            <div>
                                <h4 class="text-base font-bold text-[var(--text)]">${esc(a.appointment_date)} · ${esc(a.appointment_time)} — ${esc(a.worker_name)}</h4>
                                <p class="text-base text-[var(--text-muted)]">${esc(a.consultation_type)}${a.reason ? ` · ${esc(a.reason)}` : ""}</p>
                            </div>
                            <span class="badge ${statusBadgeClass(a.status)}">${esc(a.status)}</span>
                        </div>
                        ${a.worker_remarks ? `<p class="text-base text-[var(--text)] bg-[var(--surface-soft)] rounded-lg p-2.5"><strong>${esc(tr("appt_worker_remarks", "Worker remarks"))}:</strong> ${esc(a.worker_remarks)}</p>` : ""}
                        <div class="flex flex-wrap gap-2 pt-1">
                            ${canJoin ? `<button type="button" class="btn btn-primary btn-sm" onclick="window.VillageCareRTC.join(${a.id}, '${esc(a.consultation_type)}')">${esc(tr("rtc_join_call", "Join Consultation"))}</button>` : ""}
                            ${canModify ? `<button type="button" class="btn btn-outline btn-sm" onclick="window.CareConnect.reschedulePatientAppt(${a.id}, '${esc(a.appointment_date)}', '${esc(a.appointment_time)}')">${esc(tr("appt_reschedule", "Reschedule"))}</button>` : ""}
                            ${canModify ? `<button type="button" class="btn btn-danger-outline btn-sm" onclick="window.CareConnect.cancelAppt(${a.id}, 'patient')">${esc(tr("appt_cancel", "Cancel"))}</button>` : ""}
                        </div>
                    </article>
                `;
            }).join("");
        } catch (_) {}
    }

    async function submitPatientAppointment(e) {
        e.preventDefault();
        const appointment_date = document.getElementById("pat-appt-date")?.value;
        const appointment_time = document.getElementById("pat-appt-time")?.value;
        const consultation_type = document.getElementById("pat-appt-type")?.value || "in_person";
        const reason = document.getElementById("pat-appt-reason")?.value?.trim();
        try {
            const res = await apiRequest("/api/appointments", {
                method: "POST",
                body: JSON.stringify({
                    appointment_date,
                    appointment_time,
                    consultation_type,
                    reason,
                    slot_id: patientSelectedSlotId,
                }),
            });
            if (res) {
                patientSelectedSlotId = null;
                document.getElementById("pat-appt-form")?.reset();
                showToast(tr("appt_requested_toast", "Appointment request sent to your healthcare worker."), "success");
                await loadPatientAppointmentsView();
                await loadPatientAssignedWorkerAndBadges();
            }
        } catch (_) {}
    }

    async function reschedulePatientAppt(apptId, curDate, curTime) {
        const nextDate = window.prompt(tr("appt_prompt_new_date", "Enter new date (YYYY-MM-DD):"), curDate);
        if (!nextDate) return;
        const nextTime = window.prompt(tr("appt_prompt_new_time", "Enter new time (HH:MM, 24-hour):"), curTime);
        if (!nextTime) return;
        try {
            const res = await apiRequest(`/api/appointments/${apptId}/reschedule`, {
                method: "PUT",
                body: JSON.stringify({ appointment_date: nextDate.trim(), appointment_time: nextTime.trim() }),
            });
            if (res) {
                showToast(tr("appt_rescheduled_toast", "Appointment rescheduled (pending worker approval)."), "success");
                await loadPatientAppointmentsView();
                await loadPatientAssignedWorkerAndBadges();
            }
        } catch (_) {}
    }

    async function cancelAppt(apptId, roleContext) {
        try {
            const res = await apiRequest(`/api/appointments/${apptId}/status`, {
                method: "PUT",
                body: JSON.stringify({ status: "cancelled" }),
            });
            if (res) {
                showToast(tr("appt_cancelled_toast", "Appointment cancelled."), "success");
                if (roleContext === "patient") {
                    await loadPatientAppointmentsView();
                    await loadPatientAssignedWorkerAndBadges();
                } else if (roleContext === "worker") await loadWorkerAppointmentsView();
                else await loadAdminAppointments();
            }
        } catch (_) {}
    }

    async function loadPatientMessagesView() {
        const feed = document.getElementById("pat-messages-feed");
        const header = document.getElementById("pat-msg-peer-header");
        if (!feed) return;
        if (!patientCachedProfile) await loadPatientAssignedWorkerAndBadges();
        const pid = patientCachedProfile?.id;
        if (!pid || !patientCachedProfile?.assigned_worker) {
            if (header) header.textContent = tr("patient_no_assigned_worker", "No healthcare worker assigned yet.");
            feed.innerHTML = `<p class="text-base text-[var(--text-muted)]">${esc(tr("msg_no_worker", "Once an administrator assigns a healthcare worker, you can message them privately here."))}</p>`;
            return;
        }
        try {
            const data = await apiRequest(`/api/messages/${pid}`);
            if (header) header.textContent = `${data.worker_name}`;
            if (!data.messages || data.messages.length === 0) {
                feed.innerHTML = `<p class="text-base text-[var(--text-muted)]">${esc(tr("msg_empty", "No messages yet. Say hello or share a question."))}</p>`;
            } else {
                feed.innerHTML = data.messages.map(m => renderMessageBubble(m)).join("");
                feed.scrollTop = feed.scrollHeight;
            }
            await loadPatientAssignedWorkerAndBadges();
        } catch (_) {}
    }

    function renderMessageBubble(m) {
        const align = m.is_mine ? "chat-bubble-user" : "chat-bubble-assistant";
        const attach = m.has_attachment
            ? `<p class="pt-1"><button type="button" class="btn btn-outline btn-sm" onclick="window.CareConnect.openAttachment(${m.id}, '${esc(m.attachment_name || "file")}')">${esc(tr("msg_attachment_open", "Attachment"))}: ${esc(m.attachment_name || "file")}</button></p>`
            : "";
        return `
            <div class="${align} space-y-1">
                <p class="text-base font-semibold">${esc(m.sender_name)} · <span class="font-normal">${esc(m.created_at || "")}</span></p>
                ${m.body ? `<p class="text-base whitespace-pre-wrap">${esc(m.body)}</p>` : ""}
                ${attach}
                ${m.is_mine ? `<p class="text-base opacity-80">${m.is_read ? esc(tr("msg_read", "Read")) : esc(tr("msg_sent", "Sent"))}</p>` : ""}
            </div>
        `;
    }

    async function sendPatientMessage(e) {
        e.preventDefault();
        if (!patientCachedProfile?.id) return;
        const bodyEl = document.getElementById("pat-msg-body");
        const fileEl = document.getElementById("pat-msg-file");
        const cleanBody = bodyEl?.value?.trim() || "";
        const attachedFile = fileEl?.files?.[0] || null;
        if (!cleanBody && !attachedFile) {
            showToast("Write a message or attach a file before sending.", "warning");
            return;
        }
        const submitBtn = e.target?.querySelector('button[type="submit"]');
        if (submitBtn) submitBtn.disabled = true;
        const fd = new FormData();
        fd.append("body", cleanBody);
        if (attachedFile) fd.append("file", attachedFile);
        try {
            const token = typeof getToken === "function" ? getToken() : "";
            const resp = await fetch(`/api/messages/${patientCachedProfile.id}`, {
                method: "POST",
                headers: token ? { Authorization: `Bearer ${token}` } : {},
                body: fd,
            });
            if (!resp.ok) {
                const err = await resp.json().catch(() => ({}));
                showToast(err.detail || "Could not send message.", "error");
                return;
            }
            if (bodyEl) bodyEl.value = "";
            if (fileEl) fileEl.value = "";
            await loadPatientMessagesView();
        } catch (_) {
            showToast("Network error sending message. Check connection and try again.", "error");
        } finally {
            if (submitBtn) submitBtn.disabled = false;
        }
    }

    async function openAttachment(msgId, fileName) {
        const token = typeof getToken === "function" ? getToken() : "";
        const resp = await fetch(`/api/messages/attachments/${msgId}`, {
            headers: token ? { Authorization: `Bearer ${token}` } : {},
        });
        if (!resp.ok) return;
        const blob = await resp.blob();
        const url = URL.createObjectURL(blob);
        window.open(url, "_blank", "noopener");
        setTimeout(() => URL.revokeObjectURL(url), 60000);
    }

    async function loadPatientUnifiedRecord() {
        const container = document.getElementById("pat-unified-record-body");
        if (!container) return;
        if (!patientCachedProfile) await loadPatientAssignedWorkerAndBadges();
        const pid = patientCachedProfile?.id;
        if (!pid) return;
        try {
            const rec = await apiRequest(`/api/consultations/unified-record/${pid}`);
            container.innerHTML = renderUnifiedRecordHtml(rec);
        } catch (_) {}
    }

    function renderUnifiedRecordHtml(rec) {
        if (!rec) return "";
        const p = rec.profile || {};
        const docs = rec.documents || [];
        const meds = rec.medications || [];
        const consults = rec.consultations || [];
        const appts = rec.appointments || [];
        const emergencies = rec.emergency_cases || [];
        return `
            <div class="hospital-card space-y-2">
                <h3 class="text-lg font-bold text-[var(--text)]">${esc(p.full_name)} (${esc(p.patient_code)})</h3>
                <p class="text-base text-[var(--text-muted)]">${esc(p.age || "-")} yrs · ${esc(p.gender || "-")} · ${esc(p.village || "-")} · ${esc(p.phone || "-")}</p>
                ${rec.assigned_worker ? `<p class="text-base text-[var(--text)]"><strong>${esc(tr("admin_assigned_worker_col", "Assigned Worker"))}:</strong> ${esc(rec.assigned_worker.name)} (${esc(rec.assigned_worker.worker_code)})</p>` : ""}
                ${p.care_notes ? `<div class="p-3 rounded-lg border border-[var(--border)] bg-[var(--surface-soft)] text-base whitespace-pre-line"><strong>${esc(tr("worker_home_notes", "Worker Remarks"))}:</strong>\n${esc(p.care_notes)}</div>` : ""}
            </div>
            <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div class="hospital-card space-y-2">
                    <h4 class="text-base font-bold text-[var(--text)]">${esc(tr("nav_prescriptions", "Prescriptions & Reports"))} (${docs.length})</h4>
                    ${docs.length ? docs.map(d => `<div class="p-2.5 rounded border border-[var(--border)] text-base"><strong>${esc(d.title)}</strong> (${esc(d.document_type)})<p class="text-[var(--text-muted)]">${esc(d.created_at || "")}</p></div>`).join("") : `<p class="text-base text-[var(--text-muted)]">None recorded.</p>`}
                </div>
                <div class="hospital-card space-y-2">
                    <h4 class="text-base font-bold text-[var(--text)]">${esc(tr("nav_reminders", "Medications"))} (${meds.length})</h4>
                    ${meds.length ? meds.map(m => `<div class="p-2.5 rounded border border-[var(--border)] text-base"><strong>${esc(m.medicine_name)}</strong> — ${esc(m.dosage)} (${esc(m.status)})</div>`).join("") : `<p class="text-base text-[var(--text-muted)]">None recorded.</p>`}
                </div>
                <div class="hospital-card space-y-2">
                    <h4 class="text-base font-bold text-[var(--text)]">${esc(tr("nav_consultations", "Previous Consultations"))} (${consults.length})</h4>
                    ${consults.length ? consults.map(c => `<div class="p-2.5 rounded border border-[var(--border)] text-base space-y-1"><div class="flex justify-between"><strong>${esc(c.created_at)}</strong><span class="badge ${statusBadgeClass(c.status)}">${esc(c.status)}</span></div><p>${esc(c.symptoms || c.clinical_remarks || "")}</p>${c.next_follow_up_date ? `<p class="text-[var(--primary)] font-semibold">Follow-up: ${esc(c.next_follow_up_date)}</p>` : ""}</div>`).join("") : `<p class="text-base text-[var(--text-muted)]">No consultations recorded.</p>`}
                </div>
                <div class="hospital-card space-y-2">
                    <h4 class="text-base font-bold text-[var(--text)]">${esc(tr("nav_appointments", "Appointments & Urgent Cases"))} (${appts.length} / ${emergencies.length})</h4>
                    ${appts.slice(0, 5).map(a => `<div class="p-2.5 rounded border border-[var(--border)] text-base">${esc(a.appointment_date)} ${esc(a.appointment_time)} · ${esc(a.consultation_type)} (${esc(a.status)})</div>`).join("")}
                    ${emergencies.slice(0, 5).map(e => `<div class="p-2.5 rounded border border-[var(--danger)] bg-[var(--warn-bg)] text-base"><strong>Urgent (${esc(e.urgency_level)}):</strong> ${esc(e.symptoms_summary)} (${esc(e.status)})</div>`).join("")}
                </div>
            </div>
        `;
    }

    async function loadPatientEmergencies() {
        const list = document.getElementById("pat-emergency-cases-list");
        if (!list) return;
        try {
            const rows = await apiRequest("/api/emergencies");
            if (!Array.isArray(rows) || !rows.length) {
                list.innerHTML = `<p class="text-base text-[var(--text-muted)]">${esc(tr("emerg_none_patient", "No urgent assistance requests submitted."))}</p>`;
                return;
            }
            list.innerHTML = rows.map(c => `
                <div class="p-3 rounded-lg border border-[var(--border)] bg-[var(--surface)] space-y-1">
                    <div class="flex flex-wrap justify-between gap-2">
                        <span class="font-bold text-[var(--text)]">${esc(c.urgency_level.toUpperCase())} — ${esc(c.created_at || "")}</span>
                        <span class="badge ${statusBadgeClass(c.status)}">${esc(c.status)}</span>
                    </div>
                    <p class="text-base text-[var(--text)]">${esc(c.symptoms_summary)}</p>
                    ${c.worker_remarks ? `<p class="text-base text-[var(--text-muted)]"><strong>${esc(tr("appt_worker_remarks", "Worker remarks"))}:</strong> ${esc(c.worker_remarks)}</p>` : ""}
                </div>
            `).join("");
        } catch (_) {}
    }

    async function submitPatientEmergencyCase(e) {
        e.preventDefault();
        const urgency_level = document.getElementById("pat-emerg-urgency")?.value || "high";
        const symptoms_summary = document.getElementById("pat-emerg-symptoms")?.value?.trim();
        const contact_phone = document.getElementById("pat-emerg-phone")?.value?.trim();
        const location_text = document.getElementById("pat-emerg-location")?.value?.trim();
        if (!symptoms_summary) return;
        try {
            const res = await apiRequest("/api/emergencies", {
                method: "POST",
                body: JSON.stringify({ urgency_level, symptoms_summary, contact_phone, location_text }),
            });
            if (res) {
                document.getElementById("pat-emerg-form")?.reset();
                showToast(res.emergency_notice || "Urgent request sent.", "warning");
                await loadPatientEmergencies();
            }
        } catch (_) {}
    }

    // -------------------------------------------------------------------------
    // WORKER CONNECTED CARE
    // -------------------------------------------------------------------------
    let workerMsgPatientId = null;

    async function loadWorkerAppointmentsView() {
        const apptsEl = document.getElementById("worker-appointments-list");
        const slotsEl = document.getElementById("worker-slots-list");
        if (!apptsEl) return;
        try {
            const [appts, slots] = await Promise.all([
                apiRequest("/api/appointments").catch(() => []),
                apiRequest("/api/appointments/slots").catch(() => []),
            ]);
            if (slotsEl) {
                slotsEl.innerHTML = (Array.isArray(slots) && slots.length)
                    ? slots.map(s => `<div class="p-2.5 rounded-lg border border-[var(--border)] bg-[var(--surface)] flex flex-wrap items-center justify-between gap-2 text-base"><span>${esc(s.slot_date)} · ${esc(s.start_time)}–${esc(s.end_time)} (${esc(s.consultation_type)})</span><button type="button" class="btn btn-danger-outline btn-sm" onclick="window.CareConnect.deleteWorkerSlot(${s.id})">${esc(tr("btn_delete", "Delete"))}</button></div>`).join("")
                    : `<p class="text-base text-[var(--text-muted)]">${esc(tr("worker_no_slots", "No upcoming availability slots published."))}</p>`;
            }
            if (!Array.isArray(appts) || !appts.length) {
                apptsEl.innerHTML = `<p class="text-base text-[var(--text-muted)]">${esc(tr("appt_empty_worker", "No appointment requests for your patients."))}</p>`;
                return;
            }
            apptsEl.innerHTML = appts.map(a => {
                const isPending = a.status === "pending";
                const isApproved = a.status === "approved";
                const canJoin = isApproved && (a.consultation_type === "audio" || a.consultation_type === "video");
                return `
                    <article class="hospital-card space-y-2">
                        <div class="flex flex-wrap items-center justify-between gap-2">
                            <div>
                                <h4 class="text-base font-bold text-[var(--text)]">${esc(a.patient_name)} (${esc(a.patient_code)}) — ${esc(a.appointment_date)} ${esc(a.appointment_time)}</h4>
                                <p class="text-base text-[var(--text-muted)]">${esc(a.consultation_type)}${a.reason ? ` · ${esc(a.reason)}` : ""}</p>
                            </div>
                            <span class="badge ${statusBadgeClass(a.status)}">${esc(a.status)}</span>
                        </div>
                        <div class="flex flex-wrap gap-2">
                            ${isPending ? `<button type="button" class="btn btn-primary btn-sm" onclick="window.CareConnect.reviewWorkerAppt(${a.id}, 'approved')">${esc(tr("appt_approve", "Approve"))}</button>` : ""}
                            ${isPending ? `<button type="button" class="btn btn-danger-outline btn-sm" onclick="window.CareConnect.reviewWorkerAppt(${a.id}, 'rejected')">${esc(tr("appt_reject", "Reject"))}</button>` : ""}
                            ${isApproved ? `<button type="button" class="btn btn-outline btn-sm" onclick="window.CareConnect.reviewWorkerAppt(${a.id}, 'completed')">${esc(tr("appt_complete", "Mark Completed"))}</button>` : ""}
                            ${canJoin ? `<button type="button" class="btn btn-primary btn-sm" onclick="window.VillageCareRTC.join(${a.id}, '${esc(a.consultation_type)}')">${esc(tr("rtc_join_call", "Join Consultation"))}</button>` : ""}
                            ${(isPending || isApproved) ? `<button type="button" class="btn btn-danger-outline btn-sm" onclick="window.CareConnect.cancelAppt(${a.id}, 'worker')">${esc(tr("appt_cancel", "Cancel"))}</button>` : ""}
                        </div>
                    </article>
                `;
            }).join("");
        } catch (_) {}
    }

    async function createWorkerSlot(e) {
        e.preventDefault();
        const slot_date = document.getElementById("wslot-date")?.value;
        const start_time = document.getElementById("wslot-start")?.value;
        const end_time = document.getElementById("wslot-end")?.value;
        const consultation_type = document.getElementById("wslot-type")?.value || "any";
        try {
            const res = await apiRequest("/api/appointments/slots", {
                method: "POST",
                body: JSON.stringify({ slot_date, start_time, end_time, consultation_type }),
            });
            if (res) {
                document.getElementById("worker-slot-form")?.reset();
                showToast(tr("worker_slot_added", "Availability slot published."), "success");
                await loadWorkerAppointmentsView();
            }
        } catch (_) {}
    }

    async function deleteWorkerSlot(slotId) {
        try {
            await apiRequest(`/api/appointments/slots/${slotId}`, { method: "DELETE" });
            await loadWorkerAppointmentsView();
        } catch (_) {}
    }

    async function reviewWorkerAppt(apptId, nextStatus) {
        const remarks = window.prompt(tr("appt_prompt_remarks", "Optional remarks for patient:"), "") || "";
        try {
            const res = await apiRequest(`/api/appointments/${apptId}/status`, {
                method: "PUT",
                body: JSON.stringify({ status: nextStatus, worker_remarks: remarks }),
            });
            if (res) {
                showToast(`Appointment ${nextStatus}.`, "success");
                await loadWorkerAppointmentsView();
            }
        } catch (_) {}
    }

    async function loadWorkerMessagesView() {
        const threadsEl = document.getElementById("worker-msg-threads");
        const feedEl = document.getElementById("worker-messages-feed");
        if (!threadsEl || !feedEl) return;
        try {
            const threads = await apiRequest("/api/messages/threads");
            if (!Array.isArray(threads) || !threads.length) {
                threadsEl.innerHTML = `<p class="text-base text-[var(--text-muted)]">${esc(tr("worker_no_assigned_patients", "No patients currently assigned to you."))}</p>`;
                feedEl.innerHTML = "";
                return;
            }
            if (!workerMsgPatientId || !threads.some(t => t.patient_id === workerMsgPatientId)) {
                workerMsgPatientId = threads[0].patient_id;
            }
            threadsEl.innerHTML = threads.map(th => `
                <button type="button" onclick="window.CareConnect.selectWorkerThread(${th.patient_id})" class="w-full text-left p-3 rounded-lg border ${th.patient_id === workerMsgPatientId ? "border-[var(--primary)] bg-[var(--primary-tint)]" : "border-[var(--border)] bg-[var(--surface)]"} flex items-center justify-between gap-2">
                    <div class="min-w-0 flex-1">
                        <p class="font-bold text-[var(--text)]">${esc(th.peer_name)} (${esc(th.peer_code)})</p>
                        <p class="text-base text-[var(--text-muted)] truncate">${esc(th.last_message || "No messages yet")}</p>
                    </div>
                    ${th.unread_count > 0 ? `<span class="badge badge-coral">${th.unread_count}</span>` : ""}
                </button>
            `).join("");
            await loadWorkerThreadMessages(workerMsgPatientId);
        } catch (_) {}
    }

    async function selectWorkerThread(patientId) {
        workerMsgPatientId = Number(patientId);
        await loadWorkerMessagesView();
    }

    async function loadWorkerThreadMessages(patientId) {
        const feedEl = document.getElementById("worker-messages-feed");
        const titleEl = document.getElementById("worker-msg-peer-header");
        if (!feedEl) return;
        try {
            const data = await apiRequest(`/api/messages/${patientId}`);
            if (titleEl) titleEl.textContent = `${data.patient_name}`;
            feedEl.innerHTML = (data.messages && data.messages.length)
                ? data.messages.map(m => renderMessageBubble(m)).join("")
                : `<p class="text-base text-[var(--text-muted)]">${esc(tr("msg_empty", "No messages yet. Start the conversation below."))}</p>`;
            feedEl.scrollTop = feedEl.scrollHeight;
        } catch (_) {}
    }

    async function sendWorkerMessage(e) {
        e.preventDefault();
        if (!workerMsgPatientId) return;
        const bodyEl = document.getElementById("worker-msg-body");
        const fileEl = document.getElementById("worker-msg-file");
        const cleanBody = bodyEl?.value?.trim() || "";
        const attachedFile = fileEl?.files?.[0] || null;
        if (!cleanBody && !attachedFile) {
            showToast("Write a message or attach a file before sending.", "warning");
            return;
        }
        const submitBtn = e.target?.querySelector('button[type="submit"]');
        if (submitBtn) submitBtn.disabled = true;
        const fd = new FormData();
        fd.append("body", cleanBody);
        if (attachedFile) fd.append("file", attachedFile);
        try {
            const token = typeof getToken === "function" ? getToken() : "";
            const resp = await fetch(`/api/messages/${workerMsgPatientId}`, {
                method: "POST",
                headers: token ? { Authorization: `Bearer ${token}` } : {},
                body: fd,
            });
            if (!resp.ok) {
                const err = await resp.json().catch(() => ({}));
                showToast(err.detail || "Could not send message.", "error");
                return;
            }
            if (bodyEl) bodyEl.value = "";
            if (fileEl) fileEl.value = "";
            await loadWorkerMessagesView();
        } catch (_) {
            showToast("Network error sending message. Check connection and try again.", "error");
        } finally {
            if (submitBtn) submitBtn.disabled = false;
        }
    }

    async function loadWorkerConsultationsView() {
        const pSel = document.getElementById("wcons-patient-select");
        const listEl = document.getElementById("worker-consultations-list");
        try {
            const [patients, consults] = await Promise.all([
                apiRequest("/api/worker/patients").catch(() => []),
                apiRequest("/api/consultations").catch(() => []),
            ]);
            if (pSel && Array.isArray(patients)) {
                const cur = pSel.value;
                pSel.innerHTML = patients.map(p => `<option value="${p.id}">${esc(p.full_name)} (${esc(p.patient_code)})</option>`).join("") || `<option value="">No assigned patients</option>`;
                if (cur && Array.from(pSel.options).some(o => o.value === cur)) pSel.value = cur;
                if (pSel.value) await loadWorkerConsultationContext(Number(pSel.value));
            }
            if (listEl) {
                listEl.innerHTML = (Array.isArray(consults) && consults.length)
                    ? consults.map(c => `<div class="hospital-card space-y-1"><div class="flex flex-wrap justify-between gap-2"><strong>${esc(c.patient_name)} · ${esc(c.created_at)}</strong><span class="badge ${statusBadgeClass(c.status)}">${esc(c.status)}</span></div><p class="text-base">${esc(c.symptoms)}</p><p class="text-base text-[var(--text-muted)]">${esc(c.clinical_remarks || "")}</p>${c.next_follow_up_date ? `<p class="text-base font-semibold text-[var(--primary)]">Follow-up: ${esc(c.next_follow_up_date)}</p>` : ""}</div>`).join("")
                    : `<p class="text-base text-[var(--text-muted)]">${esc(tr("cons_empty", "No consultation entries recorded yet."))}</p>`;
            }
        } catch (_) {}
    }

    async function loadWorkerConsultationContext(patientId) {
        const docsBox = document.getElementById("wcons-docs-checkboxes");
        const unifiedBox = document.getElementById("worker-unified-record-box");
        if (!patientId) return;
        try {
            const rec = await apiRequest(`/api/consultations/unified-record/${patientId}`);
            if (docsBox) {
                docsBox.innerHTML = (rec.documents && rec.documents.length)
                    ? rec.documents.map(d => `<label class="inline-flex items-center gap-2 p-2 rounded border border-[var(--border)] bg-[var(--surface)] text-base"><input type="checkbox" name="wcons-doc-id" value="${d.id}"> <span>${esc(d.title)}</span></label>`).join("")
                    : `<p class="text-base text-[var(--text-muted)]">No uploaded reports/prescriptions for this patient.</p>`;
            }
            if (unifiedBox) unifiedBox.innerHTML = renderUnifiedRecordHtml(rec);
        } catch (_) {}
    }

    async function submitWorkerConsultation(e) {
        e.preventDefault();
        const patient_id = parseInt(document.getElementById("wcons-patient-select")?.value || "0", 10);
        if (!patient_id) return;
        const linked_document_ids = Array.from(document.querySelectorAll('input[name="wcons-doc-id"]:checked')).map(cb => parseInt(cb.value, 10));
        const payload = {
            patient_id,
            symptoms: document.getElementById("wcons-symptoms")?.value?.trim(),
            observations: document.getElementById("wcons-observations")?.value?.trim(),
            clinical_remarks: document.getElementById("wcons-remarks")?.value?.trim(),
            follow_up_instructions: document.getElementById("wcons-followup-inst")?.value?.trim(),
            next_follow_up_date: document.getElementById("wcons-next-date")?.value || null,
            status: document.getElementById("wcons-status")?.value || "open",
            linked_document_ids,
        };
        try {
            const res = await apiRequest("/api/consultations", { method: "POST", body: JSON.stringify(payload) });
            if (res) {
                showToast(res.message, "success");
                document.getElementById("worker-consultation-form")?.reset();
                document.getElementById("wcons-patient-select").value = String(patient_id);
                await loadWorkerConsultationsView();
            }
        } catch (_) {}
    }

    async function loadWorkerEmergenciesView() {
        const list = document.getElementById("worker-emergencies-list");
        if (!list) return;
        try {
            const rows = await apiRequest("/api/emergencies");
            if (!Array.isArray(rows) || !rows.length) {
                list.innerHTML = `<p class="text-base text-[var(--text-muted)]">${esc(tr("emerg_none_worker", "No urgent cases assigned to your roster."))}</p>`;
                return;
            }
            list.innerHTML = rows.map(c => `
                <article class="hospital-card space-y-2 border-[var(--danger)]">
                    <div class="flex flex-wrap justify-between gap-2">
                        <h4 class="font-bold text-[var(--text)]">${esc(c.patient_name)} (${esc(c.patient_code)}) · ${esc(c.contact_phone)}</h4>
                        <span class="badge ${statusBadgeClass(c.status)}">${esc(c.urgency_level)} / ${esc(c.status)}</span>
                    </div>
                    <p class="text-base">${esc(c.symptoms_summary)}</p>
                    <p class="text-base text-[var(--text-muted)]">Location: ${esc(c.location_text || "—")}</p>
                    <div class="grid grid-cols-1 md:grid-cols-3 gap-2 pt-2">
                        <select id="wemerg-urg-${c.id}" class="form-select"><option value="critical" ${c.urgency_level === "critical" ? "selected" : ""}>critical</option><option value="high" ${c.urgency_level === "high" ? "selected" : ""}>high</option><option value="moderate" ${c.urgency_level === "moderate" ? "selected" : ""}>moderate</option></select>
                        <select id="wemerg-st-${c.id}" class="form-select"><option value="open" ${c.status === "open" ? "selected" : ""}>open</option><option value="in_progress" ${c.status === "in_progress" ? "selected" : ""}>in_progress</option><option value="escalated" ${c.status === "escalated" ? "selected" : ""}>escalated</option><option value="resolved" ${c.status === "resolved" ? "selected" : ""}>resolved</option></select>
                        <button type="button" class="btn btn-primary btn-sm" onclick="window.CareConnect.updateEmergency(${c.id}, 'worker')">${esc(tr("btn_save", "Save"))}</button>
                    </div>
                    <input id="wemerg-rem-${c.id}" type="text" class="form-input" value="${esc(c.worker_remarks)}" placeholder="Clinical / triage remarks...">
                </article>
            `).join("");
        } catch (_) {}
    }

    // -------------------------------------------------------------------------
    // ADMIN CONNECTED CARE
    // -------------------------------------------------------------------------
    async function loadAdminConnectivityOverview() {
        const box = document.getElementById("admin-connectivity-cards");
        try {
            const ov = await apiRequest("/api/admin/connectivity-overview");
            if (box && ov) {
                box.innerHTML = `
                    <div class="stat-card tone-cobalt"><p class="stat-label">${esc(tr("admin_assigned_patients", "Assigned / Unassigned"))}</p><p class="stat-value">${ov.assigned_patients} / ${ov.unassigned_patients}</p></div>
                    <div class="stat-card tone-teal"><p class="stat-label">${esc(tr("admin_appts_pending_conflicts", "Appts Pending / Conflicts"))}</p><p class="stat-value">${ov.appointments_pending} / ${ov.appointments_conflicts}</p></div>
                    <div class="stat-card tone-purple"><p class="stat-label">${esc(tr("admin_comms_counts", "Messages (Total / Unread)"))}</p><p class="stat-value">${ov.messages_total_count} / ${ov.messages_unread_count}</p></div>
                    <div class="stat-card tone-coral"><p class="stat-label">${esc(tr("admin_emergencies_open", "Urgent Cases Open"))}</p><p class="stat-value">${ov.emergency_open}</p></div>
                `;
            }
        } catch (_) {}
    }

    async function loadAdminAssignmentHistory() {
        const tbody = document.getElementById("adm-assignment-history-tbody");
        if (!tbody) return;
        try {
            const rows = await apiRequest("/api/admin/assignments/history?limit=30");
            if (!Array.isArray(rows) || !rows.length) {
                tbody.innerHTML = `<tr><td colspan="5" class="text-center py-4 text-base text-[var(--text-muted)]">No assignment changes recorded yet.</td></tr>`;
                return;
            }
            tbody.innerHTML = rows.map(r => `
                <tr>
                    <td>${esc(r.patient_name)} (${esc(r.patient_code)})</td>
                    <td><span class="badge badge-info">${esc(r.action)}</span></td>
                    <td>${esc(r.worker_name ? `${r.worker_name} (${r.worker_code || ""})` : "None")}</td>
                    <td>${esc(r.previous_worker_name || "—")}</td>
                    <td>${esc(r.created_at || "")}</td>
                </tr>
            `).join("");
        } catch (_) {}
    }

    async function loadAdminAppointments() {
        const tbody = document.getElementById("adm-appointments-tbody");
        if (!tbody) return;
        const filterVal = document.getElementById("adm-appt-status-filter")?.value || "";
        const q = filterVal ? `?status_filter=${encodeURIComponent(filterVal)}` : "";
        try {
            const rows = await apiRequest(`/api/appointments${q}`);
            if (!Array.isArray(rows) || !rows.length) {
                tbody.innerHTML = `<tr><td colspan="6" class="text-center py-6 text-base text-[var(--text-muted)]">No appointments found.</td></tr>`;
                return;
            }
            tbody.innerHTML = rows.map(a => `
                <tr>
                    <td>${esc(a.patient_name)} (${esc(a.patient_code)})</td>
                    <td>${esc(a.worker_name)}</td>
                    <td>${esc(a.appointment_date)} ${esc(a.appointment_time)} ${a.has_conflict ? `<span class="badge badge-coral">Conflict</span>` : ""}</td>
                    <td>${esc(a.consultation_type)}</td>
                    <td><span class="badge ${statusBadgeClass(a.status)}">${esc(a.status)}</span></td>
                    <td class="text-right">${(a.status === "pending" || a.status === "approved") ? `<button type="button" class="btn btn-danger-outline btn-sm" onclick="window.CareConnect.cancelAppt(${a.id}, 'admin')">Cancel</button>` : "—"}</td>
                </tr>
            `).join("");
        } catch (_) {}
    }

    async function loadAdminEmergencies() {
        const tbody = document.getElementById("adm-emergencies-tbody");
        if (!tbody) return;
        try {
            const [rows, workers] = await Promise.all([
                apiRequest("/api/emergencies").catch(() => []),
                apiRequest("/api/admin/workers").catch(() => []),
            ]);
            if (!Array.isArray(rows) || !rows.length) {
                tbody.innerHTML = `<tr><td colspan="6" class="text-center py-6 text-base text-[var(--text-muted)]">No emergency cases reported.</td></tr>`;
                return;
            }
            const workerOpts = (Array.isArray(workers) ? workers : []).filter(w => w.is_active);
            tbody.innerHTML = rows.map(c => `
                <tr>
                    <td>${esc(c.patient_name)} (${esc(c.patient_code)})</td>
                    <td><span class="badge ${statusBadgeClass(c.urgency_level)}">${esc(c.urgency_level)}</span></td>
                    <td>${esc(c.symptoms_summary)}</td>
                    <td><select id="aemerg-w-${c.id}" class="form-select">${`<option value="">Unassigned</option>` + workerOpts.map(w => `<option value="${w.id}" ${c.assigned_worker_id === w.id ? "selected" : ""}>${esc(w.full_name)}</option>`).join("")}</select></td>
                    <td><select id="aemerg-st-${c.id}" class="form-select"><option value="open" ${c.status === "open" ? "selected" : ""}>open</option><option value="in_progress" ${c.status === "in_progress" ? "selected" : ""}>in_progress</option><option value="escalated" ${c.status === "escalated" ? "selected" : ""}>escalated</option><option value="resolved" ${c.status === "resolved" ? "selected" : ""}>resolved</option></select></td>
                    <td class="text-right"><button type="button" class="btn btn-primary btn-sm" onclick="window.CareConnect.updateEmergency(${c.id}, 'admin')">Save</button></td>
                </tr>
            `).join("");
        } catch (_) {}
    }

    async function updateEmergency(caseId, actorRole) {
        const payload = actorRole === "worker"
            ? {
                urgency_level: document.getElementById(`wemerg-urg-${caseId}`)?.value,
                status: document.getElementById(`wemerg-st-${caseId}`)?.value,
                worker_remarks: document.getElementById(`wemerg-rem-${caseId}`)?.value?.trim(),
            }
            : {
                status: document.getElementById(`aemerg-st-${caseId}`)?.value,
                assigned_worker_id: parseInt(document.getElementById(`aemerg-w-${caseId}`)?.value || "0", 10) || null,
            };
        try {
            const res = await apiRequest(`/api/emergencies/${caseId}`, { method: "PUT", body: JSON.stringify(payload) });
            if (res) {
                showToast("Emergency case updated.", "success");
                if (actorRole === "worker") await loadWorkerEmergenciesView();
                else { await loadAdminEmergencies(); await loadAdminConnectivityOverview(); }
            }
        } catch (_) {}
    }

    async function loadAdminCommunicationsSummary() {
        const box = document.getElementById("adm-comms-summary-grid");
        if (!box) return;
        try {
            const ov = await apiRequest("/api/admin/connectivity-overview");
            if (!ov) return;
            box.innerHTML = `
                <div class="hospital-card"><p class="stat-label">Total Private Messages Sent</p><p class="stat-value">${ov.messages_total_count}</p><p class="text-base text-[var(--text-muted)]">Unread: ${ov.messages_unread_count}</p></div>
                <div class="hospital-card"><p class="stat-label">Consultation Entries Recorded</p><p class="stat-value">${ov.consultations_total}</p></div>
                <div class="hospital-card"><p class="stat-label">Emergency Cases (Open / Resolved)</p><p class="stat-value">${ov.emergency_open} / ${ov.emergency_resolved}</p></div>
                <div class="hospital-card"><p class="stat-label">Appointments (Completed / Conflicts)</p><p class="stat-value">${ov.appointments_completed} / ${ov.appointments_conflicts}</p></div>
            `;
        } catch (_) {}
    }

    document.addEventListener("DOMContentLoaded", () => {
        const u = typeof getUser === "function" ? getUser() : null;
        if (!u) return;
        if (u.role === "patient") {
            loadPatientAssignedWorkerAndBadges();
            loadPatientEmergencies();
        } else if (u.role === "healthcare_worker") {
            loadWorkerAppointmentsView();
            loadWorkerEmergenciesView();
        } else if (u.role === "admin") {
            loadAdminConnectivityOverview();
            loadAdminAssignmentHistory();
            loadAdminAppointments();
            loadAdminEmergencies();
            loadAdminCommunicationsSummary();
        }
    });

    function speakAppointmentGuide() {
        const steps = [
            tr("appt_guide_title", "How to Book an Appointment"),
            tr("appt_guide_intro", "Follow these simple steps:"),
        ];
        for (let i = 1; i <= 10; i += 1) {
            steps.push(tr(`appt_step_${i}`, ""));
        }
        const text = steps.filter(Boolean).join(" ");
        const lang = typeof currentLanguage === "string" ? currentLanguage : "en";
        window.voiceAssistant?.speak?.(text, lang);
    }

    window.CareConnect = {
        loadPatientAssignedWorkerAndBadges,
        pickPatientSlot,
        loadPatientAppointmentsView,
        submitPatientAppointment,
        reschedulePatientAppt,
        cancelAppt,
        speakAppointmentGuide,
        loadPatientMessagesView,
        sendPatientMessage,
        openAttachment,
        loadPatientUnifiedRecord,
        loadPatientEmergencies,
        submitPatientEmergencyCase,
        loadWorkerAppointmentsView,
        createWorkerSlot,
        deleteWorkerSlot,
        reviewWorkerAppt,
        loadWorkerMessagesView,
        selectWorkerThread,
        sendWorkerMessage,
        loadWorkerConsultationsView,
        loadWorkerConsultationContext,
        submitWorkerConsultation,
        loadWorkerEmergenciesView,
        loadAdminConnectivityOverview,
        loadAdminAssignmentHistory,
        loadAdminAppointments,
        loadAdminEmergencies,
        loadAdminCommunicationsSummary,
        updateEmergency,
    };
})();
