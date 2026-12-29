// Website chatbot: static site plus a chat API route (Cloudflare Worker).
// Everything except POST /api/chat falls through to the static assets binding.
import { SCHEDULE } from "./schedule.js";

// Approved the business Assistant knowledge base. Injected as the system prompt
// on every Hermes request so responses are grounded in this exact content.
// SERVER-SIDE ONLY — this string is never sent to the browser.
const SYSTEM_PROMPT = `examples/(APPROVED_KNOWLEDGE_BASE_AND_GUARDRAILS)`;

// Requests may originate from the live site or from the Worker's own hostname
// (used for origin-bypass testing). Everything else is rejected.
const ALLOWED_HOSTS = ["example.com", "www.example.com"];
const MAX_MESSAGE_LEN = 1000;
const LOG_TTL_SECONDS = 7776000; // 90 days

// ── Blog gating / runtime render (America/Los_Angeles date) ────────────────
const SCHED_BY_SLUG = new Map(SCHEDULE.map((p) => [p.slug, p]));
const SITE = "https://example.com";
const STATIC_SITEMAP = [
  { loc: "/", changefreq: "weekly", priority: "1.0" },
  { loc: "/momentum-shift", changefreq: "monthly", priority: "0.9" },
  { loc: "/advising", changefreq: "monthly", priority: "0.9" },
  { loc: "/about", changefreq: "monthly", priority: "0.7" },
  { loc: "/faq", changefreq: "monthly", priority: "0.8" },
  { loc: "/blog", changefreq: "weekly", priority: "0.8" },
  { loc: "/contact", changefreq: "monthly", priority: "0.6" },
  { loc: "/privacy-policy", changefreq: "yearly", priority: "0.3" },
];
const MONTHS = ["January","February","March","April","May","June","July","August","September","October","November","December"];
// Report-Only CSP: observe violations without blocking. Reports POST to
// /api/csp-report (stored in KV; view via GET with the LOGS_TOKEN bearer).
const CSP_REPORT_ONLY = [
  "default-src 'self'",
  "base-uri 'self'",
  "object-src 'none'",
  "frame-ancestors 'self'",
  "img-src 'self' data: https:",
  "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
  "font-src 'self' https://fonts.gstatic.com",
  "script-src 'self' 'unsafe-inline' https://www.googletagmanager.com https://cal.com https://app.cal.com https://js.stripe.com https://gumroad.com https://f.convertkit.com",
  "connect-src 'self' https://www.google-analytics.com https://region1.google-analytics.com https://cal.com https://app.cal.com https://agent.example.com https://f.convertkit.com https://app.kit.com",
  "frame-src https://cal.com https://app.cal.com https://js.stripe.com https://gumroad.com https://store.example.com",
  "report-uri /api/csp-report",
].join("; ");

function ptToday() {
  // YYYY-MM-DD in America/Los_Angeles, independent of server/visitor timezone.
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Los_Angeles", year: "numeric", month: "2-digit", day: "2-digit",
  }).format(new Date());
}
function addDaysISO(iso, n) {
  const d = new Date(iso + "T00:00:00Z");
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}
function esc(s) {
  return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}
function niceDate(iso) {
  const [y, m, d] = iso.split("-").map(Number);
  return `${MONTHS[m - 1]} ${d}, ${y}`;
}
function safeParse(s) { try { return JSON.parse(s); } catch (_) { return s; } }

function applyHeaders(resp) {
  resp.headers.set("Strict-Transport-Security", "max-age=31536000; includeSubDomains");
  resp.headers.set("X-Content-Type-Options", "nosniff");
  resp.headers.set("Referrer-Policy", "strict-origin-when-cross-origin");
  resp.headers.set("X-Frame-Options", "SAMEORIGIN");
  resp.headers.set("Permissions-Policy", "geolocation=(), microphone=(), camera=()");
  resp.headers.set("Content-Security-Policy", "frame-ancestors 'self'");
  resp.headers.set("Content-Security-Policy-Report-Only", CSP_REPORT_ONLY);
  return resp;
}

function blogCard(p, today) {
  const meta = `  <div class="blog-card-meta">\n    <span class="blog-tag">${esc(p.tag)}</span>\n    <span class="blog-date">${niceDate(p.date)}</span>\n  </div>\n  <h3>${esc(p.title)}</h3>\n`;
  if (p.date <= today) {
    return `      <a href="posts/${p.slug}" class="blog-card reveal">\n${meta}  <p>${esc(p.desc)}</p>\n  <span class="blog-read">Read article &rarr;</span>\n</a>`;
  }
  // Coming-soon (within 30d): title + date only — no href, no excerpt exposed.
  return `      <a class="blog-card reveal blog-card--soon" aria-disabled="true">\n${meta}  <span class="blog-read blog-read--muted">Coming Soon</span>\n</a>`;
}
function blogArchive(published) {
  if (!published.length) return "";
  const byYear = {};
  for (const p of published) {
    const [y, m] = p.date.split("-");
    (byYear[y] ||= {});
    (byYear[y][m] ||= []).push(p);
  }
  let out = "";
  for (const y of Object.keys(byYear).sort().reverse()) {
    out += `    <div class="archive-year">\n      <h3>${y}</h3>\n`;
    for (const m of Object.keys(byYear[y]).sort().reverse()) {
      out += `      <div class="archive-month">\n        <h4>${MONTHS[Number(m) - 1]}</h4>\n        <ul class="archive-list">\n`;
      for (const p of byYear[y][m].sort((a, b) => (a.date < b.date ? 1 : -1))) {
        out += `          <li><a href="posts/${p.slug}">${esc(p.title)}</a><span class="archive-meta">${niceDate(p.date)} &middot; ${esc(p.tag)}</span></li>\n`;
      }
      out += `        </ul>\n      </div>\n`;
    }
    out += `    </div>\n`;
  }
  return out;
}
function sitemapXML(today) {
  const urls = STATIC_SITEMAP.map((u) => ({ ...u, lastmod: today }));
  for (const p of SCHEDULE) {
    if (p.date <= today) urls.push({ loc: `/posts/${p.slug}`, changefreq: "monthly", priority: "0.7", lastmod: p.date });
  }
  return `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n` +
    urls.map((u) => `  <url>\n    <loc>${SITE}${u.loc}</loc>\n    <lastmod>${u.lastmod}</lastmod>\n    <changefreq>${u.changefreq}</changefreq>\n    <priority>${u.priority}</priority>\n  </url>`).join("\n") +
    `\n</urlset>\n`;
}

function originHost(request) {
  const raw = request.headers.get("Origin") || request.headers.get("Referer") || "";
  try { return new URL(raw).host; } catch { return ""; }
}

// Which fallback (if any) the reply matches. Uses phrases unique to each
// fallback so the normal kickoff/contact presets are NOT misclassified.
function fallbackType(reply) {
  const r = String(reply || "");
  if (/I may not have the best answer for that here/i.test(r)) return "kickoff_call";
  if (/accurate answer directly from the owner/i.test(r)) return "contact_us";
  return null;
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);

    // Secret-protected export of the anonymized fallback log (Part 2 viewer).
    // GET /api/chat-logs  with header  Authorization: Bearer <LOGS_TOKEN>
    if (url.pathname === "/api/chat-logs" && request.method === "GET") {
      const token = (request.headers.get("Authorization") || "").replace(/^Bearer\s+/i, "");
      if (!env.LOGS_TOKEN || token !== env.LOGS_TOKEN) {
        return new Response("Unauthorized", { status: 401 });
      }
      const list = await env.CHAT_LOGS.list({ prefix: "fb:" });
      const entries = [];
      for (const k of list.keys) {
        const v = await env.CHAT_LOGS.get(k.name);
        if (v) { try { entries.push(JSON.parse(v)); } catch (_) {} }
      }
      entries.sort((a, b) => (a.timestamp < b.timestamp ? 1 : -1)); // newest first
      return Response.json({ count: entries.length, entries });
    }

    if (url.pathname === "/api/chat" && request.method === "POST") {
      // 1) Origin/Referer check — cheap block before any Hermes call.
      const allowed = ALLOWED_HOSTS.concat([url.host]);
      if (!allowed.includes(originHost(request))) {
        return new Response("Forbidden", { status: 403 });
      }

      // 2) Per-IP rate limit via Cloudflare's native, strongly-consistent
      //    Rate Limiting binding (~15 req / 60s). KV was unsuitable here: its
      //    reads are edge-cached (min 60s), so a read-modify-write counter
      //    can't reliably count within a one-minute window.
      const ip = request.headers.get("CF-Connecting-IP") || "unknown";
      try {
        const { success } = await env.CHAT_RATE_LIMIT.limit({ key: ip });
        if (!success) {
          return Response.json(
            { error: "rate_limited", message: "Please wait a moment and try again." },
            { status: 429 }
          );
        }
      } catch (_) {
        // If the limiter is unavailable, fail open (don't block real visitors).
      }

      try {
        const { sessionId, message, page } = await request.json();

        // 3) Message length cap.
        if (typeof message !== "string" || message.length === 0 || message.length > MAX_MESSAGE_LEN) {
          return Response.json(
            { error: "bad_message", message: "Please shorten your message and try again." },
            { status: 400 }
          );
        }

        const userContent =
          typeof page === "string" && page
            ? `[Visitor is on page: ${page}]\n\n${message}`
            : message;

        const upstream = await fetch(
          "https://agent.example.com/v1/chat/completions",
          {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "Authorization": `Bearer ${env.HERMES_API_KEY}`,
              "X-Hermes-Session-Id": sessionId ?? "",
            },
            body: JSON.stringify({
              model: "hermes-agent",
              messages: [
                { role: "system", content: SYSTEM_PROMPT },
                { role: "user", content: userContent },
              ],
            }),
          }
        );

        // Surface upstream failures instead of silently returning an empty
        // reply. A non-ok status (e.g. 401 from a stale HERMES_API_KEY) or a
        // response with no assistant content must become a non-200 here so the
        // widget shows its "something went wrong" fallback rather than a blank
        // bubble — otherwise a broken backend looks like a working one.
        const data = await upstream.json().catch(() => null);
        const reply = data?.choices?.[0]?.message?.content ?? "";
        if (!upstream.ok || !reply) {
          return Response.json(
            { error: "upstream_error", message: "Something went wrong — please try again in a moment." },
            { status: 502 }
          );
        }

        // Part 2 — fallback-only logging. No IP, no sessionId, anonymized.
        const fb = fallbackType(reply);
        if (fb && env.CHAT_LOGS) {
          const iso = new Date().toISOString();
          const key = `fb:${iso}:${Math.random().toString(36).slice(2, 8)}`;
          const record = JSON.stringify({
            timestamp: iso,
            page: typeof page === "string" ? page : "",
            question: message,
            fallbackType: fb,
          });
          ctx.waitUntil(env.CHAT_LOGS.put(key, record, { expirationTtl: LOG_TTL_SECONDS }));
        }

        return Response.json({ reply });
      } catch (e) {
        return Response.json({ error: "chat_failed" }, { status: 502 });
      }
    }

    // ── CSP violation reports (Report-Only mode) ────────────────────────
    if (url.pathname === "/api/csp-report") {
      if (request.method === "POST") {
        try {
          const body = await request.text();
          if (env.CHAT_LOGS && body) {
            const key = `csp:${new Date().toISOString()}:${Math.random().toString(36).slice(2, 8)}`;
            ctx.waitUntil(env.CHAT_LOGS.put(key, body.slice(0, 4000), { expirationTtl: 2592000 }));
          }
        } catch (_) {}
        return new Response(null, { status: 204 });
      }
      if (request.method === "GET") {
        const token = (request.headers.get("Authorization") || "").replace(/^Bearer\s+/i, "");
        if (!env.LOGS_TOKEN || token !== env.LOGS_TOKEN) return new Response("Unauthorized", { status: 401 });
        const list = await env.CHAT_LOGS.list({ prefix: "csp:" });
        const entries = [];
        for (const k of list.keys) { const v = await env.CHAT_LOGS.get(k.name); if (v) entries.push({ key: k.name, report: safeParse(v) }); }
        entries.sort((a, b) => (a.key < b.key ? 1 : -1));
        return Response.json({ count: entries.length, entries });
      }
    }

    const isGet = request.method === "GET" || request.method === "HEAD";

    // ── Runtime sitemap: static pages + already-published posts only ─────
    if (url.pathname === "/sitemap.xml" && isGet) {
      return applyHeaders(new Response(sitemapXML(ptToday()), {
        headers: { "Content-Type": "application/xml; charset=utf-8" },
      }));
    }

    // ── Post gating: 404 until the slug's publish date (PT). Posts not in
    //    the schedule, and already-published posts, are never gated. ───────
    if (url.pathname.startsWith("/posts/") && isGet) {
      const slug = url.pathname.replace(/^\/posts\//, "").replace(/\.html$/, "").replace(/\/$/, "");
      const p = SCHED_BY_SLUG.get(slug);
      if (p && p.date > ptToday()) {
        const nf = await env.ASSETS.fetch(new URL("/404.html", url));
        return applyHeaders(new Response(nf.body, { status: 404, headers: nf.headers }));
      }
    }

    // ── OG card gating: a post's share card (/og/<slug>.png) must 404 until
    //    the post's publish date (PT), so unpublished titles never leak via
    //    the image. Cards for slugs not in the schedule are served normally. ─
    if (url.pathname.startsWith("/og/") && isGet) {
      const slug = url.pathname.replace(/^\/og\//, "").replace(/\.png$/, "");
      const p = SCHED_BY_SLUG.get(slug);
      if (p && p.date > ptToday()) {
        const nf = await env.ASSETS.fetch(new URL("/404.html", url));
        return applyHeaders(new Response(nf.body, { status: 404, headers: nf.headers }));
      }
    }

    // ── Blog index: render live + next-30-days cards and the archive at
    //    request time, so future titles are never served. ────────────────
    if ((url.pathname === "/blog" || url.pathname === "/blog.html" || url.pathname === "/blog/") && isGet) {
      const asset = await env.ASSETS.fetch(new URL("/blog.html", url));
      let page = await asset.text();
      const today = ptToday();
      const windowEnd = addDaysISO(today, 30);
      const cards = SCHEDULE.filter((p) => p.date <= windowEnd).map((p) => blogCard(p, today)).join("\n\n");
      const archive = blogArchive(SCHEDULE.filter((p) => p.date <= today));
      page = page.replace("<!--PAGE_CARDS-->", cards).replace("<!--PAGE_ARCHIVE-->", archive);
      return applyHeaders(new Response(page, { headers: { "Content-Type": "text/html; charset=utf-8" } }));
    }

    // Everything else: serve the static asset with the baseline headers.
    const assetResp = await env.ASSETS.fetch(request);
    return applyHeaders(new Response(assetResp.body, assetResp));
  },
};
