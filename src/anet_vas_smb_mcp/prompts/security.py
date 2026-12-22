"""Security guidance surfaced to assistants."""

from anet_vas_smb_mcp.utils.constants import PortalUrls

SECURITY_GUIDELINES = f"""
## Security guidelines (ANET → VAS SMB)

- Never log, print, or commit shared secrets, P12 passwords, or raw `.p12` contents.
- The developer may keep status and error text. Do not log the capture-context JWT, the complete-result JWT, a PAN, or a CVV.
- Use JWT only: P12 certificate, shared secret key pair, or REST Client SDK.
- Finish the February 2026 JWT construction and MLE update by March 2027.
- Treat Optional request and response MLE as required. GET and DELETE request MLE stays N/A.
- Use separate keys for Sandbox and Production.
- Create JWT keys for the VAS SMB account. Sandbox portal: `{PortalUrls.SANDBOX}`. Production portal: `{PortalUrls.PRODUCTION}`.
- Ask whether this is a partner or technology-partner integration when the code and the answers do not show one. Do not add `clientReferenceInformation.partner.solutionId` because a usual partner option exists. OAuth stays out.
- When a partner integration is shown or answered, send `clientReferenceInformation.partner.solutionId` as a placeholder and set merchant claims to the transacting MID.
""".strip()

LOGGING_RULE = (
    "The developer may keep status and error text. "
    "Do not log the capture-context JWT, the complete-result JWT, a PAN, or a CVV."
)
