import { useState } from "react";
import { postJSON } from "../api";
import { useSession } from "../context/SessionContext";

function clampScore(value) {
  return Math.max(0, Math.min(100, Number(value) || 0));
}

function estimateScoresFromLeetCode(leetcode, fallbackScores) {
  const total = Number(leetcode?.total_solved || 0);
  const easy = Number(leetcode?.easy_solved || 0);
  const medium = Number(leetcode?.medium_solved || 0);
  const hard = Number(leetcode?.hard_solved || 0);
  const ranking = Number(leetcode?.ranking || 0);

  // Heuristic mapping from LeetCode performance to interview skill buckets.
  const dsa = clampScore(Math.round(total * 0.22 + medium * 0.28 + hard * 0.8));
  const csFundamentals = clampScore(Math.round(total * 0.12 + easy * 0.2 + medium * 0.15 + hard * 0.08));
  const rankingSignal = ranking > 0 ? Math.max(0, 70 - ranking / 5000) : 20;
  const systemDesign = clampScore(Math.round(25 + hard * 0.35 + rankingSignal));
  const behavioral = clampScore(Number(fallbackScores?.Behavioral ?? 60));

  return {
    DSA: dsa,
    "System Design": systemDesign,
    Behavioral: behavioral,
    "CS Fundamentals": csFundamentals,
  };
}

export default function SkillGapPage() {
  const { state, setState } = useSession();
  const [readiness, setReadiness] = useState(null);
  const [busy, setBusy] = useState(false);
  const [autoMsg, setAutoMsg] = useState("");
  const [details, setDetails] = useState({
    targetMonths: "3",
    dailyHours: "2",
    strongestArea: "",
    weakestArea: "",
    interviewGoal: "",
  });

  const setScore = (k, v) => setState((s) => ({ ...s, scores: { ...s.scores, [k]: Number(v) } }));
  const setDetail = (k, v) => setDetails((d) => ({ ...d, [k]: v }));

  async function getScoresFromLeetCode() {
    if (!state.leetcodeUsername?.trim()) {
      throw new Error("Add a LeetCode username in Profile page first.");
    }

    const insight = await postJSON("/career-insights", {
      github_username: null,
      leetcode_username: state.leetcodeUsername.trim(),
      atcoder_username: null,
      codeforces_username: null,
      codechef_username: null,
    });

    if (!insight?.leetcode) {
      throw new Error("Could not fetch LeetCode data for this username.");
    }

    return estimateScoresFromLeetCode(insight.leetcode, state.scores);
  }

  async function analyzeWithScores(scores) {
    const data = await postJSON("/skill-gap", {
      company: state.company,
      role: state.role,
      user_scores: scores,
    });
    setState((s) => ({ ...s, scores, gapScores: data.gap_scores || s.gapScores }));
    setReadiness(data.readiness_score);
  }

  return (
    <section className="card stack">
      <h2>2) Skill Gap</h2>
      <div className="row">
        <input type="number" value={state.scores.DSA} onChange={(e) => setScore("DSA", e.target.value)} placeholder="DSA" />
        <input type="number" value={state.scores["System Design"]} onChange={(e) => setScore("System Design", e.target.value)} placeholder="System Design" />
      </div>
      <div className="row">
        <input type="number" value={state.scores.Behavioral} onChange={(e) => setScore("Behavioral", e.target.value)} placeholder="Behavioral" />
        <input type="number" value={state.scores["CS Fundamentals"]} onChange={(e) => setScore("CS Fundamentals", e.target.value)} placeholder="CS Fundamentals" />
      </div>
      <div className="row">
        <input
          type="number"
          min="1"
          value={details.targetMonths}
          onChange={(e) => setDetail("targetMonths", e.target.value)}
          placeholder="Target months to prepare"
        />
        <input
          type="number"
          min="1"
          value={details.dailyHours}
          onChange={(e) => setDetail("dailyHours", e.target.value)}
          placeholder="Daily study hours"
        />
      </div>
      <div className="row">
        <input
          value={details.strongestArea}
          onChange={(e) => setDetail("strongestArea", e.target.value)}
          placeholder="Strongest area"
        />
        <input
          value={details.weakestArea}
          onChange={(e) => setDetail("weakestArea", e.target.value)}
          placeholder="Weakest area"
        />
      </div>
      <input
        value={details.interviewGoal}
        onChange={(e) => setDetail("interviewGoal", e.target.value)}
        placeholder="Interview goal (example: crack SDE-1 in 3 months)"
      />
      <div className="form-actions">
        <button
          type="button"
          className="submit-btn"
          disabled={busy}
          onClick={async () => {
            try {
              setBusy(true);
              setAutoMsg("");
              await analyzeWithScores(state.scores);
            } catch (err) {
              setAutoMsg(err?.message || "Failed to analyze skill gap.");
            } finally {
              setBusy(false);
            }
          }}
        >
          {busy ? "Analyzing..." : "Analyze"}
        </button>
        <button
          type="button"
          className="submit-btn"
          disabled={busy || !state.leetcodeUsername?.trim()}
          onClick={async () => {
            try {
              setBusy(true);
              setAutoMsg("Fetching LeetCode data and calculating scores...");
              const derivedScores = await getScoresFromLeetCode();
              await analyzeWithScores(derivedScores);
              setAutoMsg("Skill gap generated using LeetCode data.");
            } catch (err) {
              setAutoMsg(err?.message || "Failed to generate skill gap from LeetCode.");
            } finally {
              setBusy(false);
            }
          }}
        >
          {busy ? "Working..." : "Use LeetCode Data"}
        </button>
      </div>
      {!state.leetcodeUsername?.trim() && (
        <div className="submit-hint">Add LeetCode username in Profile page to enable auto skill-gap generation.</div>
      )}
      {autoMsg && <div className="output">{autoMsg}</div>}
      <div>Readiness: {readiness ?? "--"}%</div>
      <div className="stack">
        <div>DSA: {state.gapScores.DSA ?? "--"}</div>
        <div>System Design: {state.gapScores["System Design"] ?? "--"}</div>
        <div>Behavioral: {state.gapScores.Behavioral ?? "--"}</div>
        <div>CS Fundamentals (details): {state.gapScores["CS Fundamentals"] ?? "--"}</div>
      </div>
      <div className="stack">
        <h3>User Details</h3>
        <div>Preparation Timeline: {details.targetMonths || "--"} month(s)</div>
        <div>Daily Capacity: {details.dailyHours || "--"} hour(s)</div>
        <div>Strongest Area: {details.strongestArea || "--"}</div>
        <div>Weakest Area: {details.weakestArea || "--"}</div>
        <div>Interview Goal: {details.interviewGoal || "--"}</div>
      </div>
    </section>
  );
}
