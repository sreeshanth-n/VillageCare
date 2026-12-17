/**
 * VillageCare WebRTC Consultation Client (Audio & Video)
 * Uses real RTCPeerConnection + WebSocket & DB REST fallback signaling.
 * Zero recording by default; respects camera/mic permissions & audio-only fallback.
 */
(function () {
    let pc = null;
    let ws = null;
    let localStream = null;
    let pollTimer = null;
    let lastSignalId = 0;
    let activeApptId = null;
    let isAudioOnly = false;
    let isMuted = false;
    let isCamOff = false;

    function tr(key, fallback) {
        if (typeof window.t === "function") {
            const val = window.t(key);
            if (val && val !== key) return val;
        }
        return fallback;
    }

    function ensureModal() {
        let modal = document.getElementById("vc-webrtc-modal");
        if (modal) return modal;
        modal = document.createElement("div");
        modal.id = "vc-webrtc-modal";
        modal.className = "fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60";
        modal.hidden = true;
        modal.innerHTML = `
            <div class="hospital-card w-full max-w-3xl p-5 space-y-4">
                <div class="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-[var(--border)]">
                    <div>
                        <h3 class="text-lg font-bold text-[var(--text)]" id="rtc-modal-title">Consultation Call</h3>
                        <p class="text-base text-[var(--text-muted)]" id="rtc-room-label"></p>
                    </div>
                    <span class="badge badge-cobalt" id="rtc-conn-status">Idle</span>
                </div>
                <p id="rtc-turn-notice" class="rounded-lg border border-[var(--border)] bg-[var(--warn-bg)] text-[var(--warn-text)] px-3 py-2 text-base" hidden></p>
                <p id="rtc-error-notice" class="rounded-lg border border-[var(--danger)] bg-[var(--warn-bg)] text-[var(--danger)] px-3 py-2 text-base" hidden></p>
                <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
                    <div class="rounded-lg border border-[var(--border)] bg-slate-900 overflow-hidden relative min-h-[180px] flex items-center justify-center">
                        <video id="rtc-remote-video" autoplay playsinline class="w-full h-56 object-cover"></video>
                        <span class="badge badge-teal absolute bottom-2 left-2" id="rtc-remote-label">Remote participant</span>
                    </div>
                    <div class="rounded-lg border border-[var(--border)] bg-slate-800 overflow-hidden relative min-h-[180px] flex items-center justify-center">
                        <video id="rtc-local-video" autoplay playsinline muted class="w-full h-56 object-cover"></video>
                        <span class="badge badge-cobalt absolute bottom-2 left-2" id="rtc-local-label">You</span>
                    </div>
                </div>
                <div class="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[var(--border)]">
                    <div class="flex flex-wrap gap-2">
                        <button type="button" id="rtc-btn-mute" onclick="window.VillageCareRTC.toggleMute()" class="btn btn-outline btn-sm">Mute</button>
                        <button type="button" id="rtc-btn-cam" onclick="window.VillageCareRTC.toggleCamera()" class="btn btn-outline btn-sm">Camera Off</button>
                        <button type="button" id="rtc-btn-audio-only" onclick="window.VillageCareRTC.switchAudioOnly()" class="btn btn-outline btn-sm">Audio-only mode</button>
                    </div>
                    <button type="button" onclick="window.VillageCareRTC.leave()" class="btn btn-danger-outline btn-sm">Leave Consultation</button>
                </div>
            </div>
        `;
        document.body.appendChild(modal);
        return modal;
    }

    function setStatus(text) {
        const el = document.getElementById("rtc-conn-status");
        if (el) el.textContent = text;
    }

    function showError(msg) {
        const el = document.getElementById("rtc-error-notice");
        if (!el) return;
        el.textContent = msg || "";
        el.hidden = !msg;
    }

    async function sendSignal(signalType, payload) {
        if (!activeApptId) return;
        if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ signal_type: signalType, payload }));
            return;
        }
        try {
            await apiRequest(`/api/consultations/appointments/${activeApptId}/signal`, {
                method: "POST",
                body: JSON.stringify({ signal_type: signalType, payload }),
            });
        } catch (_) {}
    }

    async function handleIncomingSignal(msg) {
        if (!pc || !msg || !msg.signal_type) return;
        try {
            if (msg.signal_type === "offer" && msg.payload) {
                await pc.setRemoteDescription(new RTCSessionDescription(msg.payload));
                const answer = await pc.createAnswer();
                await pc.setLocalDescription(answer);
                await sendSignal("answer", answer);
                setStatus(tr("rtc_status_connected", "Connected"));
            } else if (msg.signal_type === "answer" && msg.payload) {
                if (pc.signalingState !== "stable") {
                    await pc.setRemoteDescription(new RTCSessionDescription(msg.payload));
                }
                setStatus(tr("rtc_status_connected", "Connected"));
            } else if (msg.signal_type === "candidate" && msg.payload && msg.payload.candidate) {
                await pc.addIceCandidate(new RTCIceCandidate(msg.payload));
            } else if (msg.signal_type === "leave") {
                setStatus(tr("rtc_status_peer_left", "Participant left"));
            } else if (msg.type === "peer_joined" && !pc.localDescription) {
                const offer = await pc.createOffer();
                await pc.setLocalDescription(offer);
                await sendSignal("offer", offer);
            }
        } catch (err) {
            console.warn("WebRTC signal error:", err);
        }
    }

    async function acquireMedia(audioOnly) {
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
            showError(tr("rtc_unsupported_media", "Camera/microphone access requires a modern browser on HTTPS or localhost."));
            return null;
        }
        try {
            const stream = await navigator.mediaDevices.getUserMedia({ audio: true, video: !audioOnly });
            const localVid = document.getElementById("rtc-local-video");
            if (localVid) localVid.srcObject = stream;
            return stream;
        } catch (err) {
            if (!audioOnly) {
                try {
                    const audioOnlyStream = await navigator.mediaDevices.getUserMedia({ audio: true, video: false });
                    isAudioOnly = true;
                    const localVid = document.getElementById("rtc-local-video");
                    if (localVid) localVid.srcObject = audioOnlyStream;
                    showError(tr("rtc_camera_fallback_audio", "Camera unavailable or denied; switched to audio-only mode."));
                    return audioOnlyStream;
                } catch (_) {}
            }
            showError(tr("rtc_permission_denied", "Microphone or camera permission was denied or unavailable. Check browser permissions and retry."));
            return null;
        }
    }

    async function join(appointmentId, mode) {
        await leave();
        activeApptId = Number(appointmentId);
        isAudioOnly = mode === "audio";
        isMuted = false;
        isCamOff = isAudioOnly;
        lastSignalId = 0;

        const modal = ensureModal();
        modal.hidden = false;
        showError("");
        setStatus(tr("rtc_status_connecting", "Connecting..."));

        let cfg;
        try {
            cfg = await apiRequest(`/api/consultations/appointments/${activeApptId}/rtc-config`);
        } catch (err) {
            showError(err?.message || tr("rtc_access_denied", "Unable to open consultation room."));
            return;
        }

        const roomLabel = document.getElementById("rtc-room-label");
        if (roomLabel) roomLabel.textContent = `Room ${cfg.room_code || activeApptId} (${cfg.consultation_type}) · ${tr("rtc_no_recording", "Not recorded")}`;
        const turnNotice = document.getElementById("rtc-turn-notice");
        if (turnNotice) {
            turnNotice.textContent = cfg.turn_note || "";
            turnNotice.hidden = !cfg.turn_note;
        }

        localStream = await acquireMedia(isAudioOnly);
        if (typeof RTCPeerConnection === "undefined") {
            showError(tr("rtc_no_webrtc", "WebRTC peer connection is not supported in this browser."));
            return;
        }

        pc = new RTCPeerConnection({ iceServers: cfg.ice_servers || [{ urls: "stun:stun.l.google.com:19302" }] });
        if (localStream) {
            localStream.getTracks().forEach(track => pc.addTrack(track, localStream));
        }

        pc.ontrack = (event) => {
            const remoteVid = document.getElementById("rtc-remote-video");
            if (remoteVid && event.streams && event.streams[0]) {
                remoteVid.srcObject = event.streams[0];
            }
        };
        pc.onicecandidate = (event) => {
            if (event.candidate) {
                sendSignal("candidate", event.candidate.toJSON ? event.candidate.toJSON() : event.candidate);
            }
        };
        pc.onconnectionstatechange = () => {
            if (!pc) return;
            if (pc.connectionState === "connected") setStatus(tr("rtc_status_connected", "Connected"));
            else if (pc.connectionState === "disconnected" || pc.connectionState === "connecting") setStatus(tr("rtc_status_reconnecting", "Reconnecting..."));
            else if (pc.connectionState === "failed") setStatus(tr("rtc_status_failed", "Connection failed (TURN relay may be needed on strict networks)"));
        };

        // Open WebSocket if supported + run HTTP polling fallback
        const token = typeof getToken === "function" ? getToken() : "";
        if (token && typeof WebSocket !== "undefined") {
            const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
            try {
                ws = new WebSocket(`${proto}//${window.location.host}/ws/webrtc/${activeApptId}?token=${encodeURIComponent(token)}`);
                ws.onmessage = (evt) => {
                    try { handleIncomingSignal(JSON.parse(evt.data)); } catch (_) {}
                };
                ws.onopen = async () => {
                    try {
                        const offer = await pc.createOffer();
                        await pc.setLocalDescription(offer);
                        await sendSignal("offer", offer);
                    } catch (_) {}
                };
            } catch (_) {}
        }

        pollTimer = setInterval(async () => {
            if (!activeApptId) return;
            try {
                const items = await apiRequest(`/api/consultations/appointments/${activeApptId}/signals?since_id=${lastSignalId}`);
                if (Array.isArray(items)) {
                    for (const s of items) {
                        lastSignalId = Math.max(lastSignalId, Number(s.id || 0));
                        await handleIncomingSignal(s);
                    }
                }
            } catch (_) {}
        }, 1600);
    }

    function toggleMute() {
        if (!localStream) return;
        isMuted = !isMuted;
        localStream.getAudioTracks().forEach(t => { t.enabled = !isMuted; });
        const btn = document.getElementById("rtc-btn-mute");
        if (btn) btn.textContent = isMuted ? tr("rtc_unmute", "Unmute") : tr("rtc_mute", "Mute");
    }

    function toggleCamera() {
        if (!localStream) return;
        isCamOff = !isCamOff;
        localStream.getVideoTracks().forEach(t => { t.enabled = !isCamOff; });
        const btn = document.getElementById("rtc-btn-cam");
        if (btn) btn.textContent = isCamOff ? tr("rtc_cam_on", "Camera On") : tr("rtc_cam_off", "Camera Off");
    }

    function switchAudioOnly() {
        if (!localStream) return;
        isAudioOnly = true;
        isCamOff = true;
        localStream.getVideoTracks().forEach(t => { t.enabled = false; });
        const btn = document.getElementById("rtc-btn-cam");
        if (btn) btn.textContent = tr("rtc_cam_on", "Camera On");
        setStatus(tr("rtc_audio_only_active", "Audio-only mode active"));
    }

    async function leave() {
        if (activeApptId) {
            try { await sendSignal("leave", {}); } catch (_) {}
        }
        if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
        if (ws) { try { ws.close(); } catch (_) {} ws = null; }
        if (pc) { try { pc.close(); } catch (_) {} pc = null; }
        if (localStream) {
            localStream.getTracks().forEach(t => { try { t.stop(); } catch (_) {} });
            localStream = null;
        }
        activeApptId = null;
        const modal = document.getElementById("vc-webrtc-modal");
        if (modal) modal.hidden = true;
    }

    window.VillageCareRTC = { join, leave, toggleMute, toggleCamera, switchAudioOnly };
})();
