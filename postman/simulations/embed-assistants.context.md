# Embed assistant simulation evidence

Verified locally on 2026-12-05 (Asia/Singapore). No cloud resources or production services were used.

## Purpose and provenance

`postman/mocks/embed-source` is a synthetic API fixture derived from the custom API
contract in `documentation/hub/staging-assistants.md` and the regression fixtures
in `backend/tests/integration/test_embed_assistants.py`. It is not a provider-owned
mock. The CLI was signed out, so no owner workspace search was performed.

The source provides `/api/me`, `/products`, `/records` and `/records/{id}`.
`/control` is test-only state inspection and role revocation. Unknown paths return
501. All mock state is prefixed with `embed_source`.

## Reproduce

From the repository root, start the dependency in one terminal:

```powershell
postman simulation run postman/simulations/embed-assistants.sim.yaml --port 19451 --output ndjson --no-history
```

In another terminal:

```powershell
backend/.venv/Scripts/python.exe scripts/verify_embed_staging.py --source-url http://127.0.0.1:19451/source
```

The script starts an actual Hub HTTP server on a free local port, with an isolated
in-memory SQLite database and a scripted model. It seeds the application through
HTTP, prepares three actions, then runs the saved collection against that Hub.
The source calls use the real pinned HTTP transport and real local sockets.
Temporary cookies, sessions and environment files are removed on exit. Stop the
simulation with Ctrl+C in its terminal. No sign-in, publish, push or deployment is
required. Syntax lint is available signed out with
`postman spec lint postman/specs/embed-assistants.yaml --issueType=syntax`.

## Observed result

The saved collection executed 13 requests and 18 assertions, with zero failures
and exit code 0. The simulation's request events show identity requests, public
product reads and exactly one PATCH to `/records/1`, after confirmation.

Established for these scenarios:

- Customer widgets remain read-only; members and guests cannot open admin chat.
- Another admin session cannot confirm an action belonging to the first session.
- Confirm sends one write; replay returns 409; cancel sends no write.
- Revoking the upstream role prevents confirmation (403).
- Public reads do not receive an admin token.
- No source write occurs when the model merely prepares an action.

The backend integration suite additionally exercises POST, PUT, PATCH, DELETE,
empty 204 receipts, expiry, changing source configurations, preview restrictions,
per-assistant skills and failed writes. Those tests use HTTP transport stand-ins;
the Postman run above verifies a PATCH over an actual socket.

## Limits

These results establish Hub behavior against the synthetic source and scripted
model. The real application's role response, business authorization and response
receipts still require staging acceptance. The simulation does not establish any
real provider's idempotency guarantee or what happened after an upstream timeout.
The Hub consumes actions before sending and never automatically retries a write;
an executing or failed action with an uncertain upstream outcome must be checked
in the application before requesting another one. Mocks do not hot-reload.
