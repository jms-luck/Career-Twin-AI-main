import { useEffect, useMemo, useRef, useState } from "react";
import { Navigate, Route, Routes, useNavigate } from "react-router-dom";
import StepNav from "./components/StepNav";
import ProfilePage from "./pages/ProfilePage";
import SkillGapPage from "./pages/SkillGapPage";
import RoadmapPage from "./pages/RoadmapPage";
import DailyPage from "./pages/DailyPage";
import ProgressPage from "./pages/ProgressPage";
import AnalyticsPage from "./pages/AnalyticsPage";
import PredictorPage from "./pages/PredictorPage";
import CalendarPage from "./pages/CalendarPage";
import CareerInsightsPage from "./pages/CareerInsightsPage";
import { postJSON } from "./api";
import { useSession } from "./context/SessionContext";

function toISODate(dateObj) {
  const year = dateObj.getFullYear();
  const month = `${dateObj.getMonth() + 1}`.padStart(2, "0");
  const day = `${dateObj.getDate()}`.padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export default function App() {
  const { state } = useSession();
  const navigate = useNavigate();
  const [agendaOpen, setAgendaOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [agendaLoading, setAgendaLoading] = useState(false);
  const [agendaError, setAgendaError] = useState("");
  const [agendaDays, setAgendaDays] = useState([]);
  const toolsRef = useRef(null);

  const now = useMemo(() => new Date(), []);
  const monthLabel = now.toLocaleString(undefined, { month: "short" }).toUpperCase();
  const dayLabel = `${now.getDate()}`.padStart(2, "0");

  const dateWindow = useMemo(() => {
    const base = new Date();
    return Array.from({ length: 7 }, (_, idx) => {
      const d = new Date(base);
      d.setDate(base.getDate() + idx);
      return toISODate(d);
    });
  }, []);

  const today = new Date().toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  });

  useEffect(() => {
    if (!agendaOpen && !settingsOpen) return;

    const onDocClick = (event) => {
      if (!toolsRef.current?.contains(event.target)) {
        setAgendaOpen(false);
        setSettingsOpen(false);
      }
    };

    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, [agendaOpen, settingsOpen]);

  useEffect(() => {
    if (!agendaOpen || !state.userId) return;

    let cancelled = false;

    async function loadAgenda() {
      setAgendaLoading(true);
      setAgendaError("");
      try {
        const rows = await Promise.all(
          dateWindow.map(async (date) => {
            const data = await postJSON("/todos/list", { user_id: state.userId, date });
            return { date, items: data.items || [] };
          })
        );
        if (!cancelled) {
          setAgendaDays(rows);
        }
      } catch {
        if (!cancelled) {
          setAgendaError("Unable to load todos right now.");
          setAgendaDays([]);
        }
      } finally {
        if (!cancelled) {
          setAgendaLoading(false);
        }
      }
    }

    loadAgenda();

    return () => {
      cancelled = true;
    };
  }, [agendaOpen, dateWindow, state.userId]);

  return (
    <div className="app-shell">
      <div className="orb orb-1" />
      <div className="orb orb-2" />
      <div className="orb orb-3" />
      <div className="top-right-tools" ref={toolsRef}>
        <div className="calendar-widget">
          <button
            type="button"
            className="calendar-corner-btn"
            title="Open todo agenda"
            aria-label="Open todo agenda"
            onClick={() => {
              setAgendaOpen((v) => !v);
              setSettingsOpen(false);
            }}
          >
            <span className="calendar-icon" aria-hidden="true">
              <span className="calendar-icon-month">{monthLabel}</span>
              <span className="calendar-icon-day">{dayLabel}</span>
            </span>
          </button>
          {agendaOpen && (
            <div className="calendar-agenda-popover" onMouseDown={(e) => e.stopPropagation()}>
              <div className="agenda-header">
                <strong>7-Day Todo Agenda</strong>
                <span>{state.userId || "No user"}</span>
              </div>
              {agendaLoading && <p className="agenda-note">Loading...</p>}
              {!agendaLoading && agendaError && <p className="agenda-note">{agendaError}</p>}
              {!agendaLoading && !agendaError && (
                <div className="agenda-days">
                  {agendaDays.map((entry) => {
                    const label = new Date(`${entry.date}T00:00:00`).toLocaleDateString(undefined, {
                      weekday: "short",
                      month: "short",
                      day: "numeric",
                    });
                    return (
                      <div key={entry.date} className="agenda-day-card">
                        <div className="agenda-day-head">
                          <span>{label}</span>
                          <b>{entry.items.length}</b>
                        </div>
                        {entry.items.length === 0 ? (
                          <p className="agenda-empty">No tasks</p>
                        ) : (
                          <ul>
                            {entry.items.slice(0, 3).map((item) => (
                              <li key={item.id} className={item.done ? "agenda-done" : ""}>
                                {item.text}
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
              <button
                type="button"
                className="agenda-open-link"
                onClick={() => {
                  setAgendaOpen(false);
                  navigate("/calendar");
                }}
              >
                Open Full Calendar
              </button>
            </div>
          )}
        </div>

        <div className="settings-widget">
          <button
            type="button"
            className="settings-corner-btn"
            title="Open settings"
            aria-label="Open settings"
            onClick={() => {
              setSettingsOpen((v) => !v);
              setAgendaOpen(false);
            }}
          >
            <span className="settings-gear" aria-hidden="true">⚙</span>
          </button>
          {settingsOpen && (
            <div className="settings-popover" onMouseDown={(e) => e.stopPropagation()}>
              <button
                type="button"
                className="profile-shortcut-btn"
                onClick={() => {
                  setSettingsOpen(false);
                  navigate("/profile");
                }}
              >
                <span className="profile-shortcut-icon" aria-hidden="true">👤</span>
                <span>Profile</span>
              </button>
            </div>
          )}
        </div>
      </div>

      <header className="app-hero">
        <p className="eyebrow">CareerPilot AI</p>
        <h1>Build Your Interview Momentum</h1>
        <p className="hero-copy">Track your progress from resume analysis to final readiness with a guided, step-by-step command center.</p>
        <div className="hero-meta">
          <span className="hero-pill">8-stage flow</span>
          <span className="hero-pill">Today: {today}</span>
        </div>
      </header>
      <StepNav />
      <Routes>
        <Route path="/" element={<Navigate to="/skill-gap" replace />} />
        <Route path="/profile" element={<ProfilePage />} />
        <Route path="/skill-gap" element={<SkillGapPage />} />
        <Route path="/roadmap" element={<RoadmapPage />} />
        <Route path="/daily" element={<DailyPage />} />
        <Route path="/progress" element={<ProgressPage />} />
        <Route path="/analytics" element={<AnalyticsPage />} />
        <Route path="/predictor" element={<PredictorPage />} />
        <Route path="/calendar" element={<CalendarPage />} />
        <Route path="/career-insights" element={<CareerInsightsPage />} />
      </Routes>
    </div>
  );
}
