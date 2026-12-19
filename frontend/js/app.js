import { authApi, overviewApi } from "./api.js";
import { renderDashboard, renderLoading, renderLogin } from "./views.js";

const root = document.getElementById("app");

const state = {
  booting: true,
  user: null,
  overview: null,
  overviewError: null,
  login: { username: "", error: "", pending: false },
};

function render() {
  if (state.booting) {
    root.innerHTML = renderLoading();
    return;
  }
  if (!state.user) {
    root.innerHTML = renderLogin(state.login);
    return;
  }
  root.innerHTML = renderDashboard({
    user: state.user,
    overview: state.overview,
    overviewError: state.overviewError,
  });
}

function resetToLogin(message = "") {
  state.booting = false;
  state.user = null;
  state.overview = null;
  state.overviewError = null;
  state.login = { username: "", error: message, pending: false };
  render();
}

async function loadOverview() {
  state.overview = null;
  state.overviewError = null;
  render();
  try {
    state.overview = await overviewApi.get();
  } catch (error) {
    if (error.status === 401) {
      resetToLogin("نشست شما منقضی شده است. دوباره وارد شوید.");
      return;
    }
    state.overviewError = error.message || "دریافت اطلاعات شعبه ناموفق بود.";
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
    render();
    await loadOverview();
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

root.addEventListener("submit", (event) => {
  if (event.target.id === "login-form") {
    event.preventDefault();
    handleLogin(event.target);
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

  if (event.target.closest("#retry-overview")) {
    loadOverview();
  }
});

async function boot() {
  render();
  try {
    state.user = await authApi.me();
    state.booting = false;
    render();
    await loadOverview();
  } catch (error) {
    const message =
      error.status && error.status !== 401 ? error.message : "";
    resetToLogin(message);
  }
}

boot();
