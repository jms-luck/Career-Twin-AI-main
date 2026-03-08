import { useRef, useState, useEffect, useCallback } from "react";
import Navbar from "../components/Navbar";
import "./SpeakingEvaluator.css";

/* eslint-disable @typescript-eslint/no-explicit-any */

// ── Grade helpers ─────────────────────────────────────────────────────────────
const GRADE_COLOR: Record<string, string> = { A: "#4ade80", B: "#facc15", C: "#fb923c", D: "#f87171" };
const GRADE_ICON: Record<string, string> = { A: "\u2714", B: "\u2714", C: "\u26A0", D: "\u2716" };

// ═══════════════════════════════════════════════════════════════════════════════
type Step = "record" | "analyze" | "report";

interface MetricDetail {
  grade: string;
  label: string;
  tips: string[];
  [key: string]: any;
}

interface Report {
  "Eye Contact": string;
  "Filler Words": number;
  WPM: number;
  Transcript: string;
  overall?: { score: number; summary: string };
  eye_contact?: MetricDetail & { percent: number };
  filler_words?: MetricDetail & { count: number; rate_per_min: number; detail: Record<string, number> };
  speaking_pace?: MetricDetail & { wpm: number; duration_sec: number };
}

export default function SpeakingEvaluator() {
  const videoRef = useRef<HTMLVideoElement>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const streamRef = useRef<MediaStream | null>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const [step, setStep] = useState<Step>("record");
  const [cameraLoading, setCameraLoading] = useState(true);
  const [permissionDenied, setPermissionDenied] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [recordingTime, setRecordingTime] = useState(0);
  const [countdown, setCountdown] = useState(0);

  const [videoBlob, setVideoBlob] = useState<Blob | null>(null);
  const [processing, setProcessing] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<Report | null>(null);

  // Accordion open state
  const [openSections, setOpenSections] = useState<Record<string, boolean>>({});

  const toggleSection = (key: string) =>
    setOpenSections((prev) => ({ ...prev, [key]: !prev[key] }));

  // ── Stop camera helper ──────────────────────────────────────────────────────
  const stopCamera = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
  }, []);

  // ── Initialize camera on mount ──────────────────────────────────────────────
  useEffect(() => {
    let cancelled = false;

    (async () => {
      setCameraLoading(true);
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
        if (cancelled) { stream.getTracks().forEach((t) => t.stop()); return; }
        streamRef.current = stream;
        setPermissionDenied(false);
      } catch {
        if (!cancelled) setPermissionDenied(true);
      } finally {
        if (!cancelled) setCameraLoading(false);
      }
    })();

    return () => {
      cancelled = true;
      stopCamera();
    };
  }, [stopCamera]);

  // ── Attach stream to video element whenever both exist ──────────────────────
  useEffect(() => {
    if (step === "record" && !cameraLoading && videoRef.current && streamRef.current) {
      videoRef.current.srcObject = streamRef.current;
    }
  }, [step, cameraLoading]);

  // ── Recording timer ─────────────────────────────────────────────────────────
  useEffect(() => {
    if (isRecording) {
      timerRef.current = setInterval(() => setRecordingTime((t) => t + 1), 1000);
    } else if (timerRef.current) {
      clearInterval(timerRef.current);
    }
    return () => { if (timerRef.current) clearInterval(timerRef.current); };
  }, [isRecording]);

  // ── Countdown handler ──────────────────────────────────────────────────────
  useEffect(() => {
    if (countdown <= 0) return;
    const id = setTimeout(() => {
      if (countdown === 1) {
        setCountdown(0);
        beginRecording();
      } else {
        setCountdown((c) => c - 1);
      }
    }, 1000);
    return () => clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [countdown]);

  const formatTime = (s: number) => {
    const m = Math.floor(s / 60).toString().padStart(2, "0");
    const sec = (s % 60).toString().padStart(2, "0");
    return `${m}:${sec}`;
  };

  // ── Recording logic ─────────────────────────────────────────────────────────
  const beginRecording = useCallback(() => {
    const stream = streamRef.current;
    if (!stream) return;

    chunksRef.current = [];
    const recorder = new MediaRecorder(stream, { mimeType: "video/webm" });
    recorder.ondataavailable = (e) => { if (e.data.size > 0) chunksRef.current.push(e.data); };
    recorder.onstop = () => {
      const blob = new Blob(chunksRef.current, { type: "video/webm" });
      setVideoBlob(blob);
      setStep("analyze");
    };
    mediaRecorderRef.current = recorder;
    setRecordingTime(0);
    recorder.start();
    setIsRecording(true);
  }, []);

  const startRecording = () => { setCountdown(3); };

  const stopRecording = () => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
    }
    setIsRecording(false);
  };

  // ── Upload & analyze ────────────────────────────────────────────────────────
  const analyzeRecording = useCallback(async () => {
    if (!videoBlob) return;
    setProcessing(true);
    setError(null);
    setUploadProgress(0);

    try {
      const fd = new FormData();
      fd.append("video", videoBlob, "recording.webm");
      fd.append("audio", videoBlob, "audio.webm");

      const xhr = new XMLHttpRequest();
      const result = await new Promise<Report>((resolve, reject) => {
        xhr.upload.onprogress = (e) => {
          if (e.lengthComputable) setUploadProgress(Math.round((e.loaded / e.total) * 100));
        };
        xhr.onload = () => {
          if (xhr.status >= 200 && xhr.status < 300) {
            const data = JSON.parse(xhr.responseText);
            resolve(data.report);
          } else {
            reject(new Error(`Server returned ${xhr.status}`));
          }
        };
        xhr.onerror = () => reject(new Error("Network error"));
        xhr.open("POST", "/speaking-evaluator/upload");
        xhr.send(fd);
      });

      // Stop camera after successful analysis
      stopCamera();

      setReport(result);
      setOpenSections({ eye: true, filler: true, pace: true });
      setStep("report");
    } catch (err: any) {
      setError(err.message || "Analysis failed. Please try again.");
    } finally {
      setProcessing(false);
    }
  }, [videoBlob, stopCamera]);

  // ── Reset ───────────────────────────────────────────────────────────────────
  const resetAll = useCallback(async () => {
    setVideoBlob(null);
    setReport(null);
    setError(null);
    setUploadProgress(0);
    setIsRecording(false);
    setRecordingTime(0);
    setOpenSections({});

    stopCamera();

    setCameraLoading(true);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
      streamRef.current = stream;
      setPermissionDenied(false);
      setStep("record");
      requestAnimationFrame(() => {
        if (videoRef.current) videoRef.current.srcObject = stream;
        setCameraLoading(false);
      });
    } catch {
      setPermissionDenied(true);
      setCameraLoading(false);
      setStep("record");
    }
  }, [stopCamera]);

  // ── Download report as text ─────────────────────────────────────────────────
  const downloadReport = useCallback(() => {
    if (!report) return;
    const eye = report.eye_contact;
    const filler = report.filler_words;
    const pace = report.speaking_pace;
    const overall = report.overall;

    const lines: string[] = [
      "═══════════════════════════════════════════",
      "        SPEAKING EVALUATOR REPORT          ",
      "═══════════════════════════════════════════",
      "",
    ];

    if (overall) {
      lines.push(`Overall Score: ${overall.score}/100`, overall.summary, "");
    }

    lines.push("── Eye Contact ──────────────────────────");
    if (eye) {
      lines.push(`  Score: ${eye.percent}%  |  Grade: ${eye.grade} (${eye.label})`);
      eye.tips.forEach((t) => lines.push(`  • ${t}`));
    } else {
      lines.push(`  ${report["Eye Contact"]}`);
    }
    lines.push("");

    lines.push("── Filler Words ─────────────────────────");
    if (filler) {
      lines.push(`  Count: ${filler.count}  |  Rate: ${filler.rate_per_min}/min  |  Grade: ${filler.grade} (${filler.label})`);
      if (filler.detail && Object.keys(filler.detail).length > 0) {
        lines.push(`  Breakdown: ${Object.entries(filler.detail).map(([w, c]) => `"${w}" x${c}`).join(", ")}`);
      }
      filler.tips.forEach((t) => lines.push(`  • ${t}`));
    } else {
      lines.push(`  ${report["Filler Words"]}`);
    }
    lines.push("");

    lines.push("── Speaking Pace ────────────────────────");
    if (pace) {
      lines.push(`  WPM: ${pace.wpm}  |  Duration: ${pace.duration_sec}s  |  Grade: ${pace.grade} (${pace.label})`);
      pace.tips.forEach((t) => lines.push(`  • ${t}`));
    } else {
      lines.push(`  ${report.WPM} WPM`);
    }
    lines.push("");

    lines.push("── Transcript ──────────────────────────");
    lines.push(report.Transcript || "(No transcript available)");

    const blob = new Blob([lines.join("\n")], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "speaking-evaluator-report.txt";
    a.click();
    URL.revokeObjectURL(url);
  }, [report]);

  // ═══════════════════════════════════════════════════════════════════════════
  const eye = report?.eye_contact;
  const filler = report?.filler_words;
  const pace = report?.speaking_pace;
  const overall = report?.overall;

  return (
    <div className="se-page">
      <Navbar />
      <main className="se-main">
        <h1 className="se-title">Speaking Evaluator</h1>

        {/* Step indicator */}
        <div className="se-steps">
          {(["record", "analyze", "report"] as Step[]).map((s, i) => (
            <div
              key={s}
              className={`se-step ${
                step === s ? "active" : (["record", "analyze", "report"].indexOf(step) > i ? "done" : "")
              }`}
            >
              <span className="se-step-num">{i + 1}</span>
              {s === "record" ? "Record" : s === "analyze" ? "Analyze" : "Report"}
            </div>
          ))}
        </div>

        {/* ── STEP 1: Record ─────────────────────────────────────────────── */}
        {step === "record" && (
          <div className="se-card">
            {cameraLoading && (
              <div className="se-camera-loading">
                <div className="se-spinner" />
                <span>Initializing camera…</span>
              </div>
            )}

            {permissionDenied && (
              <div className="se-permission-error">
                <p>Camera access denied. Please allow camera &amp; mic access and reload.</p>
                <button className="se-btn se-btn-primary" onClick={() => window.location.reload()}>
                  Try Again
                </button>
              </div>
            )}

            {!cameraLoading && !permissionDenied && (
              <>
                <div className="se-video-wrap">
                  <video ref={videoRef} autoPlay playsInline muted />
                  {countdown > 0 && <div className="se-countdown">{countdown}</div>}
                  {isRecording && (
                    <div className="se-rec-badge">
                      <span className="se-rec-dot" />
                      {formatTime(recordingTime)}
                    </div>
                  )}
                </div>

                <div className="se-actions">
                  {!isRecording ? (
                    <button
                      className="se-btn se-btn-primary"
                      onClick={startRecording}
                      disabled={countdown > 0}
                    >
                      Start Recording
                    </button>
                  ) : (
                    <button className="se-btn se-btn-danger" onClick={stopRecording}>
                      Stop Recording
                    </button>
                  )}
                </div>
              </>
            )}
          </div>
        )}

        {/* ── STEP 2: Analyze ────────────────────────────────────────────── */}
        {step === "analyze" && (
          <div className="se-card">
            {videoBlob && (
              <div className="se-preview">
                <h3>Recording Preview</h3>
                <video src={URL.createObjectURL(videoBlob)} controls />
              </div>
            )}

            {error && <div className="se-error">{error}</div>}

            <div className="se-actions">
              <button className="se-btn se-btn-secondary" onClick={resetAll} disabled={processing}>
                Re-record
              </button>
              <button
                className="se-btn se-btn-primary"
                onClick={analyzeRecording}
                disabled={processing || !videoBlob}
              >
                {processing ? "Analyzing…" : "Analyze My Speech"}
              </button>
            </div>

            {processing && (
              <div className="se-progress-bar">
                <div className="se-progress-track">
                  <div className="se-progress-fill" style={{ width: `${Math.max(uploadProgress, 5)}%` }} />
                </div>
                <div className="se-progress-label">
                  {uploadProgress < 100 ? `${uploadProgress}% uploaded` : "Processing…"}
                </div>
              </div>
            )}
          </div>
        )}

        {/* ── STEP 3: Report ─────────────────────────────────────────────── */}
        {step === "report" && report && (
          <div className="se-card">
            {/* Overall score */}
            {overall && (
              <div className="se-overall">
                <div className="se-overall-score">{overall.score}</div>
                <div className="se-overall-label">/ 100</div>
                <p className="se-overall-summary">{overall.summary}</p>
              </div>
            )}

            {/* Metric summary cards */}
            <div className="se-metrics">
              {eye && (
                <div className="se-metric-card" style={{ borderColor: GRADE_COLOR[eye.grade] }}>
                  <div className="se-metric-title">
                    Eye Contact
                    <span className="se-grade" style={{ color: GRADE_COLOR[eye.grade] }}>{eye.grade}</span>
                  </div>
                  <div className="se-metric-value">{eye.percent}%</div>
                  <div className="se-metric-label" style={{ color: GRADE_COLOR[eye.grade] }}>
                    {GRADE_ICON[eye.grade]} {eye.label}
                  </div>
                </div>
              )}
              {filler && (
                <div className="se-metric-card" style={{ borderColor: GRADE_COLOR[filler.grade] }}>
                  <div className="se-metric-title">
                    Filler Words
                    <span className="se-grade" style={{ color: GRADE_COLOR[filler.grade] }}>{filler.grade}</span>
                  </div>
                  <div className="se-metric-value">{filler.count}</div>
                  <div className="se-metric-label" style={{ color: GRADE_COLOR[filler.grade] }}>
                    {GRADE_ICON[filler.grade]} {filler.rate_per_min}/min
                  </div>
                </div>
              )}
              {pace && (
                <div className="se-metric-card" style={{ borderColor: GRADE_COLOR[pace.grade] }}>
                  <div className="se-metric-title">
                    Speaking Pace
                    <span className="se-grade" style={{ color: GRADE_COLOR[pace.grade] }}>{pace.grade}</span>
                  </div>
                  <div className="se-metric-value">{pace.wpm} <small>WPM</small></div>
                  <div className="se-metric-label" style={{ color: GRADE_COLOR[pace.grade] }}>
                    {GRADE_ICON[pace.grade]} {pace.label}
                  </div>
                </div>
              )}
            </div>

            {/* Accordion – Areas of Improvement */}
            <div className="se-accordions">
              <h3 className="se-section-title">Areas of Improvement</h3>

              {/* Eye Contact accordion */}
              {eye && (
                <div className="se-accordion">
                  <button
                    className={`se-accordion-header ${openSections.eye ? "open" : ""}`}
                    onClick={() => toggleSection("eye")}
                  >
                    <span className="se-accordion-icon" style={{ color: GRADE_COLOR[eye.grade] }}>
                      {GRADE_ICON[eye.grade]}
                    </span>
                    <span>Eye Contact — {eye.label}</span>
                    <span className="se-chevron">{openSections.eye ? "\u25B2" : "\u25BC"}</span>
                  </button>
                  {openSections.eye && (
                    <div className="se-accordion-body">
                      {eye.tips.map((tip, i) => (
                        <div key={i} className="se-tip">{tip}</div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {/* Filler Words accordion */}
              {filler && (
                <div className="se-accordion">
                  <button
                    className={`se-accordion-header ${openSections.filler ? "open" : ""}`}
                    onClick={() => toggleSection("filler")}
                  >
                    <span className="se-accordion-icon" style={{ color: GRADE_COLOR[filler.grade] }}>
                      {GRADE_ICON[filler.grade]}
                    </span>
                    <span>Filler Words — {filler.label}</span>
                    <span className="se-chevron">{openSections.filler ? "\u25B2" : "\u25BC"}</span>
                  </button>
                  {openSections.filler && (
                    <div className="se-accordion-body">
                      {filler.detail && Object.keys(filler.detail).length > 0 && (
                        <div className="se-filler-detail">
                          {Object.entries(filler.detail).map(([word, count]) => (
                            <span key={word} className="se-filler-tag">"{word}" &times;{count}</span>
                          ))}
                        </div>
                      )}
                      {filler.tips.map((tip, i) => (
                        <div key={i} className="se-tip">{tip}</div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {/* Speaking Pace accordion */}
              {pace && (
                <div className="se-accordion">
                  <button
                    className={`se-accordion-header ${openSections.pace ? "open" : ""}`}
                    onClick={() => toggleSection("pace")}
                  >
                    <span className="se-accordion-icon" style={{ color: GRADE_COLOR[pace.grade] }}>
                      {GRADE_ICON[pace.grade]}
                    </span>
                    <span>Speaking Pace — {pace.label}</span>
                    <span className="se-chevron">{openSections.pace ? "\u25B2" : "\u25BC"}</span>
                  </button>
                  {openSections.pace && (
                    <div className="se-accordion-body">
                      <div className="se-pace-meta">
                        Duration: {pace.duration_sec}s
                      </div>
                      {pace.tips.map((tip, i) => (
                        <div key={i} className="se-tip">{tip}</div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Transcript */}
            <div className="se-transcript">
              <h3>Speech Transcript</h3>
              <div className="se-transcript-text">
                {report.Transcript || "No transcript available."}
              </div>
            </div>

            {/* Actions */}
            <div className="se-actions">
              <button className="se-btn se-btn-secondary" onClick={downloadReport}>
                Download Report
              </button>
              <button className="se-btn se-btn-primary" onClick={resetAll}>
                Try Again
              </button>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
