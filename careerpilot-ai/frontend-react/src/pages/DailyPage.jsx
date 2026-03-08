import { useState } from "react";
import { postJSON } from "../api";
import { useSession } from "../context/SessionContext";

export default function DailyPage() {
  const { state } = useSession();
  const [day, setDay] = useState(1);
  const [out, setOut] = useState("");

  return (
    <section className="card stack">
      <h2>4) Daily Plan</h2>
      <input type="number" min={1} value={day} onChange={(e) => setDay(Number(e.target.value))} />
      <button onClick={async () => {
        const data = await postJSON("/daily-plan", { day_number: day, gap_scores: state.gapScores });
        setOut(`Morning: ${data.morning}\nAfternoon: ${data.afternoon}\nEvening: ${data.evening}\nNight: ${data.night}`);
      }}>Generate</button>
      <div className="output">{out}</div>
    </section>
  );
}
