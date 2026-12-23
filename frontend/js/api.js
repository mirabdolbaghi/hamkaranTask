export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function extractMessage(data) {
  if (data && typeof data.detail === "string") {
    return data.detail;
  }
  if (data && Array.isArray(data.detail)) {
    return "اطلاعات ورودی نامعتبر است.";
  }
  return "خطای غیرمنتظره در ارتباط با سرور رخ داد.";
}

async function request(path, { method = "GET", body } = {}) {
  const options = {
    method,
    credentials: "same-origin",
    headers: { Accept: "application/json" },
  };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new ApiError(0, "ارتباط با سرور برقرار نشد. اتصال خود را بررسی کنید.");
  }

  if (response.status === 204) {
    return null;
  }

  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(response.status, extractMessage(data));
  }
  return data;
}

export const authApi = {
  login: (username, password) =>
    request("/api/auth/login", { method: "POST", body: { username, password } }),
  logout: () => request("/api/auth/logout", { method: "POST" }),
  me: () => request("/api/auth/me"),
};

export const agentApi = {
  ask: (message, history = [], { systemPrompt } = {}) =>
    request("/api/assistant/agent", {
      method: "POST",
      body: {
        message,
        history,
        ...(systemPrompt ? { system_prompt: systemPrompt } : {}),
      },
    }),
  getPrompt: () => request("/api/assistant/prompt"),
  updatePrompt: (prompt) =>
    request("/api/assistant/prompt", {
      method: "PUT",
      body: { prompt },
    }),
};
