const BASE_URL = import.meta.env.VITE_API_URL || '/api';

async function request(path, options = {}) {
  const res = await fetch(`${BASE_URL}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status} ${res.statusText}${text ? `: ${text}` : ''}`);
  }
  return res.json();
}

export const api = {
  health: () => request('/health'),
  config: () => request('/config'),
  simulate: (weather_mode) =>
    request('/simulate', { method: 'POST', body: JSON.stringify({ weather_mode }) }),
  evaluate: (weather_mode) =>
    request('/evaluate', { method: 'POST', body: JSON.stringify({ weather_mode }) }),
  askPolicy: (question, use_llm) =>
    request('/policy/ask', { method: 'POST', body: JSON.stringify({ question, use_llm }) }),
  parsePreferences: (payload) =>
    request('/household/preferences', { method: 'POST', body: JSON.stringify(payload) }),
};
