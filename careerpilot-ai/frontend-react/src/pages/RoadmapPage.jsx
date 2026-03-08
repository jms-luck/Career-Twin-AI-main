import { useState } from "react";
import { postJSON } from "../api";
import { useSession } from "../context/SessionContext";

export default function RoadmapPage() {
  const { state } = useSession();
  const [roadmap, setRoadmap] = useState([]);
  const [meta, setMeta] = useState({ roadmapSaved: false, todosCreated: 0 });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  return (
    <section className="card stack roadmap-panel">
      <div className="roadmap-header">
        <div>
          <h2>2) Dynamic Roadmap Generator</h2>
          <p className="roadmap-subtitle">Generate a personalized week-by-week plan and auto-create todos in your calendar.</p>
        </div>
        <button
          className="roadmap-generate-btn"
          disabled={busy}
          onClick={async () => {
            try {
              setBusy(true);
              setError("");
              const data = await postJSON("/generate-roadmap", {
                user_id: state.userId,
                company: state.company,
                role: state.role,
                skills: state.scores,
                weeks: 6,
              });
              setRoadmap(data.roadmap || []);
              setMeta({ roadmapSaved: !!data.roadmap_saved, todosCreated: Number(data.todos_created || 0) });
            } catch (err) {
              setError(err?.message || "Failed to generate roadmap.");
            } finally {
              setBusy(false);
            }
          }}
        >
          {busy ? "Generating..." : "Generate Roadmap"}
        </button>
      </div>

      {error && <div className="output">{error}</div>}

      {roadmap.length > 0 && (
        <div className="roadmap-meta-bar">
          <span className="chip">Roadmap Saved: {meta.roadmapSaved ? "Yes" : "No"}</span>
          <span className="chip">Todos Created: {meta.todosCreated}</span>
          <span className="chip">User: {state.userId || "demo-user"}</span>
        </div>
      )}

      <div className="roadmap-timeline">
        {roadmap.map((week) => (
          <article className="roadmap-week-card" key={week.week}>
            <div className="roadmap-week-badge">Week {week.week}</div>
            <h3>{(week.goals || ["Roadmap milestone"])[0]}</h3>
            <p className="roadmap-week-target">LeetCode Target: {week.leetcode_target}</p>
            <ul>
              {(week.daily_tasks || []).map((task, idx) => (
                <li key={`${week.week}-${idx}`}>{task}</li>
              ))}
            </ul>
          </article>
        ))}
      </div>

      {!busy && roadmap.length === 0 && (
        <div className="roadmap-empty">No roadmap yet. Click "Generate Roadmap" to build your personalized plan.</div>
      )}
    </section>
  );
}
