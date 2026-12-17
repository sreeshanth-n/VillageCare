/**
 * Live Camera Prescription Scanner using HTML5 WebRTC MediaDevices API
 * Optimized for mobile cameras and webcams in rural clinical settings.
 */

class CameraScanner {
    constructor() {
        this.stream = null;
        this.videoEl = null;
        this.canvasEl = null;
        this.onCaptureCallback = null;
    }

    async startCamera(videoElementId, onCapture) {
        this.videoEl = document.getElementById(videoElementId);
        this.onCaptureCallback = onCapture;

        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
            showToast("Camera access not supported on this browser. Please use standard file upload.", "error");
            return false;
        }

        try {
            // Prefer environment camera on mobile phones
            const constraints = {
                video: {
                    facingMode: { ideal: "environment" },
                    width: { ideal: 1920 },
                    height: { ideal: 1080 }
                }
            };

            this.stream = await navigator.mediaDevices.getUserMedia(constraints);
            if (this.videoEl) {
                this.videoEl.srcObject = this.stream;
                await this.videoEl.play();
            }
            return true;
        } catch (err) {
            console.error("Camera access error:", err);
            // Fallback without environment constraint
            try {
                this.stream = await navigator.mediaDevices.getUserMedia({ video: true });
                if (this.videoEl) {
                    this.videoEl.srcObject = this.stream;
                    await this.videoEl.play();
                }
                return true;
            } catch (fallbackErr) {
                showToast("Could not access camera. Please allow camera permissions or upload an image file.", "warning");
                return false;
            }
        }
    }

    captureSnapshot() {
        if (!this.videoEl || !this.stream) {
            showToast("Camera stream is not active.", "error");
            return null;
        }

        const width = this.videoEl.videoWidth || 800;
        const height = this.videoEl.videoHeight || 1000;

        const canvas = document.createElement("canvas");
        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext("2d");
        ctx.drawImage(this.videoEl, 0, 0, width, height);

        return new Promise((resolve) => {
            canvas.toBlob((blob) => {
                const file = new File([blob], `prescription_camera_${Date.now()}.jpg`, { type: "image/jpeg" });
                this.stopCamera();
                if (this.onCaptureCallback) {
                    this.onCaptureCallback(file);
                }
                resolve(file);
            }, "image/jpeg", 0.92);
        });
    }

    stopCamera() {
        if (this.stream) {
            this.stream.getTracks().forEach(track => track.stop());
            this.stream = null;
        }
        if (this.videoEl) {
            this.videoEl.srcObject = null;
        }
    }
}

window.cameraScanner = new CameraScanner();


