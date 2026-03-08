import type { CodingInsights, LoginPayload, RegisterPayload, ResumeItem, UpdateProfilePayload, User } from "../types/auth";

const API = (import.meta.env.VITE_AUTH_API_BASE as string | undefined)?.trim() || "http://127.0.0.1:8002/api/auth";

export async function loginUser(payload: LoginPayload): Promise<{ token: string; user: User }> {
  const res = await fetch(`${API}/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Login failed" }));
    throw new Error(err.detail || "Login failed");
  }
  return res.json();
}

export async function registerUser(payload: RegisterPayload): Promise<{ token: string; user: User }> {
  const res = await fetch(`${API}/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Registration failed" }));
    throw new Error(err.detail || "Registration failed");
  }
  return res.json();
}

export async function fetchMe(token: string): Promise<User> {
  const res = await fetch(`${API}/me`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error("Session expired");
  return res.json();
}

export async function logoutUser(token: string): Promise<void> {
  await fetch(`${API}/logout`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
  }).catch(() => { /* ignore errors — token is cleared client-side regardless */ });
}

export async function updateProfileUser(token: string, payload: UpdateProfilePayload): Promise<User> {
  const res = await fetch(`${API}/profile`, {
    method: "PUT",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Profile update failed" }));
    throw new Error(err.detail || "Profile update failed");
  }
  return res.json();
}

export async function listUserResumes(token: string): Promise<ResumeItem[]> {
  const res = await fetch(`${API}/resumes`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Failed to fetch resumes" }));
    throw new Error(err.detail || "Failed to fetch resumes");
  }
  return res.json();
}

export async function uploadUserResume(token: string, file: File): Promise<ResumeItem> {
  const formData = new FormData();
  formData.append("resume", file);

  const res = await fetch(`${API}/resumes`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
    },
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Failed to upload resume" }));
    throw new Error(err.detail || "Failed to upload resume");
  }
  return res.json();
}

export async function getCodingInsights(token: string): Promise<CodingInsights> {
  const res = await fetch(`${API}/coding-insights`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Failed to fetch coding insights" }));
    throw new Error(err.detail || "Failed to fetch coding insights");
  }
  return res.json();
}
