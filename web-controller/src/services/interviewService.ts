const API = "/api/interview";

export async function startInterview(formData: FormData) {
  const res = await fetch(`${API}/upload-and-analyze`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }));
    throw new Error(err.detail || `HTTP ${res.status}`);
  }
  return res.json();
}

export async function submitAnswer(sessionId: string, answer: string) {
  const res = await fetch(`${API}/answer`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ session_id: sessionId, answer }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }));
    throw new Error(err.detail || `HTTP ${res.status}`);
  }
  return res.json();
}

export async function getFinalReport(sessionId: string) {
  const res = await fetch(`${API}/final-report/${encodeURIComponent(sessionId)}`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }));
    throw new Error(err.detail || `HTTP ${res.status}`);
  }
  return res.json();
}

export async function uploadSessionMedia(sessionId: string, videoBlob: Blob, audioBlob: Blob) {
  const formData = new FormData();
  formData.append("session_id", sessionId);
  formData.append("video", new File([videoBlob], "interview_video.webm", { type: videoBlob.type || "video/webm" }));
  formData.append("audio", new File([audioBlob], "interview_audio.webm", { type: audioBlob.type || "audio/webm" }));

  const res = await fetch(`${API}/session-media`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }));
    throw new Error(err.detail || `HTTP ${res.status}`);
  }
  return res.json();
}

export async function getFinalResults(sessionId: string) {
  const res = await fetch(`${API}/final-results/${encodeURIComponent(sessionId)}`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }));
    throw new Error(err.detail || `HTTP ${res.status}`);
  }
  return res.json();
}
