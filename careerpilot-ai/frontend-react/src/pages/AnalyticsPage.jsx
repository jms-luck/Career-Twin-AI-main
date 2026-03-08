import { useState } from "react";
import { Radar } from "react-chartjs-2";
import { Chart as ChartJS, RadialLinearScale, PointElement, LineElement, Filler, Tooltip, Legend } from "chart.js";
import { postJSON } from "../api";
import { useSession } from "../context/SessionContext";

ChartJS.register(RadialLinearScale, PointElement, LineElement, Filler, Tooltip, Legend);

export default function AnalyticsPage() {
  const { state } = useSession();
  const [metrics, setMetrics] = useState(null);

  const chartData = metrics
    ? {
        labels: ["Completion", "Accuracy", "Study", "Mock", "Readiness"],
        datasets: [{ label: "Weekly", data: [metrics.tasks_completion_rate, metrics.avg_accuracy, Math.min(metrics.avg_study_hours * 10, 100), metrics.avg_mock_interview, metrics.interview_readiness_score], borderColor: "#1d4ed8", backgroundColor: "rgba(37, 99, 235, 0.2)" }],
      }
    : null;

  return (
    <section className="card stack">
      <h2>6) Analytics</h2>
      <button onClick={async () => {
        const data = await postJSON("/weekly-analytics", { user_id: state.userId });
        setMetrics(data);
      }}>Load Analytics</button>
      {metrics && <div className="chips">{Object.entries(metrics).map(([k, v]) => <span className="chip" key={k}>{k}: {typeof v === "number" ? v.toFixed(2) : v}</span>)}</div>}
      {chartData && <Radar data={chartData} />}
    </section>
  );
}
