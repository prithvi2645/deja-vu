const BASE = "/api";

async function call(path, options = {}) {
  const res = await fetch(BASE + path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail || detail;
    } catch {
      /* body wasn't json; keep the status text */
    }
    throw new Error(detail);
  }
  return res.json();
}

export const api = {
  health: () => call("/health"),
  list: (includeArchived = false) =>
    call(`/memories?include_archived=${includeArchived}`),
  capture: (body) =>
    call("/memories", { method: "POST", body: JSON.stringify(body) }),
  probe: (text, threshold) =>
    call("/probe", {
      method: "POST",
      body: JSON.stringify({ text, top_k: 3, threshold }),
    }),
  edit: (id, body) =>
    call(`/memories/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  remove: (id) => call(`/memories/${id}`, { method: "DELETE" }),
  confirm: (id) => call(`/memories/${id}/confirm`, { method: "POST" }),
  reject: (id) => call(`/memories/${id}/reject`, { method: "POST" }),
  advanceTime: (days) =>
    call(`/debug/advance-time?days=${days}`, { method: "POST" }),
  restore: () => call("/debug/restore", { method: "POST" }),
};
