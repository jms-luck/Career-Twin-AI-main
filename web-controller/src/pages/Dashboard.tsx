import { Link } from "react-router-dom";
import { useEffect, useMemo, useState } from "react";
import { useAuth } from "../hooks/useAuth";
import { getCodingInsights, listUserResumes, uploadUserResume } from "../services/authService";
import type { CodingInsights, ResumeItem } from "../types/auth";
import Navbar from "../components/Navbar";
import "./Dashboard.css";

const FEATURES = [
  {
    title: "RAG Tutor",
    description: "Upload a document and let your AI tutor teach you topic by topic with a 3D avatar, speech, and interactive Q&A.",
    icon: "tutor",
    path: "/tutor",
    tags: ["3D Avatar", "Azure TTS", "Document Upload", "Interactive"],
  },
  {
    title: "Mock Interview",
    description: "Upload your resume, paste a job description, and face an AI interviewer with voice, adaptive questions, and a detailed report.",
    icon: "interview",
    path: "/interview",
    tags: ["Voice First", "ATS Driven", "Adaptive Q&A", "Detailed Report"],
  },
];

export default function Dashboard() {
  const { user, token, updateProfile } = useAuth();
  const [isCalendarOpen, setIsCalendarOpen] = useState(false);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [isProfilePopupOpen, setIsProfilePopupOpen] = useState(false);
  const [isEditingProfile, setIsEditingProfile] = useState(false);
  const [savingProfile, setSavingProfile] = useState(false);
  const [profileError, setProfileError] = useState("");
  const [profileMessage, setProfileMessage] = useState("");
  const [profileForm, setProfileForm] = useState({
    name: user?.name ?? "",
    age: String(user?.age ?? ""),
    gender: user?.gender ?? "",
    contact_info: user?.contact_info ?? "",
    category: (user?.category ?? "Student") as "Student" | "Job Seeker",
    qualification: user?.qualification ?? "",
    academic_score: user?.academic_score ?? "",
    study_year: user?.study_year ?? "",
    github_username: user?.github_username ?? "",
    leetcode_username: user?.leetcode_username ?? "",
    atcoder_username: user?.atcoder_username ?? "",
    codeforces_username: user?.codeforces_username ?? "",
    codechef_username: user?.codechef_username ?? "",
  });
  const [resumes, setResumes] = useState<ResumeItem[]>([]);
  const [selectedResumeId, setSelectedResumeId] = useState<string>("");
  const [resumeError, setResumeError] = useState("");
  const [resumeMessage, setResumeMessage] = useState("");
  const [uploadingResume, setUploadingResume] = useState(false);
  const [codingInsights, setCodingInsights] = useState<CodingInsights | null>(null);
  const [insightsLoading, setInsightsLoading] = useState(false);
  const [insightsError, setInsightsError] = useState("");

  const now = useMemo(() => new Date(), []);
  const currentMonthLabel = useMemo(
    () => now.toLocaleString("en-US", { month: "long", year: "numeric" }),
    [now]
  );

  const calendarCells = useMemo(() => {
    const year = now.getFullYear();
    const month = now.getMonth();
    const firstWeekday = new Date(year, month, 1).getDay();
    const daysInMonth = new Date(year, month + 1, 0).getDate();
    const cells: Array<number | null> = [];

    for (let i = 0; i < firstWeekday; i += 1) {
      cells.push(null);
    }

    for (let day = 1; day <= daysInMonth; day += 1) {
      cells.push(day);
    }

    return cells;
  }, [now]);

  const today = now.getDate();

  const resetProfileForm = () => {
    setProfileForm({
      name: user?.name ?? "",
      age: String(user?.age ?? ""),
      gender: user?.gender ?? "",
      contact_info: user?.contact_info ?? "",
      category: (user?.category ?? "Student") as "Student" | "Job Seeker",
      qualification: user?.qualification ?? "",
      academic_score: user?.academic_score ?? "",
      study_year: user?.study_year ?? "",
      github_username: user?.github_username ?? "",
      leetcode_username: user?.leetcode_username ?? "",
      atcoder_username: user?.atcoder_username ?? "",
      codeforces_username: user?.codeforces_username ?? "",
      codechef_username: user?.codechef_username ?? "",
    });
  };

  useEffect(() => {
    // Keep form values in sync with fetched user data when not actively editing.
    if (!isEditingProfile) {
      resetProfileForm();
    }
  }, [user, isEditingProfile]);

  const onSaveProfile = async () => {
    setProfileError("");
    setProfileMessage("");

    if (!profileForm.name.trim()) {
      setProfileError("Name is required");
      return;
    }

    if (profileForm.age && Number(profileForm.age) <= 0) {
      setProfileError("Please enter a valid age");
      return;
    }

    setSavingProfile(true);
    try {
      await updateProfile({
        name: profileForm.name.trim(),
        age: profileForm.age ? Number(profileForm.age) : undefined,
        gender: profileForm.gender,
        contact_info: profileForm.contact_info,
        category: profileForm.category,
        qualification: profileForm.qualification,
        academic_score: profileForm.academic_score,
        study_year: profileForm.study_year,
        github_username: profileForm.github_username,
        leetcode_username: profileForm.leetcode_username,
        atcoder_username: profileForm.atcoder_username,
        codeforces_username: profileForm.codeforces_username,
        codechef_username: profileForm.codechef_username,
      });
      setProfileMessage("Profile updated successfully.");
      setIsEditingProfile(false);
    } catch (err) {
      setProfileError(err instanceof Error ? err.message : "Failed to update profile");
    } finally {
      setSavingProfile(false);
    }
  };

  useEffect(() => {
    const loadResumes = async () => {
      if (!token) return;
      try {
        const data = await listUserResumes(token);
        setResumes(data);
        if (data.length > 0) {
          setSelectedResumeId(String(data[0].id));
        }
      } catch (err) {
        setResumeError(err instanceof Error ? err.message : "Failed to load resumes");
      }
    };
    loadResumes();
  }, [token]);

  useEffect(() => {
    const loadCodingInsights = async () => {
      if (!token || !isProfilePopupOpen) return;
      setInsightsError("");
      setInsightsLoading(true);
      try {
        const data = await getCodingInsights(token);
        setCodingInsights(data);
      } catch (err) {
        setInsightsError(err instanceof Error ? err.message : "Failed to load coding insights");
      } finally {
        setInsightsLoading(false);
      }
    };
    loadCodingInsights();
  }, [token, isProfilePopupOpen]);

  const onUploadResume = async (file: File | null) => {
    if (!file) return;
    if (!token) {
      setResumeError("You are not logged in.");
      return;
    }

    setResumeError("");
    setResumeMessage("");
    setUploadingResume(true);
    try {
      const created = await uploadUserResume(token, file);
      setResumes((prev) => [created, ...prev]);
      setSelectedResumeId(String(created.id));
      setResumeMessage("Resume uploaded successfully.");
    } catch (err) {
      setResumeError(err instanceof Error ? err.message : "Resume upload failed");
    } finally {
      setUploadingResume(false);
    }
  };

  return (
    <div className="dashboard-page">
      <Navbar />
      <main className="dashboard-main">
        <div className="dashboard-calendar-wrap">
          <div className="dashboard-settings-wrap">
            <button
              type="button"
              className="dashboard-calendar-icon"
              aria-label="Toggle settings menu"
              onClick={() => setIsSettingsOpen((prev) => !prev)}
            >
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                <circle cx="12" cy="12" r="3" />
                <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33h.01A1.65 1.65 0 0 0 10 3.09V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51h.01a1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v.01a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
              </svg>
            </button>
            {isSettingsOpen && (
              <div className="dashboard-settings-menu">
                <button
                  type="button"
                  onClick={() => {
                    resetProfileForm();
                    setProfileError("");
                    setProfileMessage("");
                    setIsEditingProfile(false);
                    setIsProfilePopupOpen(true);
                    setIsSettingsOpen(false);
                  }}
                >
                  Profile Details
                </button>
              </div>
            )}
          </div>

          <button
            type="button"
            className="dashboard-calendar-icon"
            aria-label="Toggle calendar"
            onClick={() => setIsCalendarOpen((prev) => !prev)}
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
              <rect x="3" y="4" width="18" height="18" rx="2" />
              <line x1="16" y1="2" x2="16" y2="6" />
              <line x1="8" y1="2" x2="8" y2="6" />
              <line x1="3" y1="10" x2="21" y2="10" />
            </svg>
          </button>

          {isCalendarOpen && (
            <div className="dashboard-calendar-popover">
              <div className="dashboard-calendar-header">
                <h3>{currentMonthLabel}</h3>
              </div>
              <div className="dashboard-calendar-weekdays">
                {['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].map((day) => (
                  <span key={day}>{day}</span>
                ))}
              </div>
              <div className="dashboard-calendar-grid">
                {calendarCells.map((day, index) => (
                  <span
                    key={`${day ?? 'empty'}-${index}`}
                    className={
                      day === today
                        ? "dashboard-calendar-day is-today"
                        : "dashboard-calendar-day"
                    }
                  >
                    {day ?? ""}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>

        <header className="dashboard-header">
          <h1 className="dashboard-greeting">
            Welcome back, <span className="dashboard-username">{user?.name}</span>
          </h1>
          <p className="dashboard-subtitle">Choose a tool to get started</p>
        </header>
        <div className="dashboard-grid">
          {FEATURES.map((f) => (
            <Link to={f.path} key={f.path} className="feature-card">
              <div className="feature-icon">
                {f.icon === "tutor" ? (
                  <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/></svg>
                ) : f.icon === "interview" ? (
                  <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="23"/><line x1="8" y1="23" x2="16" y2="23"/></svg>
                ) : (
                  <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><rect x="2" y="3" width="20" height="14" rx="2"/><circle cx="12" cy="10" r="3"/><path d="M7 21l5-4 5 4"/></svg>
                )}
              </div>
              <h2 className="feature-title">{f.title}</h2>
              <p className="feature-desc">{f.description}</p>
              <div className="feature-tags">
                {f.tags.map((t) => (
                  <span key={t} className="feature-tag">{t}</span>
                ))}
              </div>
              <span className="feature-cta">Get Started →</span>
            </Link>
          ))}
        </div>

        {isProfilePopupOpen && (
          <div className="profile-modal-overlay" onClick={() => setIsProfilePopupOpen(false)}>
            <section className="profile-card profile-modal" onClick={(e) => e.stopPropagation()}>
              <div className="profile-card-head">
                <h2>Profile Details</h2>
                {!isEditingProfile ? (
                  <button
                    type="button"
                    className="profile-btn"
                    onClick={() => {
                      setProfileError("");
                      setProfileMessage("");
                      resetProfileForm();
                      setIsEditingProfile(true);
                    }}
                  >
                    Edit
                  </button>
                ) : (
                  <div className="profile-actions">
                    <button
                      type="button"
                      className="profile-btn profile-btn-secondary"
                      onClick={() => {
                        resetProfileForm();
                        setProfileError("");
                        setProfileMessage("");
                        setIsEditingProfile(false);
                      }}
                      disabled={savingProfile}
                    >
                      Cancel
                    </button>
                    <button
                      type="button"
                      className="profile-btn"
                      onClick={onSaveProfile}
                      disabled={savingProfile}
                    >
                      {savingProfile ? "Saving..." : "Save"}
                    </button>
                  </div>
                )}
              </div>

              {profileError && <div className="profile-alert error">{profileError}</div>}
              {profileMessage && <div className="profile-alert success">{profileMessage}</div>}

              <div className="profile-grid">
            <label>
              Name
              <input
                className="profile-input"
                value={profileForm.name}
                onChange={(e) => setProfileForm((p) => ({ ...p, name: e.target.value }))}
                disabled={!isEditingProfile}
              />
            </label>
            <label>
              Age
              <input
                className="profile-input"
                type="number"
                min={1}
                value={profileForm.age}
                onChange={(e) => setProfileForm((p) => ({ ...p, age: e.target.value }))}
                disabled={!isEditingProfile}
              />
            </label>
            <label>
              Gender
              <input
                className="profile-input"
                value={profileForm.gender}
                onChange={(e) => setProfileForm((p) => ({ ...p, gender: e.target.value }))}
                disabled={!isEditingProfile}
              />
            </label>
            <label>
              Contact Information
              <input
                className="profile-input"
                value={profileForm.contact_info}
                onChange={(e) => setProfileForm((p) => ({ ...p, contact_info: e.target.value }))}
                disabled={!isEditingProfile}
              />
            </label>
            <label>
              Category
              <select
                className="profile-input"
                value={profileForm.category}
                onChange={(e) => setProfileForm((p) => ({ ...p, category: e.target.value as "Student" | "Job Seeker" }))}
                disabled={!isEditingProfile}
              >
                <option value="Student">Student</option>
                <option value="Job Seeker">Job Seeker</option>
              </select>
            </label>
            <label>
              Degree / Qualification
              <input
                className="profile-input"
                value={profileForm.qualification}
                onChange={(e) => setProfileForm((p) => ({ ...p, qualification: e.target.value }))}
                disabled={!isEditingProfile}
              />
            </label>
            <label>
              SPI / CGPA
              <input
                className="profile-input"
                value={profileForm.academic_score}
                onChange={(e) => setProfileForm((p) => ({ ...p, academic_score: e.target.value }))}
                disabled={!isEditingProfile}
              />
            </label>
            <label>
              Study / Pass-out Year
              <input
                className="profile-input"
                value={profileForm.study_year}
                onChange={(e) => setProfileForm((p) => ({ ...p, study_year: e.target.value }))}
                disabled={!isEditingProfile}
              />
            </label>
            <label>
              GitHub Username
              <input
                className="profile-input"
                value={profileForm.github_username}
                onChange={(e) => setProfileForm((p) => ({ ...p, github_username: e.target.value }))}
                disabled={!isEditingProfile}
              />
            </label>
            <label>
              LeetCode Username
              <input
                className="profile-input"
                value={profileForm.leetcode_username}
                onChange={(e) => setProfileForm((p) => ({ ...p, leetcode_username: e.target.value }))}
                disabled={!isEditingProfile}
              />
            </label>
            <label>
              AtCoder Username
              <input
                className="profile-input"
                value={profileForm.atcoder_username}
                onChange={(e) => setProfileForm((p) => ({ ...p, atcoder_username: e.target.value }))}
                disabled={!isEditingProfile}
              />
            </label>
            <label>
              Codeforces Username
              <input
                className="profile-input"
                value={profileForm.codeforces_username}
                onChange={(e) => setProfileForm((p) => ({ ...p, codeforces_username: e.target.value }))}
                disabled={!isEditingProfile}
              />
            </label>
            <label>
              CodeChef Username
              <input
                className="profile-input"
                value={profileForm.codechef_username}
                onChange={(e) => setProfileForm((p) => ({ ...p, codechef_username: e.target.value }))}
                disabled={!isEditingProfile}
              />
            </label>
              </div>

              <div className="resume-section">
                <h3>Your Resumes</h3>
                {resumeError && <div className="profile-alert error">{resumeError}</div>}
                {resumeMessage && <div className="profile-alert success">{resumeMessage}</div>}

                <div className="resume-actions">
                  <label className="profile-btn profile-btn-secondary resume-upload-btn">
                    {uploadingResume ? "Uploading..." : "Upload Resume"}
                    <input
                      type="file"
                      accept="application/pdf"
                      onChange={(e) => onUploadResume(e.target.files?.[0] ?? null)}
                      disabled={uploadingResume}
                    />
                  </label>
                </div>

                <label className="resume-dropdown-label">
                  Resume List
                  <select
                    className="profile-input"
                    value={selectedResumeId}
                    onChange={(e) => setSelectedResumeId(e.target.value)}
                  >
                    {resumes.length === 0 ? (
                      <option value="">No resumes uploaded yet</option>
                    ) : (
                      resumes.map((resume) => (
                        <option key={resume.id} value={String(resume.id)}>
                          {resume.filename} ({new Date(resume.uploaded_at).toLocaleDateString()})
                        </option>
                      ))
                    )}
                  </select>
                </label>
              </div>

              <div className="resume-section">
                <h3>Coding Profile Insights</h3>
                {insightsError && <div className="profile-alert error">{insightsError}</div>}
                {insightsLoading && <div className="profile-alert success">Loading insights...</div>}

                {!insightsLoading && codingInsights && (
                  <>
                    <div className="insights-grid">
                      <div className="insight-box">
                        <h4>GitHub</h4>
                        <p>Repos: {codingInsights.github?.public_repos ?? 0}</p>
                        <p>Stars: {codingInsights.github?.total_stars ?? 0}</p>
                        <p>Contributions (1y): {codingInsights.github?.contribution_total_last_year ?? 0}</p>
                      </div>
                      <div className="insight-box">
                        <h4>LeetCode</h4>
                        <p>Total Solved: {codingInsights.leetcode?.total_solved ?? 0}</p>
                        <p>Easy/Medium/Hard: {(codingInsights.leetcode?.easy_solved ?? 0)}/{(codingInsights.leetcode?.medium_solved ?? 0)}/{(codingInsights.leetcode?.hard_solved ?? 0)}</p>
                        <p>Rank: {codingInsights.leetcode?.ranking ?? 0}</p>
                      </div>
                      <div className="insight-box">
                        <h4>Codeforces</h4>
                        <p>Rating: {codingInsights.codeforces?.rating ?? 0}</p>
                        <p>Problems Solved: {codingInsights.codeforces?.problems_solved ?? 0}</p>
                        <p>Rank: {codingInsights.codeforces?.rank ?? "unrated"}</p>
                      </div>
                      <div className="insight-box">
                        <h4>AtCoder / CodeChef</h4>
                        <p>AtCoder Rating: {codingInsights.atcoder?.rating ?? 0}</p>
                        <p>AtCoder Solved: {codingInsights.atcoder?.problems_solved ?? 0}</p>
                        <p>CodeChef Rating: {codingInsights.codechef?.rating ?? 0}</p>
                        <p>CodeChef Solved: {codingInsights.codechef?.problems_solved ?? 0}</p>
                      </div>
                    </div>

                    <div className="insight-list">
                      <h4>Placement Insights</h4>
                      {codingInsights.placement_insights.length === 0 ? (
                        <p>No placement insights available.</p>
                      ) : (
                        codingInsights.placement_insights.map((item, index) => (
                          <p key={`${index}-${item}`}>- {item}</p>
                        ))
                      )}
                    </div>

                    {codingInsights.errors.length > 0 && (
                      <div className="profile-alert error">
                        {codingInsights.errors.map((err, index) => (
                          <div key={`${index}-${err}`}>{err}</div>
                        ))}
                      </div>
                    )}
                  </>
                )}
              </div>

              <div className="profile-modal-actions">
                <button
                  type="button"
                  className="profile-btn profile-btn-secondary"
                  onClick={() => setIsProfilePopupOpen(false)}
                >
                  Close
                </button>
              </div>
            </section>
          </div>
        )}
      </main>
    </div>
  );
}
