export interface DemoRequestPayload {
  name: string;
  email: string;
  company: string;
  message?: string;
}

const API_BASE = import.meta.env.VITE_API_BASE ?? "http://localhost:8000";

export async function submitDemoRequest(payload: DemoRequestPayload) {
  const res = await fetch(`${API_BASE}/api/schedule-demo`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail ?? `Request failed with status ${res.status}`);
  }
  return res.json();
}
