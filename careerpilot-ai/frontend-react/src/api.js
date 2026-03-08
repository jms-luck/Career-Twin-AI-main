export const API_BASE = "http://127.0.0.1:8010";

export async function postJSON(path, payload) {
  const response = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    throw new Error(await response.text());
  }
  return response.json();
}

export async function uploadResume(file) {
  const fd = new FormData();
  fd.append("file", file);
  const response = await fetch(`${API_BASE}/resume/upload-analyze`, {
    method: "POST",
    body: fd,
  });
  if (!response.ok) {
    throw new Error(await response.text());
  }
  return response.json();
}
