import { useState } from "react";
import { postJSON } from "../api";

export default function PredictorPage() {
  const [inData, setInData] = useState({ practice_accuracy: 72, mock_interview_score: 69, task_completion_rate: 76 });
  const [prob, setProb] = useState(null);

  return (
    <section className="card stack">
      <h2>7) Interview Predictor</h2>
      <div className="row3">
        <input type="number" value={inData.practice_accuracy} onChange={(e) => setInData((d) => ({ ...d, practice_accuracy: Number(e.target.value) }))} />
        <input type="number" value={inData.mock_interview_score} onChange={(e) => setInData((d) => ({ ...d, mock_interview_score: Number(e.target.value) }))} />
        <input type="number" value={inData.task_completion_rate} onChange={(e) => setInData((d) => ({ ...d, task_completion_rate: Number(e.target.value) }))} />
      </div>
      <button onClick={async () => {
        const data = await postJSON("/predict-success", inData);
        setProb(data.success_probability);
      }}>Predict</button>
      <div>Success Probability: {prob == null ? "--" : `${prob.toFixed(1)}%`}</div>
    </section>
  );
}
