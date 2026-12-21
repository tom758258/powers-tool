export async function fetchJson(url, options = {}) {
  const response = await fetch(url, { headers: { "Content-Type": "application/json" }, ...options });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const error = new Error(payload?.detail || (payload ? JSON.stringify(payload) : response.statusText));
    error.status = response.status;
    throw error;
  }
  return response.json();
}
