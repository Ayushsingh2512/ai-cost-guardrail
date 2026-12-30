import {
  readFileSync as read,
  writeFileSync as write,
  mkdirSync,
  readdirSync,
} from "node:fs";
import sharp from "sharp";
import { loadEnv } from "vite";
const env = { ...loadEnv("production", process.cwd()), ...process.env };
const origin = new URL(env.VITE_SITE_URL || "http://localhost:8080").origin;
const billingEnabled = env.VITE_BILLING_ENABLED !== "false";
const plans = JSON.parse(read("../app/plans.json", "utf8")).filter(
  (plan) => billingEnabled || plan.name === "Free",
);
const contract = JSON.parse(read("../dashboard/openapi.json", "utf8"));
for (const route of ["/api/v1/chat", "/api/v1/rag/query", "/api/usage"])
  if (!contract.paths[route]) throw Error("Missing route " + route);
const escape = (s) =>
  String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll('"', "&quot;");
const link = (url, text) =>
  '<a href="' + escape(url) + '">' + escape(text) + "</a>";
const section = (title, body) =>
  "<section><h2>" + title + "</h2><p>" + body + "</p></section>";
const draft =
  '<strong class="draft">DRAFT: requires legal review before launch</strong>';
// TODO: Set the verified contact address, publisher, effective dates and policy terms before launch.
const contact = env.VITE_SUPPORT_EMAIL
  ? link("mailto:" + env.VITE_SUPPORT_EMAIL, env.VITE_SUPPORT_EMAIL)
  : "Support contact pending publication.";
const pages = {
  "": [
    "AI Cost Guardrail",
    "Check identity, rate and budget before each Gemini request.",
    "",
  ],
  pricing: [
    "Pricing",
    billingEnabled
      ? "Choose a monthly gateway allowance. Your model provider bills you directly."
      : "The beta includes the Free gateway plan. Bring your own Gemini key.",
    "<table><caption>Provisional monthly plans</caption><thead><tr><th>Plan</th><th>Requests</th><th>Monthly</th></tr></thead><tbody>" +
      plans
        .map(
          (p) =>
            "<tr><th>" +
            link("/app/signup", p.name) +
            "</th><td>" +
            p.limit.toLocaleString("en-US") +
            "</td><td>" +
            (p.price ?? "Pending") +
            "</td></tr>",
        )
        .join("") +
      "</tbody></table>" +
      section(
        "What counts as a request?",
        "A call admitted to the provider path uses one request, including a RAG query. A subsequent provider failure or budget rejection can still count. Allowances reset each UTC calendar month.",
      ) +
      section(
        "Who pays for tokens?",
        "You supply a Gemini key and pay your provider. All plans include identity checks, rate limits, budget reservations and a usage ledger.",
      ) +
      section(
        "What happens at the limit?",
        billingEnabled
          ? "The gateway returns HTTP 402. Upgrade through Billing or wait for the next month."
          : "The gateway returns HTTP 402. Your allowance resets next month.",
      ),
  ],
  docs: [
    "Quickstart",
    "Send your first metered request through the hosted gateway.",
    section(
      "1 · Create an account",
      link("/app/signup", "Sign up") +
        " and verify your email. Your first organisation is created automatically. Open Get started, save your Gemini key and create a gateway key. Copy it immediately.",
    ) +
      section(
        "2 · Authenticate",
        "Set GUARDRAIL_KEY in your environment. Send the gateway key as a bearer credential. The API also accepts a valid tenant-scoped JWT. Never put either credential in public browser code.",
      ) +
      "<pre>curl " +
      escape(origin) +
      '/api/v1/chat \\\n  -H "Authorization: Bearer $GUARDRAIL_KEY" \\\n  -H "Content-Type: application/json" \\\n  -d \'{"message":"Hello","model":"gemini-2.5-flash","max_tokens":128}\'</pre>' +
      section(
        "3 · Check the ledger",
        "Find request_id in " +
          link("/app/usage", "Usage ledger") +
          ". A reservation holds estimated cost before generation. Successful settlement replaces it with actual usage. Failed operations release the hold. Costs use six decimal places.",
      ) +
      section(
        "Usage fields",
        Object.keys(contract.components.schemas.Usage.properties).join(", ") +
          ". Status values are reserved, completed and failed. One request can have separate embed and generate records.",
      ) +
      section(
        "Grounded queries",
        "POST /api/v1/rag/query with the same authorization and a JSON body such as <code>{&quot;query&quot;:&quot;What does the policy cover?&quot;,&quot;top_k&quot;:5}</code>. Use 1–20 results. A tenant needs indexed documents for an answer. Responses include status, answer, citations, timings_ms, total_cost and request_id. Check for no_context and blocked before displaying an answer.",
      ) +
      section(
        "Handle errors",
        "400 budget or input rejection · 401 invalid credentials · 402 plan exhausted · 403 permission denied · 422 invalid fields · 429 rate limit · 502 provider failure · 503 unavailable dependency · 504 timeout. Check usage before repeating a timed-out request.",
      ),
  ],
  about: [
    "About",
    "AI Cost Guardrail is an open-source FastAPI gateway for applications using Gemini.",
    section(
      "Where it fits",
      "Route generation and retrieval requests through one tenant boundary. Set a monthly budget and inspect the costs of individual operations.",
    ),
  ],
  contact: [
    "Contact",
    "Get help with your organisation or report an issue.",
    section(
      "Support",
      contact +
        " Include a request ID and approximate time. Omit passwords, keys and document contents.",
    ),
  ],
  changelog: [
    "Changelog",
    "Changes to the hosted gateway.",
    section(
      "Unreleased",
      "Organisation accounts, encrypted Gemini credentials, API key rotation, monthly allowances and a live usage ledger.",
    ),
  ],
  status: [
    "Service status",
    "Check incident information for the hosted service.",
    section(
      "Availability",
      env.VITE_STATUS_URL
        ? link(new URL(env.VITE_STATUS_URL).href, "Open status page")
        : "A public status feed has yet to be configured.",
    ),
  ],
  security: [
    "Security",
    "How the gateway protects access and credentials.",
    section(
      "Access",
      "Passwords use Argon2id. Browser sessions use Secure, HttpOnly cookies. Organisation membership and role checks protect management routes.",
    ) +
      section(
        "Keys",
        "Gateway keys are stored as hashes. Each provider key uses a random encryption key wrapped by an environment-managed key. Rotate exposed credentials immediately.",
      ) +
      section("Reporting", contact),
  ],
  terms: [
    "Terms of Service",
    "Draft terms for hosted gateway access.",
    draft +
      section(
        "Service and charges",
        "You manage your organisation, access credentials and authorisation to submit data. Your provider bills token usage separately. Monthly allowances apply. Review pricing before subscribing. Use the customer portal to manage a subscription.",
      ) +
      section(
        "Suspension and closure",
        "Payment failure reduces access to Free. Cancel paid service before deleting an organisation. Export necessary records first. Pricing, refunds, liability, governing law, notice periods and disputes require final terms.",
      ),
  ],
  privacy: [
    "Privacy Policy",
    "Draft description of personal data handling.",
    draft +
      section(
        "Data and purpose",
        "Account email, membership, session identifiers and security events support authentication and administration. Usage metadata supports accounting. Google or GitHub supplies a verified email and provider user ID when selected. We use them to authenticate and link sign-in methods. Verification events help detect abuse. IP addresses support rate limiting and optional Cloudflare Turnstile checks. Pending accounts are removed after seven days by default. Stripe processes payments. Transactional mail delivers one-time codes and alerts.",
      ) +
      section(
        "Content",
        "The gateway sends prompts and retrieved context to Gemini. Indexed text, embeddings, operation metadata and costs are stored in PostgreSQL. Essential cookies maintain sessions and OAuth state.",
      ) +
      section(
        "Control",
        "Owners can export and delete organisation data. Contact support for access or correction. Retention, backup expiry, legal bases, transfer safeguards and operator identity require confirmation.",
      ),
  ],
  acceptable: [
    "Acceptable Use",
    "Draft rules for hosted access.",
    draft +
      section(
        "Responsible operation",
        "Use only authorised accounts, credentials and content. Respect provider terms and applicable law. Do not bypass quotas, interfere with service availability or attempt to access another organisation’s records. Report compromised keys promptly.",
      ),
  ],
  dpa: [
    "Data Processing Addendum",
    "Outline for an agreement covering customer data.",
    draft +
      section(
        "Scope",
        "Specify parties, processing instructions, duration, purposes, data types and affected people. Identify responsibilities for prompts, documents and usage metadata.",
      ) +
      section(
        "Contract schedule",
        "Agree confidentiality, technical controls, subprocessor approval, international transfers, assistance with rights and assessments, incident notices, audits, return and deletion. Attach a vetted subprocessor list and retention schedule.",
      ),
  ],
};
const shell = read("dist/index.html", "utf8");
const fonts = readdirSync("dist/assets").filter((name) =>
  /^geist(-mono)?-latin-wght.*woff2$/.test(name),
);
const preload = fonts
  .map(
    (name) =>
      '<link rel="preload" href="/assets/' +
      name +
      '" as="font" type="font/woff2" crossorigin>',
  )
  .join("");
const styles = preload + shell.match(/<link[^>]*stylesheet[^>]*>/g).join("");
const links = Object.keys(pages)
  .filter(Boolean)
  .map((p) => link("/" + p + "/", pages[p][0]))
  .join(" ");
for (const [path, [title, desc, body]] of Object.entries(pages)) {
  const url = origin + "/" + (path ? path + "/" : "");
  const dir = "dist/" + path;
  mkdirSync(dir, { recursive: true });
  const image = "/preview-" + (path || "gateway") + ".png";
  const svg =
    '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630"><rect width="100%" height="100%" fill="#0b0c0e"/>' +
    [0, 1, 2, 3, 4]
      .map(
        (i) =>
          '<path fill="#34353a" stroke="#909096" d="M800 ' +
          (110 + i * 79) +
          ' l170 -40 150 52 -170 46z"/>',
      )
      .join("") +
    '<path fill="#e55a2b" d="M70 185h60v9H70z"/><text x="70" y="275" font-family="sans-serif" font-size="52" fill="white">AI Cost Guardrail</text><text x="70" y="360" font-family="sans-serif" font-size="38" fill="#ccc">' +
    escape(title) +
    "</text></svg>";
  await sharp(Buffer.from(svg))
    .png()
    .toFile("dist" + image);
  const meta =
    "<title>" +
    title +
    (path ? " · AI Cost Guardrail" : "") +
    '</title><meta name="description" content="' +
    escape(desc) +
    '"><link rel="canonical" href="' +
    url +
    '"><meta property="og:title" content="' +
    title +
    '"><meta property="og:description" content="' +
    escape(desc) +
    '"><meta property="og:image" content="' +
    origin +
    image +
    '"><meta name="twitter:card" content="summary_large_image"><meta name="twitter:image" content="' +
    origin +
    image +
    '"><script type="application/ld+json">' +
    JSON.stringify({
      "@context": "https://schema.org",
      "@graph": [
        { "@type": "Organization", name: "AI Cost Guardrail", url: origin },
        {
          "@type": "SoftwareApplication",
          name: "AI Cost Guardrail",
          applicationCategory: "DeveloperApplication",
          url: origin,
        },
      ],
    }) +
    "</script>";
  const html = path
    ? '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">' +
      meta +
      styles +
      '<link rel="icon" href="/stack.svg"></head><body class="public"><header><a href="/" class="brand">AI Cost Guardrail</a><nav>' +
      link("/docs/", "Docs") +
      link("/pricing/", "Pricing") +
      "</nav>" +
      link("/app/login", "Sign in") +
      '</header><main><div class="eyebrow">AI Cost Guardrail</div><h1>' +
      title +
      "</h1><p>" +
      desc +
      "</p>" +
      body +
      '<div class="actions"><a class="primary" href="/app/signup">Start free</a>' +
      link("/app/demo/", "Live demo") +
      '</div><div class="directory">' +
      links +
      "</div></main></body></html>"
    : shell
        .replace("</head>", preload + "</head>")
        .replace(/<title>.*?<\/title>/, meta);
  write(dir + "/index.html", html);
}
write(
  "dist/sitemap.xml",
  '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' +
    Object.keys(pages)
      .map(
        (p) =>
          "<url><loc>" + origin + "/" + (p ? p + "/" : "") + "</loc></url>",
      )
      .join("") +
    "</urlset>",
);
write(
  "dist/robots.txt",
  "User-agent: *\nDisallow: /app\nDisallow: /api\nSitemap: " +
    origin +
    "/sitemap.xml\n",
);
