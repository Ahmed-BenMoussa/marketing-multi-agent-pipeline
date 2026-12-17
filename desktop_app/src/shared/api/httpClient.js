// Central fetch wrapper. Every feature's api.js file imports this instead
// of calling fetch() directly -- one place to change base URL, headers,
// or error handling for the whole app.

import { API_BASE_URL } from "../config";

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });

  if (!response.ok) {
    const body = await response.text();
    throw new Error(`API error ${response.status}: ${body}`);
  }

  return response.json();
}

export const httpClient = {
  get: (path) => request(path, { method: "GET" }),
  post: (path, data) => request(path, { method: "POST", body: JSON.stringify(data) }),
  delete: (path) => request(path, { method: "DELETE" }),
};
