import { useEffect, useRef, useState } from "react";
import { compressImage } from "../lib/imageCompressor.js";

export default function CameraCapture({ onCapture, position, locating, onRequestLocation }) {
  const videoRef = useRef(null);
  const [stream, setStream] = useState(null);
  const [facingMode, setFacingMode] = useState("environment");
  const [hasMultipleCameras, setHasMultipleCameras] = useState(false);
  const [cameraError, setCameraError] = useState(null);
  const [capturing, setCapturing] = useState(false);

  // Check for multiple video input devices (front & back cameras)
  useEffect(() => {
    async function checkCameras() {
      try {
        if (!navigator.mediaDevices?.enumerateDevices) return;
        const devices = await navigator.mediaDevices.enumerateDevices();
        const videoDevices = devices.filter((d) => d.kind === "videoinput");
        setHasMultipleCameras(videoDevices.length > 1);
      } catch (err) {
        console.warn("Could not enumerate camera devices:", err);
      }
    }
    checkCameras();
  }, []);

  // Initialize and manage camera stream
  useEffect(() => {
    let activeStream = null;
    let isMounted = true;

    async function startCamera() {
      setCameraError(null);
      try {
        if (!navigator.mediaDevices?.getUserMedia) {
          throw new Error("Live camera is not supported on this browser or connection.");
        }

        // Try preferred facing mode, fallback to default if not available
        let newStream;
        try {
          newStream = await navigator.mediaDevices.getUserMedia({
            video: {
              facingMode: { ideal: facingMode },
              width: { ideal: 1920 },
              height: { ideal: 1080 },
            },
            audio: false,
          });
        } catch (e) {
          // Fallback to any video input
          newStream = await navigator.mediaDevices.getUserMedia({
            video: true,
            audio: false,
          });
        }

        if (!isMounted) {
          newStream.getTracks().forEach((track) => track.stop());
          return;
        }

        activeStream = newStream;
        setStream(newStream);

        if (videoRef.current) {
          videoRef.current.srcObject = newStream;
        }
      } catch (err) {
        if (!isMounted) return;
        console.error("Camera access error:", err);
        if (err.name === "NotAllowedError" || err.name === "PermissionDeniedError") {
          setCameraError("Camera permission denied. Please allow camera access in your browser.");
        } else if (err.name === "NotFoundError" || err.name === "DevicesNotFoundError") {
          setCameraError("No camera found on this device.");
        } else {
          setCameraError(`Camera unavailable: ${err.message}`);
        }
      }
    }

    startCamera();

    return () => {
      isMounted = false;
      if (activeStream) {
        activeStream.getTracks().forEach((track) => track.stop());
      }
    };
  }, [facingMode]);

  function toggleCamera() {
    setFacingMode((prev) => (prev === "environment" ? "user" : "environment"));
  }

  async function takePhoto() {
    if (!videoRef.current || capturing) return;

    const video = videoRef.current;
    const width = video.videoWidth || 1280;
    const height = video.videoHeight || 720;

    setCapturing(true);

    try {
      const canvas = document.createElement("canvas");
      canvas.width = width;
      canvas.height = height;
      const ctx = canvas.getContext("2d");

      // Draw current video frame
      ctx.drawImage(video, 0, 0, width, height);

      // Convert frame to blob
      const rawBlob = await new Promise((resolve, reject) => {
        canvas.toBlob(
          (b) => {
            if (b) resolve(b);
            else reject(new Error("Failed to capture frame from camera"));
          },
          "image/jpeg",
          0.95
        );
      });

      // Pass through client-side compression & resizing
      const compressedFile = await compressImage(rawBlob, 1600, 0.85);

      // Stop camera stream on successful capture
      if (stream) {
        stream.getTracks().forEach((track) => track.stop());
      }

      onCapture(compressedFile);
    } catch (err) {
      console.error("Failed to capture and compress photo:", err);
      setCameraError(`Failed to capture photo: ${err.message}`);
    } finally {
      setCapturing(false);
    }
  }

  return (
    <div className="relative w-full overflow-hidden border-2 border-asphalt bg-asphalt">
      {/* Location Status Badge Overlay */}
      <div className="absolute top-3 left-3 z-20 flex items-center gap-1.5 rounded bg-asphalt/80 backdrop-blur-sm px-2.5 py-1 text-[11px] font-data text-paint border border-paint/20">
        <span
          className={`h-2 w-2 rounded-full ${
            locating
              ? "bg-chevron animate-pulse"
              : position && !position.label
              ? "bg-verdigris"
              : "bg-signal"
          }`}
        />
        {locating ? (
          <span>Acquiring GPS…</span>
        ) : position && !position.label ? (
          <span>
            📍 {position.latitude.toFixed(5)}, {position.longitude.toFixed(5)}
          </span>
        ) : (
          <button
            type="button"
            onClick={onRequestLocation}
            className="underline hover:text-chevron text-left"
          >
            ⚠️ Location untraced (Tap to fix)
          </button>
        )}
      </div>

      {/* Switch Camera Button if multiple lenses available */}
      {hasMultipleCameras && !cameraError && (
        <button
          type="button"
          onClick={toggleCamera}
          className="absolute top-3 right-3 z-20 flex items-center justify-center h-8 w-8 rounded-full bg-asphalt/80 backdrop-blur-sm text-paint border border-paint/20 transition hover:bg-asphalt"
          title="Switch Camera"
        >
          <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2}
              d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"
            />
          </svg>
        </button>
      )}

      {/* Camera Video Viewfinder */}
      {cameraError ? (
        <div className="flex flex-col items-center justify-center p-8 text-center min-h-[320px] bg-asphalt text-paint">
          <svg
            className="h-10 w-10 text-signal mb-3"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2}
              d="M18.364 18.364A9 9 0 005.636 5.636m12.728 12.728A9 9 0 015.636 5.636m12.728 12.728L5.636 5.636"
            />
          </svg>
          <p className="font-display text-sm font-bold uppercase tracking-signage text-signal">
            {cameraError}
          </p>
          <p className="mt-2 text-xs text-slate max-w-xs">
            AskMyCity uses live camera verification to ensure authentic civic reports.
          </p>
          <button
            type="button"
            onClick={() => setFacingMode((prev) => (prev === "environment" ? "user" : "environment"))}
            className="mt-4 btn-ghost border border-paint/30 text-xs px-3 py-1.5"
          >
            Retry Camera Access
          </button>
        </div>
      ) : (
        <div className="relative flex items-center justify-center bg-black min-h-[360px] max-h-[480px]">
          <video
            ref={videoRef}
            autoPlay
            playsInline
            muted
            className="h-full w-full object-cover"
          />

          {/* Viewfinder Target Reticle Overlay */}
          <div className="pointer-events-none absolute inset-8 border border-paint/20">
            <div className="absolute top-0 left-0 h-4 w-4 border-t-2 border-l-2 border-chevron" />
            <div className="absolute top-0 right-0 h-4 w-4 border-t-2 border-r-2 border-chevron" />
            <div className="absolute bottom-0 left-0 h-4 w-4 border-b-2 border-l-2 border-chevron" />
            <div className="absolute bottom-0 right-0 h-4 w-4 border-b-2 border-r-2 border-chevron" />
            <div className="absolute inset-0 flex items-center justify-center">
              <div className="h-3 w-3 border-t border-b border-l border-r border-chevron/50" />
            </div>
          </div>

          {/* Shutter Capture Button */}
          <div className="absolute bottom-4 inset-x-0 flex items-center justify-center z-20">
            <button
              type="button"
              onClick={takePhoto}
              disabled={capturing}
              className="group relative flex h-16 w-16 items-center justify-center rounded-full border-4 border-paint bg-chevron transition hover:scale-105 active:scale-95 shadow-lg"
              title="Capture Photo"
            >
              <span className="h-11 w-11 rounded-full bg-paint transition group-hover:bg-paint/90 flex items-center justify-center">
                {capturing ? (
                  <span className="h-4 w-4 border-2 border-asphalt border-t-transparent rounded-full animate-spin" />
                ) : (
                  <svg className="h-6 w-6 text-asphalt" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      strokeWidth={2}
                      d="M3 9a2 2 0 012-2h.93a2 2 0 001.664-.89l.812-1.22A2 2 0 0110.07 4h3.86a2 2 0 011.664.89l.812 1.22A2 2 0 0018.07 7H19a2 2 0 012 2v9a2 2 0 01-2 2H5a2 2 0 01-2-2V9z"
                    />
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 13a3 3 0 11-6 0 3 3 0 016 0z" />
                  </svg>
                )}
              </span>
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
