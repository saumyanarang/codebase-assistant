import type { NextConfig } from "next";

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
    return [{ source: "/api/:path*", destination: `${backendUrl}/:path*` }];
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
