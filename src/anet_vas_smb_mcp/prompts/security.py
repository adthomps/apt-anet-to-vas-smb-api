"""Security guidance surfaced to assistants."""

SECURITY_GUIDELINES = """
## Security guidelines (ANET → VAS SMB)

- Never log, print, or commit shared secrets, P12 passwords, or raw `.p12` contents.
- Use JWT only: P12 certificate, shared secret key pair, or REST Client SDK.
- Finish the February 2026 JWT construction and MLE update by March 2027.
- Treat Optional request and response MLE as required. GET and DELETE request MLE stays N/A.
- Use separate keys for Sandbox and Production.
- Create JWT keys for the VAS SMB account. Sandbox portal: `https://cte.acceptance.visa.com/`. Production portal: `https://acceptance.visa.com/`.
- For partners, send `clientReferenceInformation.partner.solutionId` and set merchant claims to the transacting MID.
""".strip()
