const API_BASE = import.meta.env.VITE_API_BASE || '';

async function request(path, { method = 'GET', token, body } = {}) {
  const headers = {};
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (token) headers['Authorization'] = `Bearer ${token}`;

  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  const text = await res.text();
  let data;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { detail: text };
  }

  if (!res.ok) {
    const detail =
      typeof data?.detail === 'string'
        ? data.detail
        : data?.detail?.message || data?.message || `HTTP ${res.status}`;
    const err = new Error(detail);
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

/**
 * Authenticated SSE parser supporting both POST (/api/chat/stream)
 * and GET (/api/orders/{id}/stream) with Bearer tokens.
 */
export async function streamSSE(path, { method = 'POST', token, body, signal, onEvent }) {
  const headers = { Accept: 'text/event-stream' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (token) headers['Authorization'] = `Bearer ${token}`;

  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
    signal,
  });

  if (!res.ok) {
    const errText = await res.text();
    throw new Error(errText || `Stream failed (${res.status})`);
  }
  if (!res.body) {
    throw new Error('Streaming response body is unavailable in this browser.');
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';

  const dispatchBlock = (block) => {
    const trimmed = block.trim();
    if (!trimmed) return;
    let eventName = 'message';
    const dataLines = [];
    for (const line of trimmed.split(/\r?\n/)) {
      if (line.startsWith('event:')) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trim());
      }
    }
    if (!dataLines.length) return;
    const raw = dataLines.join('\n');
    try {
      onEvent(eventName, JSON.parse(raw));
    } catch {
      onEvent(eventName, { raw });
    }
  };

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split(/\r?\n\r?\n/);
    buffer = parts.pop() || '';
    for (const part of parts) {
      dispatchBlock(part);
    }
  }
  if (buffer.trim()) dispatchBlock(buffer);
}

export const api = {
  signup: (payload) => request('/api/auth/signup', { method: 'POST', body: payload }),
  login: (payload) => request('/api/auth/login', { method: 'POST', body: payload }),
  evalToken: (payload) => request('/api/eval/token', { method: 'POST', body: payload }),
  getMe: (token) => request('/api/auth/me', { token }),
  updateProfile: (token, payload) =>
    request('/api/auth/profile', { method: 'PATCH', token, body: payload }),

  getCart: (token) => request('/api/cart', { token }),
  updateCartItem: (token, payload) =>
    request('/api/cart/items', { method: 'POST', token, body: payload }),
  clearCart: (token) => request('/api/cart', { method: 'DELETE', token }),

  listOrders: (token) => request('/api/orders', { token }),
  cancelOrder: (token, orderId, reason = 'Cancelled by user') =>
    request(`/api/orders/${orderId}/cancel`, {
      method: 'POST',
      token,
      body: { reason },
    }),

  resetChat: (token, sessionId) =>
    request(`/api/chat/${sessionId}`, { method: 'DELETE', token }),
};

export const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune'];
export const DIETS = ['veg', 'jain', 'eggetarian', 'nonveg'];
export const ALLERGENS = [
  'peanut',
  'dairy',
  'egg',
  'soy',
  'gluten',
  'shellfish',
  'tree_nut',
  'sesame',
];