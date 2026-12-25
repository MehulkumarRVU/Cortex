# Security notes

Cortex hashes passwords with Argon2id, issues short-lived signed access tokens and one-time refresh tokens stored as hashes, and applies workspace checks at the API boundary. Role checks protect member administration, invitations, document changes, audit logs, and analytics. Uploaded files receive generated storage names and are checked against supported types and size limits; optional ClamAV scanning runs when configured. Security headers and API rate limiting are enabled; Redis is used for shared rate limits when the task queue is enabled.

## Deployment requirements

- Set a unique high-entropy `SECRET_KEY` of at least 40 characters. Production settings reject the sample placeholder.
- Use PostgreSQL, enable the task queue, and configure a reachable ClamAV scanner for production. The included Compose file configures these services for local evaluation, not a hardened public deployment.
- Terminate TLS at a trusted proxy, restrict CORS with `FRONTEND_ORIGIN`, and avoid exposing internal databases, Redis, or scanner ports.
- Configure backups, retention, access monitoring, dependency updates, and incident-response procedures appropriate to the data.
- Review the provider's data-handling terms before sending document passages or questions to configured embedding or language-model endpoints.

The browser stores bearer tokens in local storage, which is vulnerable to token theft if an XSS issue is introduced. Use a hardened deployment design (for example, an HttpOnly secure-cookie boundary) before handling sensitive data in a public application. Exact-quote filtering checks that a generated finding cites text present in a retrieved passage; it does not prove that the finding is semantically entailed or correct. Invitations are shareable bearer links and are not emailed by the application; distribute them through a trusted channel.
