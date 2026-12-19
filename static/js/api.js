/* Clean API client for GCC FIND GOODS */
window.API = {
  getToken() {
    return localStorage.getItem("bd_token") || "";
  },
  setToken(token) {
    if (token) localStorage.setItem("bd_token", token);
    else localStorage.removeItem("bd_token");
  },
  async request(path, options = {}) {
    const headers = options.headers ? { ...options.headers } : {};
    const token = this.getToken();
    if (token) headers["Authorization"] = `Bearer ${token}`;
    if (!(options.body instanceof FormData) && !headers["Content-Type"]) {
      headers["Content-Type"] = "application/json";
    }
    const resp = await fetch(path, { ...options, headers });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      throw new Error(data.detail || `Request failed (${resp.status})`);
    }
    return data;
  },
  get(path) {
    return this.request(path, { method: "GET" });
  },
  post(path, body) {
    return this.request(path, {
      method: "POST",
      body: body instanceof FormData ? body : JSON.stringify(body || {}),
    });
  },
  put(path, body) {
    return this.request(path, {
      method: "PUT",
      body: JSON.stringify(body || {}),
    });
  },
  del(path) {
    return this.request(path, { method: "DELETE" });
  },
};
