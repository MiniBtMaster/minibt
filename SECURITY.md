# Security Policy

## Supported versions

Security fixes are provided for the latest released `minibt` 1.x version.

| Version | Supported |
|---|---|
| 1.4.x | ✅ |
| < 1.4 | ❌ (please upgrade) |

## Reporting a vulnerability

**Please do not open a public issue for security problems.**

Report privately via GitHub Security Advisories ("Report a vulnerability" on the
repository's Security tab), or email the maintainer at
`407841129@qq.com` with a clear subject such as `minibt security`.

Please include:

- affected version (`minibt.__version__`) and OS / Python version;
- steps to reproduce or a proof of concept;
- impact (what an attacker could read/modify/execute);
- any suggested fix.

We aim to acknowledge within 3 business days and will coordinate disclosure
timing with you.

## Scope and security model

- minibt desk is **local-first**: it runs on your machine and can expose a
  local HTTP/browser/headless entry point. Do not expose it to untrusted
  networks. The local API uses tokens generated in the app; treat tokens like
  passwords.
- Trading/broker credentials (TQSDK, CTP, Futu, exchange API keys) stay on your
  machine. Never commit them. Prefer the built-in credential storage over
  plaintext files/scripts.
- Live trading requires explicit confirmation; agents do not place live orders
  without configured tools/permissions.
- Downloaded strategies, plugins or scripts run with your user privileges —
  review third-party code before running it.

## Out of scope

- Issues in third-party SDKs/gateways (TQSDK, Futu OpenD, broker CTP/XTP
  runtimes, exchanges) — report those to the upstream vendor.
- Vulnerabilities requiring a compromised local machine/account.
