import {
  DEMO_ACCOUNTS,
  escapeHtml,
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
            سامانه ERP راهکار ابری با کنترل دسترسی مبتنی بر نقش و شعبه، فقط داده‌های مجاز شما را در اختیار دستیار هوشمند قرار می‌دهد.
          </p>
          <ul class="feature-list">
            <li>گفتگو با عامل هوش مصنوعی برای گزارش‌ها و سیاست‌ها</li>
            <li>ثبت، ویرایش و ابطال فاکتور با تعداد و تخفیف</li>
            <li>مدیریت مشتریان با محدودسازی به شعبه کاربر</li>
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

function renderKnowledgeSources(sources) {
  if (!sources.length) {
    return "";
  }
  const items = sources
    .map((source) => {
      const validity = source.valid_from
        ? `معتبر از ${source.valid_from}`
        : "";
      return `
        <article class="knowledge-source">
          <div class="knowledge-source__head">
            <strong>${escapeHtml(source.document_id)}</strong>
            <span>${escapeHtml(source.title)}</span>
          </div>
          ${validity ? `<p class="muted">${escapeHtml(validity)}</p>` : ""}
          <p class="knowledge-source__content">${escapeHtml(source.body)}</p>
          <span class="badge badge--ok">شباهت ${escapeHtml((source.score * 100).toFixed(1))}٪</span>
        </article>`;
    })
    .join("");

  return `
    <div class="knowledge-sources">
      <h3>منابع بازیابی‌شده از دانش سازمانی</h3>
      <div class="knowledge-source-list">${items}</div>
    </div>`;
}

function renderAgentMessage(message) {
  if (message.role === "user") {
    return `
      <article class="agent-message agent-message--user">
        <span class="agent-message__role">شما</span>
        <p class="agent-message__text">${escapeHtml(message.content).replaceAll("\n", "<br>")}</p>
      </article>`;
  }
  const toolCalls = (message.tool_calls || [])
    .map(
      (trace) => `
        <span class="badge ${trace.ok ? "badge--ok" : "badge--muted"}" title="${escapeHtml(trace.name)}">
          ${escapeHtml(trace.name)}${trace.ok ? "" : " · خطا"}
        </span>`,
    )
    .join("");
  return `
    <article class="agent-message agent-message--assistant">
      <span class="agent-message__role">دستیار</span>
      <p class="agent-message__text">${escapeHtml(message.content).replaceAll("\n", "<br>")}</p>
      ${toolCalls ? `<div class="agent-message__tools">${toolCalls}</div>` : ""}
      ${renderKnowledgeSources(message.sources || [])}
    </article>`;
}
const services = ['اشتراک منابع انسانی','استقرار سامانه','روز کارشناسی','آموزش کاربران','پشتیبانی ویژه','انتقال داده',
'روز کارشناسی','اتصال به سامانه‌های دیگر','پشتیبانی نسخه قدیمی']
const random = Math.floor(Math.random() * services.length);
const SUGGESTIONS = [
  "سقف تخفیف مشتری طلایی چند درصد است؟",
  "فروش خالص آذر ماه ۱۴۰۵ شعبه من را گزارش کن",
  "تعداد مشتریان فعال را بگو",
  "برای آریا گستر، اشتراک مالی ۵ کاربر برای ۲ ماه با ۱۰ درصد تخفیف می‌خوام",
  "سقف تخفیف مشتری طلایی در سال۲۰۲۵چقدر بود؟",
  "فروش خالص را در بازهٔ تابستان ۱۴۰۵ خدمت، "+services[random]+" چقدر است?",
  "سه خدمت برتر را بر اساس فروش خالص ماه  گذشته",
  " مشتریان دارای بدهی معوق و ماندهٔ معوق هر کدام را، از ۳ ماه پیش محاسبه کن.",
  "فروش خالص دو ماه گذشته را با هم مقایسه کن",
  "سابقهٔ خرید یک مشتری را در بازهٔ مشخص، شامل تاریخ، خدمت"
];

function renderManagerPrompt(prompt = {}) {
  const {
    value = "",
    loading = false,
    pending = false,
    error = "",
    saved = false,
  } = prompt;
  const disabled = pending || loading ? "disabled" : "";

  return `
    <section class="manager-prompt" aria-labelledby="manager-prompt-title">
      <div class="manager-prompt__head">
        <div>
          <p class="eyebrow">ویژه مدیر</p>
          <h2 id="manager-prompt-title">دستور دستیار</h2>
        </div>
        <span class="badge badge--ok">کنترل رفتار عامل</span>
      </div>
      <p class="muted">
        این دستور برای همه گفتگوهای دستیار اعمال می‌شود؛ قواعد امنیتی و
        جداسازی شعبه همچنان پابرجاست.
      </p>
      <form id="agent-prompt-form" class="manager-prompt__form">
        <label for="agent-prompt">دستور مدیر</label>
        <textarea
          id="agent-prompt"
          name="prompt"
          rows="4"
          maxlength="4000"
          placeholder="مثلاً: پاسخ‌ها را کوتاه و همراه با خلاصه مدیریتی بنویس…"
          ${disabled}
        >${escapeHtml(value)}</textarea>
        <div class="manager-prompt__actions">
          <button type="submit" class="btn btn--primary" ${disabled}>
            ${pending ? "در حال ذخیره…" : "ذخیره دستور"}
          </button>
          ${saved ? `<span class="manager-prompt__saved" role="status">ذخیره شد.</span>` : ""}
        </div>
      </form>
      ${error ? `<p class="form-error" role="alert">${escapeHtml(error)}</p>` : ""}
    </section>`;
}

export function renderChat({ user, agent = {}, prompt = {} }) {
  const { messages = [], error = "", pending = false } = agent;
  const disabled = pending ? "disabled" : "";
  const canManagePrompt = (user.permissions || []).includes(
    "agent_prompt:manage",
  );

  const items = messages.map(renderAgentMessage).join("");
  const suggestionButtons = SUGGESTIONS.map(
    (text) => `
      <button type="button" class="chat-suggestion" data-agent-suggestion="${escapeHtml(text)}" ${disabled}>
        ${escapeHtml(text)}
      </button>`,
  ).join("");
  const emptyState = messages.length
    ? ""
    : `
      <div class="chat-empty">
        <p class="muted">
          درباره سیاست‌های سازمانی، گزارش‌های فروش، مشتریان و فاکتورهای شعبه
          <strong>${escapeHtml(user.branch)}</strong> بپرسید.
        </p>
      </div>`;
  const typing = pending
    ? `
      <article class="agent-message agent-message--assistant agent-message--typing" role="status">
        <span class="agent-message__role">دستیار</span>
        <p class="agent-message__text">در حال بررسی و اجرای ابزارها…</p>
      </article>`
    : "";

  return `
    <div class="chat-shell">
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

      <main class="chat-main">
        <section class="chat-intro">
          <p class="eyebrow">دستیار هوشمند سازمانی</p>
          <h1>سلام، ${escapeHtml(user.display_name)}</h1>
          <p class="muted">
            دانش سازمانی، گزارش‌های شعبه و مدیریت مشتری/فاکتور از طریق گفتگو در اختیار شماست.
          </p>
        </section>

        ${canManagePrompt ? renderManagerPrompt(prompt) : ""}

        <section class="chat-panel" aria-labelledby="chat-title">
          <h2 id="chat-title" class="sr-only">گفتگو با دستیار</h2>
          <div
            class="chat-messages"
            id="agent-messages"
            role="log"
            aria-live="polite"
            aria-label="پیام‌های گفتگو"
          >
            ${emptyState}
            ${items}
            ${typing}
          </div>

          <div class="chat-suggestions chat-suggestions--input" aria-label="پیشنهادهای پرسش">
            ${suggestionButtons}
          </div>

          <form id="agent-form" class="chat-form">
            <label for="agent-message" class="sr-only">پیام شما</label>
            <textarea
              id="agent-message"
              name="message"
              rows="1"
              maxlength="4000"
              placeholder="پیام خود را بنویسید…"
              ${disabled}
            ></textarea>
            <button type="submit" class="btn btn--primary" ${disabled}>
              ${pending ? "در حال پردازش…" : "ارسال"}
            </button>
          </form>
          <p class="chat-hint muted">Enter برای ارسال · Shift+Enter برای خط جدید</p>
          ${error ? `<p class="form-error" role="alert">${escapeHtml(error)}</p>` : ""}
        </section>
      </main>
    </div>`;
}
