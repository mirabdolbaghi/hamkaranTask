export function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

const numberFormatter = new Intl.NumberFormat("fa-IR");

export function formatNumber(value) {
  return numberFormatter.format(Number(value ?? 0));
}

export function formatRial(value) {
  return `${formatNumber(value)} ریال`;
}

export const PERMISSION_LABELS = {
  "reports:read": "مشاهده گزارش‌های شعبه",
  "proformas:manage": "مدیریت پیش‌فاکتور",
  "agent_prompt:manage": "مدیریت دستور دستیار",
};

// Demo-only accounts for the training environment. Passwords are documented in README.
export const DEMO_ACCOUNTS = [
  {
    username: "user1",
    password: "demo1-erp",
    label: "کاربر ۱",
    role: "کارشناس فروش تهران",
  },
  {
    username: "user2",
    password: "demo2-erp",
    label: "کاربر ۲",
    role: "تحلیلگر تهران",
  },
  {
    username: "user3",
    password: "demo3-erp",
    label: "کاربر ۳",
    role: "کارشناس فروش اصفهان",
  },
  {
    username: "user4",
    password: "demo4-erp",
    label: "کاربر ۴",
    role: "مدیر تهران",
  },
];
