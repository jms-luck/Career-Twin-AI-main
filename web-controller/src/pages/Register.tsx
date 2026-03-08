import { useState, type FormEvent } from "react";
import { Link, useNavigate, Navigate } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";
import "./Auth.css";

export default function Register() {
  const { user, loading: authLoading, register } = useAuth();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [age, setAge] = useState("");
  const [gender, setGender] = useState("");
  const [contactInfo, setContactInfo] = useState("");
  const [category, setCategory] = useState<"Student" | "Job Seeker">("Student");
  const [qualification, setQualification] = useState("");
  const [academicScore, setAcademicScore] = useState("");
  const [studyYear, setStudyYear] = useState("");
  const [githubUsername, setGithubUsername] = useState("");
  const [leetcodeUsername, setLeetcodeUsername] = useState("");
  const [atcoderUsername, setAtcoderUsername] = useState("");
  const [codeforcesUsername, setCodeforcesUsername] = useState("");
  const [codechefUsername, setCodechefUsername] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  // Already authenticated — redirect to dashboard
  if (!authLoading && user) return <Navigate to="/dashboard" replace />;

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    if (password !== confirm) {
      setError("Passwords do not match");
      return;
    }
    if (password.length < 6) {
      setError("Password must be at least 6 characters");
      return;
    }
    if (!age || Number(age) <= 0) {
      setError("Please enter a valid age");
      return;
    }
    setLoading(true);
    try {
      await register({
        name,
        email,
        password,
        age: Number(age),
        gender,
        contact_info: contactInfo,
        category,
        qualification,
        academic_score: academicScore,
        study_year: studyYear,
        github_username: githubUsername,
        leetcode_username: leetcodeUsername,
        atcoder_username: atcoderUsername,
        codeforces_username: codeforcesUsername,
        codechef_username: codechefUsername,
      });
      navigate("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-page">
      <div className="auth-container">
        <div className="auth-header">
          <svg className="auth-logo" width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><path d="M12 2L2 7l10 5 10-5-10-5z"/><path d="M2 17l10 5 10-5"/><path d="M2 12l10 5 10-5"/></svg>
          <h1 className="auth-title">Career Twin AI</h1>
          <p className="auth-subtitle">Your AI-powered career companion</p>
        </div>
        <form className="auth-form" onSubmit={handleSubmit}>
          <h2 className="auth-form-title">Create Account</h2>
          {error && <div className="auth-error">{error}</div>}
          <label className="auth-label">
            Full Name
            <input
              type="text"
              className="auth-input"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              autoComplete="name"
              placeholder="Jane Doe"
            />
          </label>
          <label className="auth-label">
            Email
            <input
              type="email"
              className="auth-input"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              autoComplete="email"
              placeholder="you@example.com"
            />
          </label>
          <label className="auth-label">
            Password
            <input
              type="password"
              className="auth-input"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              autoComplete="new-password"
              placeholder="••••••••"
            />
          </label>
          <label className="auth-label">
            Confirm Password
            <input
              type="password"
              className="auth-input"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              required
              autoComplete="new-password"
              placeholder="••••••••"
            />
          </label>

          <h3 className="auth-form-title auth-subsection-title">Profile Details</h3>

          <label className="auth-label">
            Age
            <input
              type="number"
              className="auth-input"
              value={age}
              onChange={(e) => setAge(e.target.value)}
              required
              min={1}
              placeholder="21"
            />
          </label>

          <label className="auth-label">
            Gender
            <input
              type="text"
              className="auth-input"
              value={gender}
              onChange={(e) => setGender(e.target.value)}
              required
              placeholder="Female / Male / Non-binary / Prefer not to say"
            />
          </label>

          <label className="auth-label">
            Contact Information
            <input
              type="text"
              className="auth-input"
              value={contactInfo}
              onChange={(e) => setContactInfo(e.target.value)}
              required
              placeholder="Phone number or alternate contact"
            />
          </label>

          <label className="auth-label">
            Category
            <select
              className="auth-input"
              value={category}
              onChange={(e) => setCategory(e.target.value as "Student" | "Job Seeker")}
              required
            >
              <option value="Student">Student</option>
              <option value="Job Seeker">Job Seeker</option>
            </select>
          </label>

          <label className="auth-label">
            Pursuing Degree / Qualification
            <input
              type="text"
              className="auth-input"
              value={qualification}
              onChange={(e) => setQualification(e.target.value)}
              required
              placeholder="B.Tech CSE / MCA / B.Sc IT"
            />
          </label>

          <label className="auth-label">
            SPI / CGPA
            <input
              type="text"
              className="auth-input"
              value={academicScore}
              onChange={(e) => setAcademicScore(e.target.value)}
              required
              placeholder="8.4 CGPA"
            />
          </label>

          <label className="auth-label">
            Year of Study / Pass-out Year
            <input
              type="text"
              className="auth-input"
              value={studyYear}
              onChange={(e) => setStudyYear(e.target.value)}
              required
              placeholder="3rd Year / 2026"
            />
          </label>

          <h3 className="auth-form-title auth-subsection-title">Coding Profile Usernames</h3>

          <label className="auth-label">
            GitHub Username
            <input
              type="text"
              className="auth-input"
              value={githubUsername}
              onChange={(e) => setGithubUsername(e.target.value)}
              required
              placeholder="your-github-handle"
            />
          </label>

          <label className="auth-label">
            LeetCode Username
            <input
              type="text"
              className="auth-input"
              value={leetcodeUsername}
              onChange={(e) => setLeetcodeUsername(e.target.value)}
              required
              placeholder="your-leetcode-handle"
            />
          </label>

          <label className="auth-label">
            AtCoder Username
            <input
              type="text"
              className="auth-input"
              value={atcoderUsername}
              onChange={(e) => setAtcoderUsername(e.target.value)}
              required
              placeholder="your-atcoder-handle"
            />
          </label>

          <label className="auth-label">
            Codeforces Username
            <input
              type="text"
              className="auth-input"
              value={codeforcesUsername}
              onChange={(e) => setCodeforcesUsername(e.target.value)}
              required
              placeholder="your-codeforces-handle"
            />
          </label>

          <label className="auth-label">
            CodeChef Username
            <input
              type="text"
              className="auth-input"
              value={codechefUsername}
              onChange={(e) => setCodechefUsername(e.target.value)}
              required
              placeholder="your-codechef-handle"
            />
          </label>
          <button className="auth-submit" type="submit" disabled={loading}>
            {loading ? "Creating account…" : "Create Account"}
          </button>
          <p className="auth-switch">
            Already have an account? <Link to="/login">Sign in</Link>
          </p>
        </form>
      </div>
    </div>
  );
}
