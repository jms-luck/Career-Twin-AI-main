import { useState } from "react";
import { postJSON } from "../api";
import { useSession } from "../context/SessionContext";

export default function ProgressPage() {
  const { state } = useSession();
  const [form, setForm] = useState({ date: new Date().toISOString().split("T")[0], tasks_completed: 3, tasks_planned: 5, accuracy: 70, study_hours: 4, mock_interview_score: 68 });
  const [msg, setMsg] = useState("");

  return (
    <section className="card stack">
      <h2>5) Progress</h2>
      <div className="row3">
        <input type="date" value={form.date} onChange={(e) => setForm((f) => ({ ...f, date: e.target.value }))} />
        <input type="number" value={form.tasks_completed} onChange={(e) => setForm((f) => ({ ...f, tasks_completed: Number(e.target.value) }))} placeholder="Completed" />
        <input type="number" value={form.tasks_planned} onChange={(e) => setForm((f) => ({ ...f, tasks_planned: Number(e.target.value) }))} placeholder="Planned" />
      </div>
      <div className="row3">
        <input type="number" value={form.accuracy} onChange={(e) => setForm((f) => ({ ...f, accuracy: Number(e.target.value) }))} placeholder="Accuracy" />
        <input type="number" value={form.study_hours} onChange={(e) => setForm((f) => ({ ...f, study_hours: Number(e.target.value) }))} placeholder="Study Hours" />
        <input type="number" value={form.mock_interview_score} onChange={(e) => setForm((f) => ({ ...f, mock_interview_score: Number(e.target.value) }))} placeholder="Mock Score" />
      </div>
      <button onClick={async () => {
        await postJSON("/progress", { user_id: state.userId, ...form });
        setMsg("Progress saved.");
      }}>Save</button>
      <div>{msg}</div>
    </section>
  );
}
