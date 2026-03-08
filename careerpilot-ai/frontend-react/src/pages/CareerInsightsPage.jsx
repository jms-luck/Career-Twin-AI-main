import { useEffect, useState } from "react";
import { postJSON } from "../api";
import { useSession } from "../context/SessionContext";

function toDate(value) {
  return new Date(`${value}T00:00:00Z`);
}

function buildHeatmap(activity) {
  if (!activity?.length) {
    return { weeks: [], total: 0 };
  }

  const sorted = [...activity].sort((a, b) => a.date.localeCompare(b.date));
  const eventMap = new Map(sorted.map((d) => [d.date, Number(d.count || 0)]));

  const first = toDate(sorted[0].date);
  const last = toDate(sorted[sorted.length - 1].date);

  const start = new Date(first);
  start.setUTCDate(start.getUTCDate() - start.getUTCDay());
  const end = new Date(last);
  end.setUTCDate(end.getUTCDate() + (6 - end.getUTCDay()));

  const weeks = [];
  const cursor = new Date(start);
  while (cursor <= end) {
    const weekStart = new Date(cursor);
    const days = [];
    for (let i = 0; i < 7; i += 1) {
      const key = cursor.toISOString().slice(0, 10);
      days.push({ date: key, count: Number(eventMap.get(key) || 0) });
      cursor.setUTCDate(cursor.getUTCDate() + 1);
    }
    weeks.push({ weekStart: weekStart.toISOString().slice(0, 10), days });
  }

  const total = sorted.reduce((sum, d) => sum + Number(d.count || 0), 0);

  function levelForCount(count) {
    if (count <= 0) return 0;
    if (count <= 3) return 1;
    if (count <= 6) return 2;
    if (count <= 9) return 3;
    return 4;
  }

  const leveledWeeks = weeks.map((week) => ({
    ...week,
    days: week.days.map((day) => ({ ...day, level: levelForCount(day.count) })),
  }));

  return { weeks: leveledWeeks, total };
}

function formatHeatmapDate(dateKey) {
  const d = toDate(dateKey);
  const parts = new Intl.DateTimeFormat("en-US", {
    weekday: "short",
    month: "short",
    day: "2-digit",
    year: "numeric",
    timeZone: "UTC",
  }).formatToParts(d);
  const part = Object.fromEntries(parts.map((p) => [p.type, p.value]));
  return `${part.weekday} ${part.month} ${part.day} ${part.year}`;
}

export default function CareerInsightsPage() {
  const { state } = useSession();
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [requestError, setRequestError] = useState("");
  const [selectedYear, setSelectedYear] = useState(null);

  const heatmapData = result?.github?.activity_heatmap || [];
  const heatmapYears = [...new Set(heatmapData.map((d) => Number(String(d.date).slice(0, 4))))]
    .filter((y) => Number.isFinite(y))
    .sort((a, b) => b - a);

  const githubFilled = state.githubUsername?.trim()?.length > 0;
  const leetcodeFilled = state.leetcodeUsername?.trim()?.length > 0;
  const atcoderFilled = state.atcoderUsername?.trim()?.length > 0;
  const codeforcesFilled = state.codeforcesUsername?.trim()?.length > 0;
  const codechefFilled = state.codechefUsername?.trim()?.length > 0;
  const anyHandleFilled = githubFilled || leetcodeFilled || atcoderFilled || codeforcesFilled || codechefFilled;

  let nextRequired = "Add at least one username in Profile page first.";
  if (anyHandleFilled) nextRequired = "Ready to fetch insights from saved profile usernames.";

  async function fetchInsights() {
    if (!anyHandleFilled || loading) return;
    setRequestError("");
    setLoading(true);
    try {
      const data = await postJSON("/career-insights", {
        github_username: state.githubUsername?.trim() || null,
        leetcode_username: state.leetcodeUsername?.trim() || null,
        atcoder_username: state.atcoderUsername?.trim() || null,
        codeforces_username: state.codeforcesUsername?.trim() || null,
        codechef_username: state.codechefUsername?.trim() || null,
      });
      setResult(data);
    } catch (err) {
      setResult(null);
      setRequestError(err?.message || "Failed to load career insights.");
    } finally {
      setLoading(false);
    }
  }

  async function handleSubmit(event) {
    event.preventDefault();
    await fetchInsights();
  }

  useEffect(() => {
    if (!heatmapYears.length) {
      setSelectedYear(null);
      return;
    }
    if (selectedYear === null || !heatmapYears.includes(selectedYear)) {
      setSelectedYear(heatmapYears[0]);
    }
  }, [result]);

  return (
    <section className="card stack">
      <h2>9) Career Insights</h2>
      <p>Usernames are taken from Profile page.</p>
      <p className="dashboard-subtitle">Next required: {nextRequired}</p>
      <div className="chips">
        {state.githubUsername?.trim() && <span className="chip">GitHub: {state.githubUsername}</span>}
        {state.leetcodeUsername?.trim() && <span className="chip">LeetCode: {state.leetcodeUsername}</span>}
        {state.atcoderUsername?.trim() && <span className="chip">AtCoder: {state.atcoderUsername}</span>}
        {state.codeforcesUsername?.trim() && <span className="chip">Codeforces: {state.codeforcesUsername}</span>}
        {state.codechefUsername?.trim() && <span className="chip">CodeChef: {state.codechefUsername}</span>}
      </div>
      <div className="form-actions">
        <button type="button" className="submit-btn" disabled={!anyHandleFilled || loading} onClick={fetchInsights}>
          {loading ? "Fetching..." : "Fetch Insights"}
        </button>
        {!anyHandleFilled && <span className="submit-hint">Go to Profile page and add at least one username.</span>}
      </div>

      {requestError && <div className="output">Request error: {requestError}</div>}

      {result?.errors?.length > 0 && (
        <div className="output">Errors:\n{result.errors.join("\n")}</div>
      )}

      {result?.github && (
        <div className="stack">
          <h3>GitHub</h3>
          {(result.github.activity_heatmap || []).length > 0 && (
            <div className="stack">
              <h3>GitHub Activity Heatmap</h3>
              {heatmapYears.length > 0 && (
                <div className="year-switch">
                  {heatmapYears.map((year) => (
                    <button
                      key={year}
                      type="button"
                      className={`year-btn ${selectedYear === year ? "active" : ""}`}
                      onClick={() => setSelectedYear(year)}
                    >
                      {year}
                    </button>
                  ))}
                </div>
              )}
              <div className="heatmap-wrapper">
                {(() => {
                  const scoped = selectedYear
                    ? (result.github.activity_heatmap || []).filter((d) => String(d.date).startsWith(`${selectedYear}-`))
                    : (result.github.activity_heatmap || []);
                  const { weeks, total } = buildHeatmap(scoped);
                  const totalContributions = total;
                  return (
                    <>
                      <div className="heatmap-title">
                        {totalContributions} contributions in {selectedYear || "selected year"}
                      </div>
                      <div className="heatmap-frame">
                        <div className="weekday-labels">
                          <div className="weekday-label">Sun</div>
                          <div className="weekday-label">Mon</div>
                          <div className="weekday-label">Tue</div>
                          <div className="weekday-label">Wed</div>
                          <div className="weekday-label">Thu</div>
                          <div className="weekday-label">Fri</div>
                          <div className="weekday-label">Sat</div>
                        </div>
                        <div className="heatmap-grid">
                          {weeks.map((week, wIdx) => (
                            <div className="week" key={`${week.weekStart}-${wIdx}`}>
                              {week.days.map((day, dayIdx) => (
                                <div
                                  key={`${wIdx}-${dayIdx}-${day.date}`}
                                  className="day"
                                  data-count={day.level}
                                  title={`${formatHeatmapDate(day.date)}: ${day.count} contributions`}
                                />
                              ))}
                            </div>
                          ))}
                        </div>
                        <div className="heatmap-legend">
                          <span>Less</span>
                          <div className="day" data-count="0" />
                          <div className="day" data-count="1" />
                          <div className="day" data-count="2" />
                          <div className="day" data-count="3" />
                          <div className="day" data-count="4" />
                          <span>More</span>
                        </div>
                      </div>
                    </>
                  );
                })()}
              </div>
            </div>
          )}

          <div className="profile-cred-card">
            {!!result.github.avatar_url && (
              <img className="profile-cred-avatar" src={result.github.avatar_url} alt={result.github.username} />
            )}
            <div className="profile-cred-text">
              <div className="profile-cred-name">{result.github.display_name || result.github.username}</div>
              <a href={result.github.profile_url} target="_blank" rel="noreferrer">
                @{result.github.username}
              </a>
              {result.github.bio && <p>{result.github.bio}</p>}
            </div>
          </div>
          <div className="chips">
            <span className="chip">Repos: {result.github.public_repos}</span>
            <span className="chip">Followers: {result.github.followers}</span>
            <span className="chip">Stars: {result.github.total_stars}</span>
            <span className="chip">Forks: {result.github.total_forks}</span>
            <span className="chip">Recent Updates(30d): {result.github.repo_updates_last_30_days}</span>
            <span className="chip">Push Events(100): {result.github.push_events_last_100}</span>
          </div>
          <div className="chips">
            {(result.github.top_languages || []).map((lang) => (
              <span key={lang} className="chip">{lang}</span>
            ))}
          </div>
        </div>
      )}

      {result?.leetcode && (
        <div className="stack">
          <h3>LeetCode</h3>
          <div className="chips">
            <span className="chip">Solved: {result.leetcode.total_solved}</span>
            <span className="chip">Easy: {result.leetcode.easy_solved}</span>
            <span className="chip">Medium: {result.leetcode.medium_solved}</span>
            <span className="chip">Hard: {result.leetcode.hard_solved}</span>
            <span className="chip">Ranking: {result.leetcode.ranking || "N/A"}</span>
          </div>
          <div className="chips">
            {(result.leetcode.top_topic_tags || []).map((tag) => (
              <span key={tag} className="chip">{tag}</span>
            ))}
          </div>
        </div>
      )}

      {result?.atcoder && (
        <div className="stack">
          <h3>AtCoder</h3>
          <a href={result.atcoder.profile_url} target="_blank" rel="noreferrer">{result.atcoder.profile_url}</a>
          <div className="chips">
            <span className="chip">Rating: {result.atcoder.rating || "N/A"}</span>
            <span className="chip">Solved: {result.atcoder.problems_solved}</span>
          </div>
        </div>
      )}

      {result?.codeforces && (
        <div className="stack">
          <h3>Codeforces</h3>
          <a href={result.codeforces.profile_url} target="_blank" rel="noreferrer">{result.codeforces.profile_url}</a>
          <div className="chips">
            <span className="chip">Rating: {result.codeforces.rating || "N/A"}</span>
            <span className="chip">Max Rating: {result.codeforces.max_rating || "N/A"}</span>
            <span className="chip">Rank: {result.codeforces.rank || "N/A"}</span>
            <span className="chip">Solved: {result.codeforces.problems_solved}</span>
          </div>
        </div>
      )}

      {result?.codechef && (
        <div className="stack">
          <h3>CodeChef</h3>
          <a href={result.codechef.profile_url} target="_blank" rel="noreferrer">{result.codechef.profile_url}</a>
          <div className="chips">
            <span className="chip">Rating: {result.codechef.rating || "N/A"}</span>
            <span className="chip">Solved: {result.codechef.problems_solved}</span>
          </div>
        </div>
      )}

      {result?.placement_insights?.length > 0 && (
        <div className="output">
          Placement Insights:\n{result.placement_insights.map((x, i) => `${i + 1}. ${x}`).join("\n")}
        </div>
      )}
    </section>
  );
}
