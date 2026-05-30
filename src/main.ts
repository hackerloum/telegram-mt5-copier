import "../styles.css";

type Child = HTMLElement | string | number | null | undefined;

type Attributes = {
  className?: string;
  text?: string;
  href?: string;
  id?: string;
  ariaLabel?: string;
  ariaHidden?: string;
  ariaExpanded?: string;
  type?: string;
  src?: string;
  alt?: string;
};

const mailSubject = "Telegram to MT5 Copier";

const navItems = [
  ["How It Works", "#how-it-works"],
  ["Features", "#features"],
  ["Pricing", "#pricing"]
] as const;

const heroStats = [
  ["Multi-TP", "One order per target or TP1 only"],
  ["Entry Zones", "Waits for live bid or ask to qualify"],
  ["Risk First", "Demo mode, lot caps, kill switch"]
] as const;

const workflowSteps = [
  {
    number: "01",
    title: "Connect Telegram and MT5",
    body: "Authenticate Telegram with your API credentials, connect MT5, and confirm account status from the dashboard."
  },
  {
    number: "02",
    title: "Add signal channels",
    body: "Enable selected Telegram channels and apply channel-specific lot, TP, pending expiry, and trade-count rules."
  },
  {
    number: "03",
    title: "Parse and validate signals",
    body: "Supported GOLD and XAUUSD messages are parsed for direction, SL, TP levels, and optional entry ranges."
  },
  {
    number: "04",
    title: "Execute with protection",
    body: "Orders use live MT5 bid or ask prices, risk settings, duplicate protection, pending-entry waiting, and full logs."
  }
] as const;

const features = [
  ["Signal Parser", "Supports BUY and SELL formats for GOLD, XAUUSD, and XAU/USD with SL, TP, TP1-TP4, and entry ranges."],
  ["Risk Settings", "Set default lot, max lot, max open trades, daily loss limit, kill switch, and demo-only safeguards."],
  ["Pending Entries", "Signals with entry zones can wait until live market prices are inside the permitted range."],
  ["Position Tools", "Review open trades, close selected positions, close all positions, and move SL to breakeven."],
  ["Channel Profiles", "Use per-channel lot overrides, max trades per signal, TP mode, lot mode, and expiry settings."],
  ["Trial Summary", "Track daily, weekly, and monthly trial stats with MT5 history sync and channel performance insight."]
] as const;

const proofMetrics = [
  ["10009", "MT5 success retcode tracked in logs"],
  ["35 days", "MT5 deal history sync window"],
  ["3 sec", "Pending entry check interval"]
] as const;

const plans = [
  {
    name: "Starter",
    price: "$49",
    note: "For demo testing and a single trading setup.",
    cta: "Get Starter",
    featured: false,
    items: ["1 MT5 desktop setup", "Up to 3 Telegram channels", "Risk controls and signal logs", "Email support"]
  },
  {
    name: "Professional",
    price: "$99",
    note: "For active operators who need channel profiles and priority support.",
    cta: "Choose Professional",
    featured: true,
    items: ["1 MT5 desktop setup", "Up to 10 Telegram channels", "Channel lot and TP profiles", "Pending-entry automation", "Priority support"]
  },
  {
    name: "Business",
    price: "$249",
    note: "For teams that want assisted setup, monitoring, and customization.",
    cta: "Talk to Sales",
    featured: false,
    items: ["Multiple desktop setups", "Custom symbol mapping", "Installation assistance", "Private support channel"]
  }
] as const;

const faqs = [
  ["Is this a web trading terminal?", "No. The product is a Windows desktop app. This website is a marketing and pricing landing page for the app."],
  ["Does it guarantee profitable trades?", "No. It automates supported signal workflows only. Trading involves risk, and all testing should begin on demo accounts."],
  ["Which signals are supported?", "The current MVP supports BUY and SELL formats for GOLD and XAUUSD with required SL and TP values."],
  ["Can it run on a VPS?", "It can be prepared for a Windows VPS workflow, as long as MetaTrader 5 and Telegram authentication are configured."]
] as const;

function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  attrs: Attributes = {},
  ...children: Child[]
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);

  for (const [key, value] of Object.entries(attrs)) {
    if (value === undefined) continue;
    if (key === "className") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key === "ariaLabel") node.setAttribute("aria-label", value);
    else if (key === "ariaHidden") node.setAttribute("aria-hidden", value);
    else if (key === "ariaExpanded") node.setAttribute("aria-expanded", value);
    else node.setAttribute(key, value);
  }

  for (const child of children) {
    if (child === null || child === undefined) continue;
    node.append(child instanceof HTMLElement ? child : document.createTextNode(String(child)));
  }

  return node;
}

function sectionHeading(eyebrow: string, title: string, body?: string): HTMLElement {
  return el(
    "div",
    { className: "section-heading" },
    el("p", { className: "eyebrow", text: eyebrow }),
    el("h2", { text: title }),
    body ? el("p", { text: body }) : null
  );
}

function mailto(plan: string): string {
  return `mailto:sales@example.com?subject=${encodeURIComponent(`${plan} plan for ${mailSubject}`)}`;
}

function renderHeader(): HTMLElement {
  const nav = el(
    "nav",
    { className: "site-nav", ariaLabel: "Main navigation" },
    ...navItems.map(([label, href]) => el("a", { href, text: label })),
    el("a", { className: "nav-cta", href: "#pricing", text: "Choose Plan" })
  );

  const toggle = el(
    "button",
    { className: "nav-toggle", type: "button", ariaLabel: "Toggle navigation", ariaExpanded: "false" },
    el("span"),
    el("span"),
    el("span")
  );

  toggle.addEventListener("click", () => {
    const isOpen = nav.classList.toggle("is-open");
    toggle.setAttribute("aria-expanded", String(isOpen));
  });

  nav.addEventListener("click", (event) => {
    if (event.target instanceof HTMLAnchorElement) {
      nav.classList.remove("is-open");
      toggle.setAttribute("aria-expanded", "false");
    }
  });

  return el(
    "header",
    { className: "site-header" },
    el("a", { className: "brand", href: "#top", ariaLabel: "Telegram to MT5 Copier home" }, el("span", { className: "brand-mark", ariaHidden: "true", text: "T5" }), el("span", { text: "Telegram to MT5 Copier" })),
    toggle,
    nav
  );
}

function renderHero(): HTMLElement {
  const stats = el(
    "dl",
    { className: "hero-stats" },
    ...heroStats.map(([title, body]) => el("div", {}, el("dt", { text: title }), el("dd", { text: body })))
  );

  return el(
    "section",
    { className: "hero section-band" },
    el(
      "div",
      { className: "hero-copy" },
      el("p", { className: "eyebrow", text: "Demo-first Telegram signal automation for MT5" }),
      el("h1", { text: "Telegram to MT5 Copier" }),
      el("p", {
        className: "hero-text",
        text: "Monitor selected Telegram channels, parse supported BUY and SELL signals, validate entry zones, and send controlled market orders to MetaTrader 5 with logs, pending entries, and built-in risk limits."
      }),
      el("div", { className: "hero-actions", ariaLabel: "Primary actions" }, el("a", { className: "button button-primary", href: "#pricing", text: "View Pricing" }), el("a", { className: "button button-secondary", href: "#how-it-works", text: "See Workflow" })),
      stats
    ),
    el(
      "figure",
      { className: "hero-visual" },
      el("img", {
        src: "/assets/telegram-mt5-copier-hero.png",
        alt: "Desktop dashboard mockup for Telegram to MT5 Copier showing MT5 connection, Telegram connection, risk controls, signal log, open positions, and trial analytics."
      })
    )
  );
}

function renderTrustStrip(): HTMLElement {
  return el(
    "section",
    { className: "trust-strip", ariaLabel: "Product highlights" },
    ...["Windows desktop app", "Telethon monitoring", "MetaTrader 5 execution", "SQLite audit trail", "Trial analytics"].map((item) => el("span", { text: item }))
  );
}

function renderWorkflow(): HTMLElement {
  return el(
    "section",
    { className: "section", id: "how-it-works" },
    sectionHeading("Workflow", "From Telegram message to controlled MT5 execution.", "The copier is designed around a clear trading operations flow: connect, monitor, validate, execute, and review every result."),
    el(
      "div",
      { className: "workflow-grid" },
      ...workflowSteps.map((step) => el("article", { className: "workflow-step" }, el("span", { text: step.number }), el("h3", { text: step.title }), el("p", { text: step.body })))
    )
  );
}

function renderFeatures(): HTMLElement {
  return el(
    "section",
    { className: "section section-split", id: "features" },
    el(
      "div",
      { className: "feature-copy" },
      el("p", { className: "eyebrow", text: "What is included" }),
      el("h2", { text: "Built for signal copying with operational visibility." }),
      el("p", { text: "The app combines automation with controls that matter before any trade is sent. It keeps raw messages, parsed signals, live prices, validation outcomes, MT5 retcodes, tickets, and error reasons visible." }),
      el("a", { className: "text-link", href: "#pricing", text: "Compare plans" })
    ),
    el("div", { className: "feature-list" }, ...features.map(([title, body]) => el("article", {}, el("h3", { text: title }), el("p", { text: body }))))
  );
}

function renderProof(): HTMLElement {
  return el(
    "section",
    { className: "section proof-section" },
    el(
      "div",
      { className: "proof-panel" },
      el("p", { className: "eyebrow", text: "Safety posture" }),
      el("h2", { text: "Start on demo, review every result, then harden for production." }),
      el("p", { text: "This MVP is intentionally demo-first. Before trading real funds, configure broker-specific symbols, verify filling modes, expand grammar coverage, and test every signal provider with conservative limits." })
    ),
    el("div", { className: "proof-metrics", ariaLabel: "Safety controls" }, ...proofMetrics.map(([metric, body]) => el("div", {}, el("strong", { text: metric }), el("span", { text: body }))))
  );
}

function renderPricing(): HTMLElement {
  return el(
    "section",
    { className: "section", id: "pricing" },
    sectionHeading("Pricing", "Simple plans for testing, scaling, and managed deployment.", "Choose the package that matches how much setup and support you want around the copier."),
    el(
      "div",
      { className: "pricing-grid" },
      ...plans.map((plan) =>
        el(
          "article",
          { className: `price-card${plan.featured ? " featured" : ""}` },
          plan.featured ? el("p", { className: "plan-badge", text: "Most popular" }) : null,
          el("h3", { text: plan.name }),
          el("p", { className: "price" }, plan.price, el("span", { text: "/month" })),
          el("p", { className: "price-note", text: plan.note }),
          el("ul", {}, ...plan.items.map((item) => el("li", { text: item }))),
          el("a", { className: `button ${plan.featured ? "button-primary" : "button-secondary"}`, href: mailto(plan.name), text: plan.cta })
        )
      )
    )
  );
}

function renderFaq(): HTMLElement {
  return el(
    "section",
    { className: "section faq-section" },
    sectionHeading("Questions", "Important details before launch."),
    el("div", { className: "faq-grid" }, ...faqs.map(([question, answer]) => el("details", {}, el("summary", { text: question }), el("p", { text: answer }))))
  );
}

function renderCta(): HTMLElement {
  return el(
    "section",
    { className: "cta-section" },
    el("div", {}, el("p", { className: "eyebrow", text: "Ready for demo testing" }), el("h2", { text: "Launch with controls before you scale automation." })),
    el("a", { className: "button button-primary", href: `mailto:sales@example.com?subject=${encodeURIComponent(`${mailSubject} demo`)}`, text: "Request Access" })
  );
}

function renderFooter(): HTMLElement {
  return el(
    "footer",
    { className: "site-footer" },
    el("p", { text: `© ${new Date().getFullYear()} Telegram to MT5 Copier. All rights reserved.` }),
    el("p", { text: "Trading is risky. This product is not financial advice and does not guarantee performance." })
  );
}

function renderApp(): void {
  document.title = "Telegram to MT5 Copier | Professional Signal Automation";

  const metaDescription = document.createElement("meta");
  metaDescription.name = "description";
  metaDescription.content = "Telegram to MT5 Copier is a demo-first desktop tool for parsing Telegram trading signals, validating risk, and executing them in MetaTrader 5.";
  document.head.append(metaDescription);

  const preload = document.createElement("link");
  preload.rel = "preload";
  preload.href = "/assets/telegram-mt5-copier-hero.png";
  preload.as = "image";
  document.head.append(preload);

  const app = document.querySelector<HTMLDivElement>("#app");
  if (!app) throw new Error("App mount node is missing");

  app.append(
    renderHeader(),
    el("main", { id: "top" }, renderHero(), renderTrustStrip(), renderWorkflow(), renderFeatures(), renderProof(), renderPricing(), renderFaq(), renderCta()),
    renderFooter()
  );
}

renderApp();
