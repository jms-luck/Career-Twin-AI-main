import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { uploadResume } from "../api";
import { useSession } from "../context/SessionContext";

export default function ProfilePage() {
  const { state, setState } = useSession();
  const navigate = useNavigate();
  const [skills, setSkills] = useState([]);
  const [domains, setDomains] = useState([]);
  const [submitMsg, setSubmitMsg] = useState("");

  const update = (k, v) => setState((s) => ({ ...s, [k]: v }));
  const canSubmit =
    state.userId?.trim()?.length > 0 &&
    state.company?.trim()?.length > 0 &&
    state.role?.trim()?.length > 0;

  return (
    <section className="card stack">
      <h2>1) Profile + Resume</h2>
      <div className="row3">
        <input value={state.userId} onChange={(e) => update("userId", e.target.value)} placeholder="User ID" />
        <input value={state.company} onChange={(e) => update("company", e.target.value)} placeholder="Company" />
        <input value={state.role} onChange={(e) => update("role", e.target.value)} placeholder="Role" />
      </div>
      <p className="dashboard-subtitle">Coding Profile Usernames</p>
      <div className="row">
        <input
          value={state.githubUsername || ""}
          onChange={(e) => update("githubUsername", e.target.value)}
          placeholder="GitHub username"
        />
        <input
          value={state.leetcodeUsername || ""}
          onChange={(e) => update("leetcodeUsername", e.target.value)}
          placeholder="LeetCode username"
        />
      </div>
      <div className="row">
        <input
          value={state.atcoderUsername || ""}
          onChange={(e) => update("atcoderUsername", e.target.value)}
          placeholder="AtCoder username"
        />
        <input
          value={state.codeforcesUsername || ""}
          onChange={(e) => update("codeforcesUsername", e.target.value)}
          placeholder="Codeforces username"
        />
        <input
          value={state.codechefUsername || ""}
          onChange={(e) => update("codechefUsername", e.target.value)}
          placeholder="CodeChef username"
        />
      </div>
      <input type="file" accept=".pdf,.docx,.txt" onChange={async (e) => {
        const file = e.target.files?.[0];
        if (!file) return;
        const data = await uploadResume(file);
        setState((s) => ({ ...s, resumeText: data.extracted_text || s.resumeText }));
        setSkills(data.skills_detected || []);
        setDomains(data.domains_detected || []);
      }} />
      <div className="form-actions">
        <button
          type="button"
          className="submit-btn"
          disabled={!canSubmit}
          onClick={() => {
            setSubmitMsg("Details submitted successfully. Moving to next step...");
            navigate("/skill-gap");
          }}
        >
          Submit Details
        </button>
        {!canSubmit && <span className="submit-hint">Enter User ID, Company, and Role to enable submit.</span>}
      </div>
      {submitMsg && <div className="output">{submitMsg}</div>}
      <div className="chips">{skills.map((x) => <span key={x} className="chip">{x}</span>)}</div>
      <div className="chips">{domains.map((x) => <span key={x} className="chip">{x}</span>)}</div>
    </section>
  );
}
