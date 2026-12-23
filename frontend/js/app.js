import { agentApi, authApi } from "./api.js";
import { renderChat, renderLoading, renderLogin } from "./views.js";

const root = document.getElementById("app");

const createAgentState = () => ({
  messages: [],
  error: "",
  pending: false,
});

const createPromptState = () => ({
  value: "",
  loading: false,
  pending: false,
  error: "",
  saved: false,
});

const state = {
  booting: true,
  user: null,
  login: { username: "", error: "", pending: false },
  agent: createAgentState(),
  prompt: createPromptState(),
};

function canManagePrompt() {
  return Boolean(
    state.user && (state.user.permissions || []).includes("agent_prompt:manage"),
  );
}

function scrollChatToBottom() {
  const box = document.getElementById("agent-messages");
  if (box) {
    box.scrollTop = box.scrollHeight;
  }
}

function focusAgentInput() {
  const input = document.getElementById("agent-message");
  if (input && !input.disabled) {
    input.focus();
  }
}

function render() {
  if (state.booting) {
    root.innerHTML = renderLoading();
    return;
  }
  if (!state.user) {
    root.innerHTML = renderLogin(state.login);
    return;
  }
  root.innerHTML = renderChat({
    user: state.user,
    agent: state.agent,
    prompt: state.prompt,
  });
  scrollChatToBottom();
  focusAgentInput();
}

function resetToLogin(message = "") {
  state.booting = false;
  state.user = null;
  state.login = { username: "", error: message, pending: false };
  state.agent = createAgentState();
  state.prompt = createPromptState();
  render();
}

async function loadManagerPrompt() {
  if (!canManagePrompt()) {
    return;
  }
  state.prompt = { ...createPromptState(), loading: true };
  render();
  try {
    const result = await agentApi.getPrompt();
    if (!canManagePrompt()) {
      return;
    }
    state.prompt = {
      ...createPromptState(),
      value: result.prompt || "",
    };
  } catch (error) {
    if (error.status === 401) {
      resetToLogin("نشست شما منقضی شده است. دوباره وارد شوید.");
      return;
    }
    if (!canManagePrompt()) {
      return;
    }
    state.prompt = {
      ...createPromptState(),
      error: error.message || "بارگذاری دستور دستیار ناموفق بود.",
    };
  }
  render();
}

async function handlePromptSave(form) {
  if (state.prompt.pending) {
    return;
  }
  const value = form.elements.prompt.value;
  state.prompt = {
    ...state.prompt,
    value,
    pending: true,
    error: "",
    saved: false,
  };
  render();
  try {
    const result = await agentApi.updatePrompt(value);
    if (!canManagePrompt()) {
      return;
    }
    state.prompt = {
      ...state.prompt,
      value: result.prompt || "",
      pending: false,
      error: "",
      saved: true,
    };
  } catch (error) {
    if (error.status === 401) {
      resetToLogin("نشست شما منقضی شده است. دوباره وارد شوید.");
      return;
    }
    if (!canManagePrompt()) {
      return;
    }
    state.prompt = {
      ...state.prompt,
      pending: false,
      error: error.message || "ذخیره دستور دستیار ناموفق بود.",
      saved: false,
    };
  }
  render();
}

async function handleLogin(form) {
  if (state.login.pending) {
    return;
  }
  const username = form.elements.username.value.trim();
  const password = form.elements.password.value;
  if (!username || !password) {
    state.login = {
      username,
      error: "نام کاربری و گذرواژه را وارد کنید.",
      pending: false,
    };
    render();
    return;
  }

  state.login = { username, error: "", pending: true };
  render();
  try {
    state.user = await authApi.login(username, password);
    state.login = { username: "", error: "", pending: false };
    state.agent = createAgentState();
    state.prompt = createPromptState();
    render();
    await loadManagerPrompt();
  } catch (error) {
    state.login = {
      username,
      error: error.message || "ورود ناموفق بود.",
      pending: false,
    };
    render();
  }
}

async function handleLogout() {
  try {
    await authApi.logout();
  } catch {
    // The local session is cleared regardless; the server cookie is HttpOnly.
  }
  resetToLogin();
}

async function handleAgentAsk(form) {
  if (state.agent.pending) {
    return;
  }
  const message = form.elements.message.value.trim();
  if (!message) {
    state.agent = {
      ...state.agent,
      error: "پیام خود را وارد کنید.",
    };
    render();
    return;
  }

  const history = state.agent.messages.map(({ role, content }) => ({
    role,
    content,
  }));
  const messages = [...state.agent.messages, { role: "user", content: message }];
  state.agent = { messages, error: "", pending: true };
  render();
  try {
    const result = await agentApi.ask(message, history);
    state.agent = {
      messages: [
        ...messages,
        {
          role: "assistant",
          content: result.reply,
          sources: result.sources || [],
          tool_calls: result.tool_calls || [],
        },
      ],
      error: "",
      pending: false,
    };
  } catch (error) {
    if (error.status === 401) {
      resetToLogin("نشست شما منقضی شده است. دوباره وارد شوید.");
      return;
    }
    state.agent = {
      messages,
      error: error.message || "ارتباط با دستیار ناموفق بود.",
      pending: false,
    };
  }
  render();
}

root.addEventListener("submit", (event) => {
  if (event.target.id === "login-form") {
    event.preventDefault();
    handleLogin(event.target);
  } else if (event.target.id === "agent-form") {
    event.preventDefault();
    handleAgentAsk(event.target);
  } else if (event.target.id === "agent-prompt-form") {
    event.preventDefault();
    handlePromptSave(event.target);
  }
});

root.addEventListener("keydown", (event) => {
  if (
    event.target.id === "agent-message" &&
    event.key === "Enter" &&
    !event.shiftKey &&
    !event.isComposing
  ) {
    event.preventDefault();
    const form = document.getElementById("agent-form");
    if (form) {
      form.requestSubmit();
    }
  }
});

root.addEventListener("click", (event) => {
  const demoButton = event.target.closest("[data-demo-username]");
  if (demoButton) {
    const form = document.getElementById("login-form");
    if (!form) {
      return;
    }
    form.elements.username.value = demoButton.dataset.demoUsername;
    form.elements.password.value = demoButton.dataset.demoPassword;
    const errorBox = form.querySelector(".form-error");
    if (errorBox) {
      errorBox.remove();
    }
    form.elements.password.focus();
    return;
  }

  if (event.target.closest("#logout-button")) {
    handleLogout();
    return;
  }

  const suggestion = event.target.closest("[data-agent-suggestion]");
  if (suggestion && !state.agent.pending) {
    const input = document.getElementById("agent-message");
    if (!input) {
      return;
    }
    input.value = suggestion.dataset.agentSuggestion;
    const form = document.getElementById("agent-form");
    if (form) {
      form.requestSubmit();
    }
  }
});

async function boot() {
  render();
  try {
    state.user = await authApi.me();
    state.booting = false;
    render();
    await loadManagerPrompt();
  } catch (error) {
    const message =
      error.status && error.status !== 401 ? error.message : "";
    resetToLogin(message);
  }
}

boot();
