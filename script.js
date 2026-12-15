// Mobile navigation
const toggle = document.querySelector(".nav-toggle");
const navLinks = document.getElementById("nav-links");

toggle.addEventListener("click", () => {
  const open = navLinks.classList.toggle("open");
  toggle.setAttribute("aria-expanded", String(open));
});

navLinks.querySelectorAll("a").forEach((link) =>
  link.addEventListener("click", () => {
    navLinks.classList.remove("open");
    toggle.setAttribute("aria-expanded", "false");
  })
);

// Highlight active navigation link on scroll
const sectionLinks = Array.from(navLinks.querySelectorAll('a[href^="#"]'))
  .map((link) => {
    const section = document.querySelector(link.getAttribute("href"));
    return section ? { link, section } : null;
  })
  .filter(Boolean);

function updateActiveNav() {
  const scrollBottom = window.innerHeight + window.scrollY;
  const pageHeight = document.documentElement.scrollHeight;
  let activeLink = null;

  if (scrollBottom >= pageHeight - 8 && sectionLinks.length) {
    activeLink = sectionLinks[sectionLinks.length - 1].link;
  } else {
    const triggerY = Math.min(window.innerHeight * 0.3, 220);
    for (const { link, section } of sectionLinks) {
      if (section.getBoundingClientRect().top <= triggerY) {
        activeLink = link;
      }
    }
  }

  for (const { link } of sectionLinks) {
    const isActive = link === activeLink;
    link.classList.toggle("active", isActive);
    if (isActive) {
      link.setAttribute("aria-current", "location");
    } else {
      link.removeAttribute("aria-current");
    }
  }
}

let navTicking = false;
function onScrollNav() {
  if (navTicking) return;
  navTicking = true;
  window.requestAnimationFrame(() => {
    updateActiveNav();
    navTicking = false;
  });
}

window.addEventListener("scroll", onScrollNav, { passive: true });
window.addEventListener("resize", onScrollNav);
updateActiveNav();

// Fit explorer: a rough, rule-based starting point. Not a quote.
const form = document.getElementById("fit-form");
const result = document.getElementById("fit-result");
const code = document.getElementById("fit-code");

function recommend({ data, budget, volume, lang }) {
  let r;

  if (data === "private") {
    r = {
      title: "Private deployment on your own servers",
      summary: "Your documents never leave your network. Everything runs on hardware you control.",
      where: "Your servers",
      whereDetail: budget === "low"
        ? "We start on one modest server with smaller models; add capacity once the value is proven."
        : "A dedicated server or private cluster sized to your volume, with room to grow.",
      wherePill: ["Data stays on-site", "good"],
      models: "Open-source, offline",
      modelsDetail: "Open models that run with no internet connection, chosen and tested on your documents.",
      config: { hosting: "on-premise", models: "open-source (self-hosted)", internet: "not required" },
    };
  } else if (data === "region") {
    const selfHost = budget === "high" && volume !== "low";
    r = {
      title: "Cloud hosting in an approved region",
      summary: "Managed infrastructure, kept inside the region or provider your rules allow.",
      where: "Your cloud account",
      whereDetail: "Your company's own cloud account in an approved region, so you keep control of the data.",
      wherePill: ["Region-locked", "good"],
      models: selfHost ? "Open-source, self-hosted" : "Regional AI services",
      modelsDetail: selfHost
        ? "Open models we host ourselves, which usually cost less at higher volume."
        : "Models from providers available in your approved region, with no hardware to manage.",
      config: { hosting: "cloud (approved region)", models: selfHost ? "open-source (self-hosted)" : "managed API (in-region)" },
    };
  } else if (budget === "high" && volume === "high") {
    r = {
      title: "Self-hosted models in the cloud",
      summary: "At your volume, running your own models usually costs less than paying per request.",
      where: "Cloud GPU servers",
      whereDetail: "GPU servers in your cloud account, scaled up or down with demand.",
      wherePill: ["Lower cost at scale", "good"],
      models: "Open-source + backup",
      modelsDetail: "Open models served at scale, with a hosted model as a backup for the hard cases.",
      config: { hosting: "cloud (your account)", models: "open-source (self-hosted)", fallback: "managed API" },
    };
  } else {
    r = {
      title: "Managed AI services, pay as you go",
      summary: "The fastest and cheapest way to start: no servers and no upfront hardware.",
      where: "Fully managed",
      whereDetail: "You pay per document or request, and can switch providers later.",
      wherePill: ["No hardware", "info"],
      models: "Hosted AI model",
      modelsDetail: "A commercial provider or an open model, chosen for quality and price on your documents, behind a layer that makes switching easy.",
      config: { hosting: "managed service", models: "managed API (swappable)" },
    };
  }

  const search = {
    ar: {
      value: "Hybrid search",
      detail: "Arabic words change form a lot, so keyword search alone misses matches. Hybrid combines keywords with meaning.",
      pill: ["Tuned for Arabic", "warn"],
      config: "hybrid (keyword + meaning)",
    },
    mixed: {
      value: "Cross-language search",
      detail: "A question in Arabic finds answers written in English, and the other way round.",
      pill: ["Arabic ↔ English", "warn"],
      config: "cross-language hybrid",
    },
    en: {
      value: "Simplest that works",
      detail: "Start simple, and add complexity only if testing on your documents shows it's needed.",
      pill: ["Tested before chosen", "info"],
      config: "chosen after testing",
    },
  }[lang];

  return { ...r, search };
}

const escape = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;");

function yaml(values, r) {
  const lines = [
    ["# rough starting point, confirmed during the pilot", null],
    ["data_leaves_network", { open: "yes", region: "approved region only", private: "no" }[values.data]],
    ["monthly_volume", { low: "hundreds", mid: "thousands", high: "10k+" }[values.volume]],
    ["languages", { ar: "arabic", mixed: "arabic, english", en: "english" }[values.lang]],
    ...Object.entries(r.config),
    ["search", r.search.config],
    ["accuracy", "measured on your documents"],
  ];
  return lines
    .map(([k, v]) =>
      v === null
        ? `<span class="tok-com">${escape(k)}</span>`
        : `<span class="tok-key">${escape(k)}</span>: <span class="tok-val">${escape(v)}</span>`
    )
    .join("\n");
}

function render() {
  const values = Object.fromEntries(new FormData(form));
  const r = recommend(values);

  result.innerHTML = `
    <div class="result-head">
      <h3>${r.title}</h3>
      <p>${r.summary}</p>
    </div>
    <div class="metrics">
      <div class="metric">
        <div class="metric-label">Where it runs</div>
        <div class="metric-value">${r.where}</div>
        <span class="pill pill-${r.wherePill[1]}">${r.wherePill[0]}</span>
        <p class="metric-detail">${r.whereDetail}</p>
      </div>
      <div class="metric">
        <div class="metric-label">Which models</div>
        <div class="metric-value">${r.models}</div>
        <span class="pill pill-info">Provider-independent</span>
        <p class="metric-detail">${r.modelsDetail}</p>
      </div>
      <div class="metric">
        <div class="metric-label">How search works</div>
        <div class="metric-value">${r.search.value}</div>
        <span class="pill pill-${r.search.pill[1]}">${r.search.pill[0]}</span>
        <p class="metric-detail">${r.search.detail}</p>
      </div>
    </div>
  `;
  code.innerHTML = yaml(values, r);
}

form.addEventListener("change", render);
render();

// Reveal on scroll
const revealTargets = document.querySelectorAll(".ruled li, .work-group, .app, .offer, .steps li");
revealTargets.forEach((el) => el.classList.add("reveal"));

if ("IntersectionObserver" in window) {
  const observer = new IntersectionObserver(
    (entries) =>
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("visible");
          observer.unobserve(entry.target);
        }
      }),
    { threshold: 0.1 }
  );
  revealTargets.forEach((el) => observer.observe(el));
} else {
  revealTargets.forEach((el) => el.classList.add("visible"));
}

document.getElementById("year").textContent = new Date().getFullYear();
