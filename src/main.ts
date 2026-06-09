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
  ["AI Scoring", "#ai"],
  ["Features", "#capabilities"],
  ["Workflow", "#how-it-works"],
  ["Pricing", "#pricing"]
] as const;

const heroStats = [
  ["AI signal scoring", "Claude AI parses and rates every signal 1–10 before execution"],
  ["Sub-second execution", "Live bid/ask qualification, then routed straight into MT5"],
  ["Operator safety", "Demo mode, lot caps, daily limits, slippage guard, kill switch"]
] as const;

const trustSignals = ["AI-powered parsing", "MetaTrader 5 execution", "Telegram monitoring", "SOCKS5 / MTProto proxy", "100% local & private", "Auto-updating"];

const operationsMetrics = [
  ["< 1 sec", "signal to live MT5 order"],
  ["1–10", "AI quality score per signal"],
  ["24/7", "auto-reconnect watchdog"],
  ["Multi-TP", "split orders or partial closes per target"]
] as const;

const workflowSteps = [
  {
    number: "01",
    title: "Connect Telegram and MT5",
    body: "Sign in to Telegram in-app (phone, code, 2FA), connect MetaTrader 5, and confirm account status from the dashboard. Proxy support keeps you connected on restricted networks."
  },
  {
    number: "02",
    title: "Add channels and rules",
    body: "Enable any Telegram channel and set per-channel policies: lot override, reverse signal, disable SL/TP, TP mode, execution mode, and pending expiry."
  },
  {
    number: "03",
    title: "AI parses and scores",
    body: "Claude AI reads each message — even messy formats — extracts a clean order, and scores its quality 1–10. Anything below your threshold is skipped automatically."
  },
  {
    number: "04",
    title: "Execute with protection",
    body: "Qualified signals route into MT5 at live prices with risk checks, slippage guard, duplicate protection, break-even, trailing stops, and a full audit log."
  }
] as const;

const features = [
  ["AI Signal Scoring", "Claude AI parses messy real-world signals and rates each 1–10 on risk/reward and structure. Set a minimum score and low-quality signals auto-skip."],
  ["Instant Execution & Entry Chase", "Telegram message to live MT5 order in under a second. If price slips past the entry on a fast move, it still fills at market within a safe tolerance — so you stop missing signals."],
  ["Break-even After TP1", "The moment the first take-profit hits, the remaining orders' stops move to entry — so a winner can never turn into a loser when the market reverses."],
  ["Per-Channel TP Laddering", "Decide exactly how many orders go on each target, e.g. 3 on TP1 and 2 on TP2, independently for every channel you copy."],
  ["Pro Risk Management", "Daily loss limit, lot caps, spread & slippage guards, news pause, adaptive (ATR) break-even, trailing stops, demo-only mode, and a one-click kill switch."],
  ["Works With Any Broker, 24/7", "Automatic symbol mapping (handles broker suffixes like XAUUSDm), SOCKS5/MTProto proxy, a self-healing watchdog, and VPS-ready always-on operation."]
] as const;

// Full capability grid shown in the "Everything included" section
const capabilities = [
  ["🤖", "AI parsing & scoring", "Understands any signal format and grades quality"],
  ["⚡", "Sub-second execution", "Market orders the instant a signal lands"],
  ["🎯", "Entry chase", "Catches fast moves without chasing doomed trades"],
  ["🛡️", "Break-even after TP1", "Lock in winners, no give-backs"],
  ["📊", "TP laddering", "Custom order split across targets per channel"],
  ["🎛️", "Per-channel rules", "Lot, reverse, disable SL/TP, execution mode"],
  ["📈", "Adaptive break-even & trailing", "Volatility-aware profit protection"],
  ["🔌", "Any broker / any pair", "Auto symbol mapping, suffix handling"],
  ["🌐", "Proxy support", "SOCKS5 / MTProto for restricted networks"],
  ["🔁", "24/7 watchdog", "Auto-reconnect & self-healing on a VPS"],
  ["🔔", "Live dashboard & alerts", "Real-time P/L, positions, native notifications"],
  ["🔒", "100% private & local", "Your keys and trades never leave your machine"]
] as const;

const proofMetrics = [
  ["Private", "Runs entirely on your PC — Telegram session, MT5 credentials, and API keys never leave your machine"],
  ["Audited", "Every signal stores raw text, parsed order, AI score, live price, validation result, retcode, ticket, and error reason"],
  ["Resilient", "Auto-reconnect watchdog, self-healing server startup, SOCKS5/MTProto proxy, and demo-first rollout"]
] as const;

const plans = [
  {
    name: "Monthly",
    price: "$20",
    period: "/month",
    note: "The full app, billed monthly. Perfect if you'd rather not pay upfront.",
    cta: "Start Monthly",
    featured: false,
    items: [
      "Full copier + AI scoring",
      "Unlimited Telegram channels",
      "All risk, TP & break-even features",
      "Entry chase & symbol auto-mapping",
      "Free updates while subscribed",
      "Cancel anytime"
    ]
  },
  {
    name: "Lifetime",
    price: "$497",
    period: "one-time",
    note: "Pay once, own it forever. No subscription, ever.",
    cta: "Get Lifetime Access",
    featured: true,
    items: [
      "Everything in Monthly",
      "One payment — yours for life",
      "All future updates included free",
      "Priority support",
      "Best value — pays for itself in months"
    ]
  },
  {
    name: "Lifetime VIP",
    price: "$997",
    period: "one-time",
    note: "Done-for-you. We set it up and dial it in with you.",
    cta: "Apply for VIP",
    featured: false,
    items: [
      "Everything in Lifetime",
      "Personal VPS setup & installation",
      "Strategy & risk configuration with you",
      "Private 1-on-1 priority support",
      "Includes the MT5 scalping EA"
    ]
  }
] as const;

const faqs = [
  ["Is this a web trading terminal?", "No. It is a Windows desktop app that runs on your own machine. This website is the product landing page."],
  ["Does it guarantee profitable trades?", "No. It automates signal parsing and execution only. Trading involves substantial risk, and all testing should begin on demo accounts."],
  ["Which signals are supported?", "With AI scoring enabled, the app parses virtually any free-text signal — direction, symbol, entry ranges, SL, and multiple TPs — even with emojis and slang. A fast built-in parser handles standard formats when AI is off."],
  ["Is the AI scoring required?", "No. It is optional and toggled with one switch. Bring your own Anthropic API key. With it off, the built-in parser is used."],
  ["What if Telegram is blocked on my network?", "The app includes built-in SOCKS5 and MTProto proxy support, so you can stay connected on restricted networks without a full VPN."],
  ["Is my data safe?", "Yes. Everything runs locally. Your Telegram session, MT5 credentials, and API keys are stored on your PC and never sent to a third-party server."],
  ["Can it run on a VPS?", "Yes. It runs on any Windows machine or VPS with MetaTrader 5 installed and Telegram authenticated — ideal for always-on 24/7 copying."],
  ["Should I buy Lifetime or pay monthly?", "Lifetime is one payment and the software is yours forever, including all future updates — it works out cheaper within a few months. The $20/month plan is there if you'd rather start small or test it first; you can upgrade to Lifetime anytime."],
  ["Does the price include the broker or signals?", "No. You bring your own broker (MetaTrader 5) and your own Telegram signal channels. The software is the automation layer that connects them."]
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
      el("p", { className: "eyebrow", text: "AI-powered signal automation for MetaTrader 5" }),
      el("h1", { text: "Telegram signals, executed in MT5 — automatically." }),
      el("p", {
        className: "hero-text",
        text: "A professional Windows desktop copier that turns any Telegram trading channel into live MetaTrader 5 orders — with AI signal scoring, per-channel rules, and risk management that actually protects your account."
      }),
      el(
        "div",
        { className: "hero-actions", ariaLabel: "Primary actions" },
        el("a", { className: "button button-primary", href: "#pricing", text: "Request Access" }),
        el("a", { className: "button button-secondary", href: "#platform", text: "Explore Platform" })
      ),
      stats
    ),
    renderHeroMock()
  );
}

function renderHeroMock(): HTMLElement {
  // Mini stat cards
  const statCards: ReadonlyArray<readonly [string, string, boolean]> = [
    ["Balance", "$24,180", false],
    ["Today P/L", "+$612.40", true],
    ["Win rate", "73%", false]
  ];
  const stats = el(
    "div",
    { className: "mock-stats" },
    ...statCards.map(([label, value, up]) =>
      el(
        "div",
        { className: "mock-stat" },
        el("span", { className: "mock-stat-label", text: label }),
        el("strong", { className: up ? "mock-stat-value up" : "mock-stat-value", text: value })
      )
    )
  );

  // Bar chart
  const heights = [38, 52, 44, 63, 57, 72, 66, 81, 74, 90, 85, 96];
  const bars = el("div", { className: "mock-bars" });
  heights.forEach((h) => {
    const bar = el("span", { className: "mock-bar" });
    bar.style.height = `${h}%`;
    bars.append(bar);
  });
  const chart = el(
    "div",
    { className: "mock-chart" },
    el(
      "div",
      { className: "mock-chart-head" },
      el("span", { className: "mock-chart-title", text: "Daily P/L" }),
      el("span", { className: "mock-chip up", text: "▲ 7-day +18.4%" })
    ),
    bars
  );

  // Signal log rows
  const rows: ReadonlyArray<readonly [string, string, boolean, string, string]> = [
    ["XAUUSD", "BUY", true, "9", "score-hi"],
    ["EURUSD", "SELL", false, "7", "score-mid"],
    ["GBPJPY", "BUY", true, "8", "score-hi"],
    ["US30", "SELL", false, "4", "score-lo"]
  ];
  const log = el(
    "div",
    { className: "mock-log" },
    el(
      "div",
      { className: "mock-log-head" },
      el("span", { className: "mock-chart-title", text: "Signal Log" }),
      el("span", { className: "mock-chip", text: "AI scoring on" })
    ),
    ...rows.map(([sym, side, buy, score, cls]) =>
      el(
        "div",
        { className: "mock-row" },
        el("span", { className: "mock-sym", text: sym }),
        el("span", { className: buy ? "mock-side buy" : "mock-side sell", text: side }),
        el("span", { className: `mock-score ${cls}`, text: `${score}/10` })
      )
    )
  );

  return el(
    "figure",
    { className: "hero-visual", ariaLabel: "TG to MT5 Copier dashboard" },
    el("div", { className: "app-mock" }, stats, chart, log)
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

function renderAi(): HTMLElement {
  const demoRows: ReadonlyArray<readonly [string, string, boolean]> = [
    ["Direction", "BUY", true],
    ["Symbol", "XAUUSD", false],
    ["Entry", "2340 – 2342", false],
    ["Stop loss", "2330", false],
    ["Take profit", "2360, 2385", false]
  ];

  const result = el(
    "div",
    { className: "ai-demo-result" },
    ...demoRows.map(([label, value, accent]) =>
      el(
        "div",
        { className: "ai-demo-row" },
        el("span", { text: label }),
        el("strong", { className: accent ? "ai-buy" : "", text: value })
      )
    ),
    el(
      "div",
      { className: "ai-demo-score" },
      el("span", { text: "Quality score" }),
      el("span", { className: "ai-score-badge", text: "9 / 10" })
    )
  );

  return el(
    "section",
    { className: "section ai-section", id: "ai" },
    el(
      "div",
      { className: "ai-inner" },
      el(
        "div",
        { className: "ai-copy" },
        el("p", { className: "eyebrow", text: "Powered by Claude" }),
        el("h2", { text: "AI that reads signals like a pro trader." }),
        el("p", {
          className: "ai-lead",
          text: "Real signals are messy — ranges, emojis, slang, missing fields. The AI parser understands them all, extracts a clean order, and scores its quality before a single cent is risked."
        }),
        el(
          "ul",
          { className: "ai-points" },
          el("li", { text: "Parses formats a regex parser can't touch" }),
          el("li", { text: "Rates risk/reward, SL distance, and structure 1–10" }),
          el("li", { text: "Auto-rejects low-quality signals and non-signals" }),
          el("li", { text: "Falls back to the built-in parser if offline" }),
          el("li", { text: "Toggle on or off anytime — you stay in control" })
        )
      ),
      el(
        "div",
        { className: "ai-demo" },
        el(
          "div",
          { className: "ai-demo-msg" },
          el("span", { className: "ai-demo-from", text: "Incoming Telegram message" }),
          el("p", { className: "ai-demo-text", text: "Gold buy now entry 2340-2342, sl 2330, tp 2360 / 2385" })
        ),
        el("p", { className: "ai-demo-arrow", text: "AI analysis" }),
        result
      )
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

function renderCapabilities(): HTMLElement {
  return el(
    "section",
    { className: "section", id: "capabilities" },
    sectionHeading("Everything included", "One app. Every tool a copy-trader needs.", "No add-ons, no upsells — every feature below is in the box."),
    el(
      "div",
      { className: "cap-grid" },
      ...capabilities.map(([icon, title, body]) =>
        el(
          "article",
          { className: "cap-card" },
          el("span", { className: "cap-ico", text: icon }),
          el("h3", { text: title }),
          el("p", { text: body })
        )
      )
    )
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
    sectionHeading("Pricing", "Own it for life, or start for $20 a month.", "Buy once and the software is yours forever — or pay monthly if you'd rather not pay upfront. Same full app either way."),
    el(
      "div",
      { className: "pricing-grid" },
      ...plans.map((plan) =>
        el(
          "article",
          { className: `price-card${plan.featured ? " featured" : ""}` },
          plan.featured ? el("p", { className: "plan-badge", text: "Best value" }) : null,
          el("h3", { text: plan.name }),
          el("p", { className: "price" }, plan.price, el("span", { text: " " + plan.period })),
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
  document.title = "Telegram to MT5 Copier | AI-Powered Signal Automation";

  const metaDescription = document.createElement("meta");
  metaDescription.name = "description";
  metaDescription.content = "Copy Telegram trading signals to MetaTrader 5 automatically, with AI signal scoring, per-channel risk rules, and pro-grade risk management. Runs 100% on your PC.";
  document.head.append(metaDescription);

  // Inter webfont for premium typography
  const fontPre1 = document.createElement("link");
  fontPre1.rel = "preconnect";
  fontPre1.href = "https://fonts.googleapis.com";
  const fontPre2 = document.createElement("link");
  fontPre2.rel = "preconnect";
  fontPre2.href = "https://fonts.gstatic.com";
  fontPre2.crossOrigin = "anonymous";
  const fontCss = document.createElement("link");
  fontCss.rel = "stylesheet";
  fontCss.href =
    "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&display=swap";
  document.head.append(fontPre1, fontPre2, fontCss);

  const themeColor = document.createElement("meta");
  themeColor.name = "theme-color";
  themeColor.content = "#060910";
  document.head.append(themeColor);

  const app = document.querySelector<HTMLDivElement>("#app");
  if (!app) throw new Error("App mount node is missing");

  app.append(
    renderHeader(),
    el("main", { id: "top" }, renderHero(), renderTrustStrip(), renderOperations(), renderWorkflow(), renderAi(), renderFeatures(), renderCapabilities(), renderProof(), renderPricing(), renderFaq(), renderCta()),
    renderFooter()
  );

  setupScrollReveal();
}

function setupScrollReveal(): void {
  const targets = Array.from(
    document.querySelectorAll<HTMLElement>("main > section, .site-footer")
  );
  if (!("IntersectionObserver" in window)) return;

  const observer = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (entry.isIntersecting) {
          entry.target.classList.add("in-view");
          observer.unobserve(entry.target);
        }
      }
    },
    { threshold: 0.12, rootMargin: "0px 0px -8% 0px" }
  );

  targets.forEach((node, index) => {
    // Keep the hero (first section) visible immediately
    if (index === 0) return;
    node.classList.add("reveal");
    observer.observe(node);
  });
}

renderApp();
