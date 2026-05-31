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
  role?: string;
  type?: string;
  src?: string;
  alt?: string;
};

const mailSubject = "Telegram to MT5 Copier";

const navItems = [
  ["Platform", "#platform"],
  ["Workflow", "#how-it-works"],
  ["Security", "#security"],
  ["Pricing", "#pricing"]
] as const;

const heroStats = [
  ["Signal governance", "Duplicate checks, validation logs, and channel profiles"],
  ["Execution control", "Live bid or ask qualification before MT5 order send"],
  ["Operator safety", "Demo mode, lot caps, daily limits, and kill switch"]
] as const;

const trustSignals = ["Windows desktop control", "MetaTrader 5 execution", "Telegram channel monitoring", "SQLite audit trail", "Demo-first rollout"];

const operationsMetrics = [
  ["3 sec", "pending entry review cadence"],
  ["35 days", "deal history sync window"],
  ["10009", "MT5 success retcode tracked"],
  ["Multi-TP", "TP1 only or one order per target"]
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
  ["Signal Intelligence", "Parses supported GOLD and XAUUSD signal formats with required SL, TP levels, and optional entry ranges."],
  ["Risk Governance", "Controls default lot, maximum lot, open-trade limits, daily loss limits, demo mode, and kill switch behavior."],
  ["Pending Entry Desk", "Holds range-based signals until live MT5 bid or ask qualifies, then logs execution or expiry status."],
  ["Position Operations", "Reviews open positions, closes selected or all positions, and moves selected SL values to breakeven."],
  ["Channel Policy Engine", "Applies per-channel lot overrides, TP mode, lot mode, maximum trades, and pending expiry rules."],
  ["Trial Analytics", "Summarizes daily, weekly, and monthly trial results with MT5 history sync and channel performance views."]
] as const;

const proofMetrics = [
  ["Audit", "Raw message, parsed signal, live price, validation result, retcode, ticket, and error reason"],
  ["Controls", "Demo mode, lot caps, open-trade limits, daily loss limit, kill switch, and watchdog reconnects"],
  ["Readiness", "Designed for broker symbol mapping, filling-mode hardening, and Windows VPS operating models"]
] as const;

const plans = [
  {
    name: "Starter",
    price: "$49",
    note: "For demo testing and a single trading setup.",
    cta: "Get Starter",
    featured: false,
    items: ["1 MT5 desktop setup", "Up to 3 Telegram channels", "Core risk controls", "Signal and trade logs", "Email support"]
  },
  {
    name: "Professional",
    price: "$99",
    note: "For active operators who need channel profiles and priority support.",
    cta: "Choose Professional",
    featured: true,
    items: ["1 MT5 desktop setup", "Up to 10 Telegram channels", "Channel lot and TP policies", "Pending-entry automation", "Trial analytics", "Priority support"]
  },
  {
    name: "Business",
    price: "$249",
    note: "For teams that want assisted setup, monitoring, and customization.",
    cta: "Talk to Sales",
    featured: false,
    items: ["Multiple desktop setups", "Custom symbol mapping", "Windows VPS deployment guidance", "Installation assistance", "Private support channel"]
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
    el("a", { className: "nav-cta", href: "#pricing", text: "Request Access" })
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
      el("p", { className: "eyebrow", text: "Operational-grade signal automation for MT5" }),
      el("h1", { text: "Telegram to MT5 Copier" }),
      el("p", {
        className: "hero-text",
        text: "A professional Windows desktop control layer for monitoring Telegram trading signals, validating execution rules, and routing qualified orders into MetaTrader 5 with operator-grade visibility."
      }),
      el(
        "div",
        { className: "hero-actions", ariaLabel: "Primary actions" },
        el("a", { className: "button button-primary", href: "#pricing", text: "Request Access" }),
        el("a", { className: "button button-secondary", href: "#platform", text: "Explore Platform" })
      ),
      stats
    ),
    el(
      "figure",
      { className: "hero-visual" },
      el("img", {
        src: "/assets/telegram-mt5-copier-hero.png",
        alt: "Desktop dashboard mockup for Telegram to MT5 Copier showing MT5 connection, Telegram connection, risk controls, signal log, open positions, and trial analytics."
      }),
      el(
        "figcaption",
        { className: "hero-caption" },
        el("span", { text: "Live operations view" }),
        el("strong", { text: "Risk, pending entries, signals, positions, and trial analytics in one workspace." })
      )
    )
  );
}

function renderTrustStrip(): HTMLElement {
  return el(
    "section",
    { className: "trust-strip", ariaLabel: "Product highlights" },
    ...trustSignals.map((item) => el("span", { text: item }))
  );
}

function renderOperations(): HTMLElement {
  return el(
    "section",
    { className: "operations-band", id: "platform" },
    el(
      "div",
      { className: "operations-inner" },
      el(
        "div",
        { className: "operations-copy" },
        el("p", { className: "eyebrow", text: "Platform view" }),
        el("h2", { text: "Enterprise-grade control for a desktop trading workflow." }),
        el("p", {
          text: "The platform is positioned around operations discipline: each channel can carry its own profile, each signal must pass validation, and each result stays visible for review."
        })
      ),
      el(
        "div",
        { className: "operations-grid" },
        ...operationsMetrics.map(([metric, body]) => el("article", {}, el("strong", { text: metric }), el("span", { text: body })))
      )
    )
  );
}

function renderWorkflow(): HTMLElement {
  return el(
    "section",
    { className: "section", id: "how-it-works" },
    sectionHeading("Workflow", "From Telegram message to controlled MT5 execution.", "A measured operating flow keeps automation transparent from the first connection test through every logged retcode."),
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
      el("p", { className: "eyebrow", text: "Capability suite" }),
      el("h2", { text: "A trading operations workspace, not a black-box copier." }),
      el("p", { text: "The app combines execution automation with the controls, policies, and logs an operator needs before trusting any signal workflow." }),
      el("a", { className: "text-link", href: "#pricing", text: "Compare plans" })
    ),
    el("div", { className: "feature-list" }, ...features.map(([title, body]) => el("article", {}, el("h3", { text: title }), el("p", { text: body }))))
  );
}

function renderProof(): HTMLElement {
  return el(
    "section",
    { className: "section proof-section", id: "security" },
    el(
      "div",
      { className: "proof-panel" },
      el("p", { className: "eyebrow", text: "Risk and readiness" }),
      el("h2", { text: "Built for disciplined rollout before production trading." }),
      el("p", { text: "The MVP is intentionally demo-first. Broker-specific mapping, filling-mode validation, and provider testing should be completed before any real-money deployment." })
    ),
    el("div", { className: "proof-metrics", ariaLabel: "Safety controls" }, ...proofMetrics.map(([metric, body]) => el("div", {}, el("strong", { text: metric }), el("span", { text: body }))))
  );
}

function renderPricing(): HTMLElement {
  return el(
    "section",
    { className: "section", id: "pricing" },
    sectionHeading("Pricing", "Plans for pilots, operators, and managed rollouts.", "Choose the package that matches the number of channels, support expectations, and deployment discipline you need."),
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
    el("div", {}, el("p", { className: "eyebrow", text: "Ready for a controlled pilot" }), el("h2", { text: "Launch with governance before you scale signal automation." })),
    el("a", { className: "button button-primary", href: `mailto:sales@example.com?subject=${encodeURIComponent(`${mailSubject} demo`)}`, text: "Request Access" })
  );
}

function renderFooter(): HTMLElement {
  return el(
    "footer",
    { className: "site-footer" },
    el("p", { text: `(c) ${new Date().getFullYear()} Telegram to MT5 Copier. All rights reserved.` }),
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
    el("main", { id: "top" }, renderHero(), renderTrustStrip(), renderOperations(), renderWorkflow(), renderFeatures(), renderProof(), renderPricing(), renderFaq(), renderCta()),
    renderFooter()
  );
}

renderApp();
