import type { NextConfig } from "next";

// A deployed site without this would quietly forward requests to nowhere.
if (process.env.VERCEL && !process.env.BACKEND_URL) {
  throw new Error("Set BACKEND_URL to the backend's https address in Vercel.");
}

// Only the Next.js server uses this address. The browser never sees it.
const backendUrl = (process.env.BACKEND_URL || "http://localhost:8000").replace(
  /\/+$/,
  "",
);

const securityHeaders = [
  {
    key: "Content-Security-Policy",
    // Answers quote untrusted code, so the page must not contact other sites.
    value: [
      "img-src 'self' data:",
      "connect-src 'self'",
      "object-src 'none'",
      "base-uri 'self'",
      "form-action 'self'",
      "frame-ancestors 'none'",
    ].join("; "),
  },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "same-origin" },
];

const nextConfig: NextConfig = {
  // CLAUDE.md in the project root already has the rules for AI tools.
  agentRules: false,
  // Pass API requests on to FastAPI. To the browser everything comes from one
  // address, so the login cookie works and the backend needs no CORS rules.
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${backendUrl}/:path*` },
      // When deployed, GitHub sends the browser back here instead of to the backend,
      // so that the login cookies belong to this site. The path must be the same as
      // the backend's, because the cookie that protects the login is limited to it.
      {
        source: "/auth/github/callback",
        destination: `${backendUrl}/auth/github/callback`,
      },
    ];
  },
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
  experimental: {
    // Writing an answer can take longer than the default of 30 seconds.
    proxyTimeout: 150_000,
    agentUpgrade: false,
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
