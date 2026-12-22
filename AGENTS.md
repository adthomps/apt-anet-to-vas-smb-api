# Authorize.Net to VAS SMB move

This repository is a guidance MCP for moving an Authorize.Net integration to Visa Acceptance Solutions SMB.

- Connect one `anet-vas-smb-mcp` server. Call `get_guidance_identity` first.
- Load the move skill at `.agents/skills/anet-to-vas-smb-move/SKILL.md`, or read MCP resource `skill://anet-to-vas-smb-move`.
- Authentication is JWT only: P12 certificate, shared secret key pair, or REST Client SDK. Ask which form to use.
- Do not invent merchant values. A sample, a usual option, and silence are not answers.
- This MCP makes no authenticated VAS call. Leave merchant JWT secrets out of the MCP environment.
- This MCP does not send a payment.
