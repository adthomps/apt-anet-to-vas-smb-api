"""Security guidance surfaced to assistants."""

SECURITY_GUIDELINES = """
## Security guidelines (ANET → VAS SMB)

- Never log, print, or commit shared secrets, P12 passwords, or raw `.p12` contents.
- Prefer JWT (certificate) for new integrations; HTTP Signature must move to JWT by September 2026.
- Plan Message Level Encryption (MLE) enablement before the March 1, 2027 mandate.
- Use separate keys for sandbox and production.
- Shared secrets are visible only once at creation in Business Center → Settings → Integrations.
- For partners, send `clientReferenceInformation.partner.solutionId` and set merchant claims to the transacting MID.
""".strip()
