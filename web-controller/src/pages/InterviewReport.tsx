import { useEffect, useState } from "react";
import { useSearchParams, useNavigate } from "react-router-dom";
import Navbar from "../components/Navbar";
import * as api from "../services/interviewService";
import "./InterviewReport.css";

/* eslint-disable @typescript-eslint/no-explicit-any */

export default function InterviewReport() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const [report, setReport] = useState<any>(null);
  const [speakingReport, setSpeakingReport] = useState<any>(null);
  const [speakingStatus, setSpeakingStatus] = useState<string>("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    (async () => {
      const sessionId = params.get("session_id") || "";
      // Try fetching from backend first; fall back to localStorage
      try {
        if (sessionId) {
          const finalResults = await api.getFinalResults(sessionId);
          setReport(finalResults?.interview_report || null);
          setSpeakingReport(finalResults?.speaking_report || null);
          setSpeakingStatus(finalResults?.speaking_status || "");
          setLoading(false);
          return;
        }
      } catch { /* fall through */ }

      const saved = localStorage.getItem("latestInterviewReport");
      if (saved) {
        try { setReport(JSON.parse(saved)); } catch { /* ignore */ }
      }
      const savedSpeaking = localStorage.getItem("latestSpeakingReport");
      if (savedSpeaking) {
        try { setSpeakingReport(JSON.parse(savedSpeaking)); } catch { /* ignore */ }
      }
      setLoading(false);
    })();
  }, [params]);

  if (loading) {
    return (
      <div className="ir-page">
        <Navbar />
        <main className="ir-main"><p className="ir-loading">Loading report…</p></main>
      </div>
    );
  }

  if (!report) {
    return (
      <div className="ir-page">
        <Navbar />
        <main className="ir-main">
          <p className="ir-loading">No report found.</p>
          <button className="ir-btn" onClick={() => navigate("/interview")}>Back to Interview</button>
        </main>
      </div>
    );
  }

  const ats = report["ATS Score"] ?? "-";
  const techScore = report["Technical Knowledge Score"] ?? "-";
  const commScore = report["Communication Score"] ?? "-";
  const confidence = report["Confidence Level"] ?? "-";
  const readiness = report["Overall Readiness"] ?? "-";
  const domain = report["Detected Domain"] ?? "-";
  const matchedKw: string[] = report["Matched Keywords"] || [];
  const missingKw: string[] = report["Missing Keywords"] || [];
  const strengths: string[] = report["Strengths"] || [];
  const weakAreas: string[] = report["Weak Areas"] || [];
  const recommendations: string[] = report["Recommended Learning Topics"] || [];
  const psychometric = report["Psychometric Traits"] || {};
  const stageBreakdown: Record<string, any[]> = report["Detailed Interview Rounds"] || {};
  const summary = report["Interview Summary"] || {};

  const speakingOverall = speakingReport?.overall;
  const speakingEye = speakingReport?.eye_contact;
  const speakingFiller = speakingReport?.filler_words;
  const speakingPace = speakingReport?.speaking_pace;
  const speakingTranscript = speakingReport?.Transcript;

  const durationMin = summary["Interview Duration Minutes"] ?? 0;
  const totalQuestions = summary["Total Questions Answered"] ?? 0;

  return (
    <div className="ir-page">
      <Navbar />
      <main className="ir-main">
        <h1 className="ir-title">Interview Report</h1>

        {/* ── Top scores ── */}
        <div className="ir-scores-grid">
          <div className="ir-score-card">
            <span className="ir-score-label">ATS Score</span>
            <span className="ir-score-value">{ats}%</span>
          </div>
          <div className="ir-score-card">
            <span className="ir-score-label">Technical</span>
            <span className="ir-score-value">{techScore}/10</span>
          </div>
          <div className="ir-score-card">
            <span className="ir-score-label">Communication</span>
            <span className="ir-score-value">{commScore}/10</span>
          </div>
          <div className="ir-score-card">
            <span className="ir-score-label">Confidence</span>
            <span className="ir-score-value">{confidence}</span>
          </div>
          <div className="ir-score-card">
            <span className="ir-score-label">Readiness</span>
            <span className="ir-score-value">{readiness}</span>
          </div>
          <div className="ir-score-card">
            <span className="ir-score-label">Domain</span>
            <span className="ir-score-value ir-score-sm">{domain}</span>
          </div>
          {speakingOverall && (
            <div className="ir-score-card">
              <span className="ir-score-label">Speaking Score</span>
              <span className="ir-score-value">{speakingOverall.score}/100</span>
            </div>
          )}
        </div>

        {/* ── Speaking Evaluator Results ── */}
        {(speakingReport || speakingStatus) && (
          <div className="ir-card">
            <h3 className="ir-card-title">Speaking Evaluator</h3>
            {speakingReport ? (
              <>
                {speakingOverall && (
                  <p className="ir-qa-detail"><strong>Overall:</strong> {speakingOverall.score}/100 — {speakingOverall.summary}</p>
                )}
                {speakingEye && (
                  <p className="ir-qa-detail"><strong>Eye Contact:</strong> {speakingEye.percent}% ({speakingEye.grade} - {speakingEye.label})</p>
                )}
                {speakingFiller && (
                  <p className="ir-qa-detail"><strong>Filler Words:</strong> {speakingFiller.count} ({speakingFiller.rate_per_min}/min, {speakingFiller.grade} - {speakingFiller.label})</p>
                )}
                {speakingPace && (
                  <p className="ir-qa-detail"><strong>Speaking Pace:</strong> {speakingPace.wpm} WPM ({speakingPace.grade} - {speakingPace.label})</p>
                )}
                {speakingTranscript && (
                  <div className="ir-qa-block">
                    <p className="ir-qa-q"><strong>Transcript</strong></p>
                    <p className="ir-qa-a">{speakingTranscript}</p>
                  </div>
                )}
              </>
            ) : (
              <p className="ir-empty">
                Speaking evaluator result unavailable ({speakingStatus || "not available"}).
              </p>
            )}
          </div>
        )}

        {/* ── Summary strip ── */}
        <div className="ir-summary-strip">
          <span>{totalQuestions} questions answered</span>
          <span>Duration: {durationMin} min</span>
        </div>

        {/* ── Keywords ── */}
        <div className="ir-two-col">
          <div className="ir-card">
            <h3 className="ir-card-title">Matched Keywords</h3>
            <div className="ir-tags">
              {matchedKw.length > 0
                ? matchedKw.map((k) => <span key={k} className="ir-tag ir-tag-match">{k}</span>)
                : <span className="ir-empty">None</span>}
            </div>
          </div>
          <div className="ir-card">
            <h3 className="ir-card-title">Missing Keywords</h3>
            <div className="ir-tags">
              {missingKw.length > 0
                ? missingKw.map((k) => <span key={k} className="ir-tag ir-tag-miss">{k}</span>)
                : <span className="ir-empty">None</span>}
            </div>
          </div>
        </div>

        {/* ── Strengths / Weak Areas / Recommendations ── */}
        <div className="ir-three-col">
          <div className="ir-card">
            <h3 className="ir-card-title">Strengths</h3>
            <ul className="ir-list">{strengths.map((s) => <li key={s}>{s}</li>)}</ul>
            {strengths.length === 0 && <span className="ir-empty">—</span>}
          </div>
          <div className="ir-card">
            <h3 className="ir-card-title">Weak Areas</h3>
            <ul className="ir-list">{weakAreas.map((s) => <li key={s}>{s}</li>)}</ul>
            {weakAreas.length === 0 && <span className="ir-empty">—</span>}
          </div>
          <div className="ir-card">
            <h3 className="ir-card-title">Recommendations</h3>
            <ul className="ir-list">{recommendations.map((s) => <li key={s}>{s}</li>)}</ul>
            {recommendations.length === 0 && <span className="ir-empty">—</span>}
          </div>
        </div>

        {/* ── Psychometric Traits ── */}
        {Object.keys(psychometric).length > 0 && (
          <div className="ir-card">
            <h3 className="ir-card-title">Psychometric Traits</h3>
            <div className="ir-trait-grid">
              {Object.entries(psychometric).map(([trait, value]) => (
                <div key={trait} className="ir-trait">
                  <span className="ir-trait-label">{trait}</span>
                  <span className="ir-trait-value">{String(value)}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* ── Stage Breakdown ── */}
        {Object.entries(stageBreakdown).map(([stage, items]) =>
          (items as any[]).length > 0 ? (
            <div key={stage} className="ir-card">
              <h3 className="ir-card-title">{stage}</h3>
              {(items as any[]).map((item: any, idx: number) => (
                <div key={idx} className="ir-qa-block">
                  <p className="ir-qa-q"><strong>Q:</strong> {item.question}</p>
                  <p className="ir-qa-a"><strong>A:</strong> {item.answer_excerpt}</p>
                  <div className="ir-qa-scores">
                    <span>Tech: {item.technical_score}/10</span>
                    <span>Clarity: {item.clarity_score}/10</span>
                  </div>
                  {item.strengths?.length > 0 && (
                    <div className="ir-qa-detail">
                      <span className="ir-qa-detail-label">Strengths:</span> {item.strengths.join(", ")}
                    </div>
                  )}
                  {item.missing_concepts?.length > 0 && (
                    <div className="ir-qa-detail">
                      <span className="ir-qa-detail-label">Gaps:</span> {item.missing_concepts.join(", ")}
                    </div>
                  )}
                </div>
              ))}
            </div>
          ) : null
        )}

        {/* ── Actions ── */}
        <div className="ir-actions">
          <button className="ir-btn" onClick={() => navigate("/interview")}>
            New Interview
          </button>
          <button className="ir-btn ir-btn-ghost" onClick={() => navigate("/dashboard")}>
            Dashboard
          </button>
        </div>
      </main>
    </div>
  );
}
