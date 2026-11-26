# ADR 0003: Write the claims-gateway (MCP + REST) in Python

- **Status:** Accepted
- **Spec decision:** D11

## Context
The gateway is the only path from agents (MCP) and the review UI (REST) to live data. It enforces
role-based access, validation, audit logging and the straight-through gates. The original idea
was a TypeScript MCP server.

## Options considered
1. TypeScript: the reference MCP SDK, and one type system shared with the React UI. But domain
   types would exist in both Pydantic and Zod, needing JSON-Schema codegen and contract tests to
   stop them drifting.
2. Python (FastMCP + FastAPI): one backend language; the gateway imports the same Pydantic models
   as the workers and agents; the UI gets a typed client generated from the gateway's OpenAPI.

## Decision
Option 2. TypeScript is used for the review UI only.

## Consequences
- No cross-language model duplication on the backend; less tooling to maintain.
- Learning time goes to agents and data rather than codegen pipelines.
- The UI's types are generated from OpenAPI, so a breaking API change fails the UI build.
