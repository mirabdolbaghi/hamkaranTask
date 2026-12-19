import {
  DEMO_ACCOUNTS,
  PERMISSION_LABELS,
  escapeHtml,
  formatNumber,
  formatRial,
} from "./ui.js";

export function renderLoading() {
  return `
    <div class="center-screen">
      <div class="loader" aria-label="در حال بارگذاری"></div>
      <p class="muted">در حال بارگذاری سامانه…</p>
    </div>`;
}

export function renderLogin({ username = "", error = "", pending = false } = {}) {
  const disabled = pending ? "disabled" : "";
  const demoButtons = DEMO_ACCOUNTS.map(
    (account) => `
      <button
        type="button"
        class="demo-account"
        data-demo-username="${escapeHtml(account.username)}"
        data-demo-password="${escapeHtml(account.password)}"
        ${disabled}
      >
        <span class="demo-account__title">${escapeHtml(account.label)} · ${escapeHtml(account.role)}</span>
        <span class="demo-account__meta">${escapeHtml(account.username)} / ${escapeHtml(account.password)}</span>
      </button>`,
  ).join("");

  return `
    <main class="auth-layout">
      <section class="brand-panel" aria-label="معرفی سامانه">
        <div class="brand-panel__top">
          <span class="brand-mark">ر</span>
          <span class="brand-name">راهکار ابری</span>
        </div>
        <div class="brand-panel__body">
          <p class="eyebrow eyebrow--light">دستیار تحلیل کسب‌وکار</p>
          <h1>تصمیم‌های دقیق‌تر،<br>با داده‌های شعبه شما</h1>
          <p class="brand-panel__text">
            سامانه ERP راهکار ابری با کنترل دسترسی مبتنی بر نقش و شعبه، فقط داده‌های مجاز شما را نمایش می‌دهد.
          </p>
          <ul class="feature-list">
            <li>دسترسی کنترل‌شده بر اساس نقش سازمانی</li>
            <li>محدودسازی داده‌ها به شعبه کاربر</li>
            <li>نشست امن با کوکی HttpOnly</li>
          </ul>
        </div>
        <p class="brand-panel__foot">نسخه آزمایشی · داده‌های ساختگی</p>
      </section>

      <section class="login-panel">
        <div class="login-card">
          <div class="login-card__head">
            <p class="eyebrow">ورود کاربران</p>
            <h2>به حساب خود وارد شوید</h2>
            <p class="muted">نام کاربری و گذرواژه سازمانی خود را وارد کنید.</p>
          </div>

          <form id="login-form" novalidate>
            <div class="field">
              <label for="username">نام کاربری</label>
              <input
                id="username"
                name="username"
                type="text"
                autocomplete="username"
                value="${escapeHtml(username)}"
                ${disabled}
                required
              >
            </div>
            <div class="field">
              <label for="password">گذرواژه</label>
              <input
                id="password"
                name="password"
                type="password"
                autocomplete="current-password"
                ${disabled}
                required
              >
            </div>
            ${error ? `<p class="form-error" role="alert">${escapeHtml(error)}</p>` : ""}
            <button type="submit" class="btn btn--primary btn--block" ${disabled}>
              ${pending ? "در حال ورود…" : "ورود به سامانه"}
            </button>
          </form>

          <div class="demo-box">
            <h3>حساب‌های آزمایشی</h3>
            <p class="muted">برای پر شدن خودکار فرم، روی هر حساب کلیک کنید.</p>
            <div class="demo-list">${demoButtons}</div>
          </div>
        </div>
      </section>
    </main>`;
}

function statCard(label, value, hint, extraClass = "") {
  return `
    <article class="stat-card ${extraClass}">
      <p class="stat-card__label">${escapeHtml(label)}</p>
      <p class="stat-card__value">${escapeHtml(value)}</p>
      <p class="stat-card__hint">${escapeHtml(hint)}</p>
    </article>`;
}

function renderOverview(overview, overviewError) {
  if (overview) {
    return `
      <div class="stats-grid">
        ${statCard("مشتریان شعبه", formatNumber(overview.customers_count), `شعبه ${overview.branch}`)}
        ${statCard("فاکتورهای قطعی", formatNumber(overview.posted_invoices_count), "در کل دوره")}
        ${statCard("خدمات فعال", formatNumber(overview.active_services_count), "قابل عرضه در سامانه")}
        ${statCard(
          "فروش خالص ثبت‌شده",
          formatRial(overview.net_sales_rial),
          "کل دوره · فقط فاکتورهای قطعی",
          "stat-card--accent",
        )}
      </div>`;
  }
  if (overviewError) {
    return `
      <div class="alert alert--error" role="alert">
        <span>${escapeHtml(overviewError)}</span>
        <button type="button" class="btn btn--ghost" id="retry-overview">تلاش مجدد</button>
      </div>`;
  }
  return `
    <div class="stats-grid" aria-label="در حال بارگذاری آمار">
      <div class="stat-card stat-card--skeleton"></div>
      <div class="stat-card stat-card--skeleton"></div>
      <div class="stat-card stat-card--skeleton"></div>
      <div class="stat-card stat-card--skeleton"></div>
    </div>`;
}

export function renderDashboard({ user, overview, overviewError }) {
  const canManageProformas = user.permissions.includes("proformas:manage");
  const permissions = user.permissions
    .map((permission) => `<li>${escapeHtml(PERMISSION_LABELS[permission] || permission)}</li>`)
    .join("");

  return `
    <div class="dashboard">
      <header class="topbar">
        <div class="brand">
          <span class="brand-mark brand-mark--small">ر</span>
          <span class="brand-name">راهکار ابری</span>
        </div>
        <div class="topbar__user">
          <div class="avatar" aria-hidden="true">${escapeHtml(user.display_name.slice(0, 1))}</div>
          <div class="topbar__identity">
            <strong>${escapeHtml(user.display_name)}</strong>
            <span class="muted">${escapeHtml(user.role_label)} · شعبه ${escapeHtml(user.branch)}</span>
          </div>
          <button type="button" class="btn btn--ghost" id="logout-button">خروج</button>
        </div>
      </header>

      <main class="content">
        <section class="welcome">
          <div>
            <p class="eyebrow eyebrow--light">پنل کاربری</p>
            <h1>خوش آمدید، ${escapeHtml(user.display_name)}</h1>
            <p class="welcome__text">
              دسترسی شما به داده‌های شعبه <strong>${escapeHtml(user.branch)}</strong> محدود است.
              نقش شما: <strong>${escapeHtml(user.role_label)}</strong>.
            </p>
          </div>
          <div class="welcome__tags">
            <span class="badge badge--on-dark">${escapeHtml(user.role_label)}</span>
            <span class="badge badge--on-dark">شعبه ${escapeHtml(user.branch)}</span>
          </div>
        </section>

        <section aria-labelledby="overview-title">
          <div class="section-head">
            <h2 id="overview-title">نمای کلی شعبه</h2>
            <span class="muted">کاربر ${escapeHtml(user.username)}</span>
          </div>
          ${renderOverview(overview, overviewError)}
        </section>

        <section aria-labelledby="capabilities-title">
          <div class="section-head">
            <h2 id="capabilities-title">قابلیت‌های نقش شما</h2>
          </div>
          <div class="capability-grid">
            <article class="capability-card">
              <span class="badge badge--ok">فعال</span>
              <h3>گزارش‌های شعبه</h3>
              <p>مشاهده شاخص‌ها و گزارش‌های عملکرد شعبه ${escapeHtml(user.branch)}.</p>
            </article>
            <article class="capability-card ${canManageProformas ? "" : "capability-card--locked"}">
              <span class="badge ${canManageProformas ? "badge--ok" : "badge--muted"}">
                ${canManageProformas ? "فعال" : "فقط کارشناس فروش"}
              </span>
              <h3>مدیریت پیش‌فاکتور</h3>
              <p>
                ${
                  canManageProformas
                    ? "ثبت و ابطال پیش‌فاکتور برای مشتریان همین شعبه."
                    : "نقش تحلیلگر فقط مجاز به مشاهده گزارش‌ها است."
                }
              </p>
            </article>
          </div>
          <div class="permissions-box">
            <h3>مجوزهای فعال</h3>
            <ul class="permission-list">${permissions}</ul>
          </div>
        </section>
      </main>
    </div>`;
}
