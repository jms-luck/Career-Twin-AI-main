import { useRef, useState, useEffect, useCallback } from "react";

interface NormalizedLandmark {
  x: number;
  y: number;
  z: number;
}

interface FaceLandmarkerResult {
  faceLandmarks: NormalizedLandmark[][];
}

interface FaceLandmarkerInstance {
  detectForVideo: (
    video: HTMLVideoElement,
    timestamp: number
  ) => FaceLandmarkerResult;
  close: () => void;
}

// Same landmark indices as the backend eye_contact.py
const LEFT_EYE_IDX = 33;
const RIGHT_EYE_IDX = 263;
const NOSE_TIP_IDX = 1;

// How many consecutive "not looking" frames before showing alert
const DISTRACTION_THRESHOLD_MS = 3000; // 3 seconds of looking away
const COOLDOWN_MS = 10000; // 10s cooldown between toasts

export interface EyeDetectionState {
  cameraReady: boolean;
  isLooking: boolean;
  showToast: boolean;
  dismissToast: () => void;
  videoRef: React.RefObject<HTMLVideoElement | null>;
}

export function useEyeDetection(enabled: boolean): EyeDetectionState {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const landmarkerRef = useRef<FaceLandmarkerInstance | null>(null);
  const animFrameRef = useRef<number>(0);

  const [cameraReady, setCameraReady] = useState(false);
  const [isLooking, setIsLooking] = useState(true);
  const [showToast, setShowToast] = useState(false);

  // Timing refs (not state — avoid re-renders every frame)
  const distractedSinceRef = useRef<number | null>(null);
  const lastToastRef = useRef<number>(0);

  const dismissToast = useCallback(() => setShowToast(false), []);

  // ── Init camera + landmarker ────────────────────────────────────────────
  useEffect(() => {
    if (!enabled) return;

    let cancelled = false;

    async function init() {
      try {
        const vision = await import("@mediapipe/tasks-vision");

        // 1. Get camera
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { width: 320, height: 240, facingMode: "user" },
          audio: false,
        });
        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        streamRef.current = stream;

        const vid = videoRef.current;
        if (vid) {
          vid.srcObject = stream;
          await vid.play();
        }
        setCameraReady(true);

        // 2. Load MediaPipe FaceLandmarker
        const filesetResolver = await vision.FilesetResolver.forVisionTasks(
          "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.17/wasm"
        );
        if (cancelled) return;

        const landmarker = await vision.FaceLandmarker.createFromOptions(
          filesetResolver,
          {
            baseOptions: {
              modelAssetPath:
                "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task",
              delegate: "GPU",
            },
            runningMode: "VIDEO",
            numFaces: 1,
          }
        );
        if (cancelled) {
          landmarker.close();
          return;
        }
        landmarkerRef.current = landmarker;

        // 3. Start detection loop
        startDetectionLoop();
      } catch (err) {
        console.warn("[EyeDetection] Init failed:", err);
      }
    }

    function startDetectionLoop() {
      const vid = videoRef.current;
      const landmarker = landmarkerRef.current;
      if (!vid || !landmarker) return;

      let lastTime = -1;

      function detect() {
        if (cancelled) return;
        animFrameRef.current = requestAnimationFrame(detect);

        if (vid!.readyState < 2) return; // not ready yet
        const now = performance.now();
        if (now === lastTime) return;
        lastTime = now;

        try {
          const result = landmarker!.detectForVideo(vid!, now);
          if (result.faceLandmarks && result.faceLandmarks.length > 0) {
            const lm = result.faceLandmarks[0];
            const leftEyeX = lm[LEFT_EYE_IDX].x;
            const rightEyeX = lm[RIGHT_EYE_IDX].x;
            const noseTipX = lm[NOSE_TIP_IDX].x;

            // Same logic as backend: nose tip should be between the eyes
            const looking = leftEyeX < noseTipX && noseTipX < rightEyeX;
            setIsLooking(looking);

            if (!looking) {
              if (!distractedSinceRef.current) {
                distractedSinceRef.current = Date.now();
              } else {
                const elapsed = Date.now() - distractedSinceRef.current;
                const sinceLast = Date.now() - lastToastRef.current;
                if (elapsed >= DISTRACTION_THRESHOLD_MS && sinceLast >= COOLDOWN_MS) {
                  setShowToast(true);
                  lastToastRef.current = Date.now();
                  // Auto-dismiss after 5s
                  setTimeout(() => setShowToast(false), 5000);
                }
              }
            } else {
              distractedSinceRef.current = null;
            }
          } else {
            // No face detected — treat as distracted
            setIsLooking(false);
            if (!distractedSinceRef.current) {
              distractedSinceRef.current = Date.now();
            } else {
              const elapsed = Date.now() - distractedSinceRef.current;
              const sinceLast = Date.now() - lastToastRef.current;
              if (elapsed >= DISTRACTION_THRESHOLD_MS && sinceLast >= COOLDOWN_MS) {
                setShowToast(true);
                lastToastRef.current = Date.now();
                setTimeout(() => setShowToast(false), 5000);
              }
            }
          }
        } catch {
          // detection error — skip frame
        }
      }

      detect();
    }

    init();

    return () => {
      cancelled = true;
      if (animFrameRef.current) cancelAnimationFrame(animFrameRef.current);
      if (landmarkerRef.current) {
        landmarkerRef.current.close();
        landmarkerRef.current = null;
      }
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop());
        streamRef.current = null;
      }
      setCameraReady(false);
    };
  }, [enabled]);

  return { cameraReady, isLooking, showToast, dismissToast, videoRef };
}
