# Security Policy

Legal Lite handles private documents, extracted text, accounts, and generated reports. Security reports are taken seriously, and responsible disclosure is appreciated.

## Supported versions

Security fixes target the `main` branch and the current production deployment. Older commits and one-off preview deployments are not supported.

## Reporting a vulnerability

Please do **not** open a public issue for a suspected vulnerability.

Use GitHub's private vulnerability reporting for this repository:

1. Open the **Security** tab.
2. Choose **Report a vulnerability**.
3. Include enough detail for maintainers to reproduce and assess the issue.

If private reporting is unavailable, contact the maintainers through the repository without posting exploit details publicly.

A useful report includes:

- the affected route, component, or configuration;
- the commit, deployment type, and environment;
- reproduction steps using synthetic data;
- the observed impact and any preconditions;
- relevant logs with tokens, document text, and personal data removed;
- a suggested fix, if you have one.

Do not include real agreements, personal information, credentials, session cookies, or cloud keys in a report. Use a synthetic document and a disposable account.

This is a community project. No bug bounty or response-time guarantee is offered, but reports will be reviewed on a best-effort basis.

## Scope

Examples of in-scope issues:

- authentication or session handling flaws;
- cross-account access to documents, analyses, chats, or reports;
- origin-check, CSRF, cookie, or authorization bypasses;
- unsafe file parsing, path traversal, or private-storage exposure;
- injection, cross-site scripting, or unsafe rendering of extracted text;
- server-side request forgery or secret leakage;
- failures that invoke cloud inference without explicit consent;
- denial-of-service issues that bypass upload, page, rate, or job limits;
- unintended document or prompt logging.

General legal-quality concerns, model accuracy, and missing features are not security vulnerabilities. Report those through normal issues and the [evaluation guide](docs/EVALUATION.md).

## Deployment responsibilities

Operators are responsible for:

- serving the application over HTTPS with secure session cookies;
- keeping PostgreSQL, pgvector, Ollama, and private storage off the public internet;
- using separate Preview and Production databases and Blob stores;
- protecting environment variables, backups, and host access;
- applying dependency and runtime updates;
- reviewing retention, account lifecycle, and abuse controls before a multi-user deployment.

See the [deployment guide](docs/DEPLOYMENT.md) for configuration and operational guidance.

## Known tradeoffs

- **Registration reveals whether an email is registered.** `POST /auth/register` returns `409 ACCOUNT_EXISTS`, so an unauthenticated caller can test addresses. Login keeps a constant-time dummy verification to avoid the same signal. This is accepted for the current deployment model; a verification-email flow would remove it but adds an email provider and account-recovery surface. Operators who must hide account membership should gate registration at the proxy or disable it.
