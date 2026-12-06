# Customer service and admin assistants (staging)

Existing Embed URLs remain customer chats and read-only. One application can also
publish an admin widget with a separate snippet, origins, instructions, skill and
tool allowlists. Admin widgets require the application's verified user token;
choosing a widget or sending a role from the browser never grants admin access.

## Contract

The existing admin `/connectors/{id}/embed` endpoints accept an optional
`audience=customer|admin` query parameter (default `customer`), including user,
preview and rotation endpoints. The settings include `instructions`,
`allowed_skills` (null: all available skills; []: none), and `allow_actions`
(default false, admin only). Customer widgets always remain read-only.

Custom API endpoint lists may contain `admin_auth`, with the same login/token
fields as `user_auth`, plus a required `me_path`, `role_path` and `admin_roles`.
The Hub checks the role at sign-in, before each admin turn and before an action.
Public customer access may coexist with admin authentication. Either auth object
can select a `source` to use a separate authenticated API for login and identity.

`sources` is an optional object mapping a stable name to `{base_url, auth}`.
`auth` is `none` (public) or `user_token` (the authenticated user's token).
Each resource may select a `source` and `audience` (`customer`, `admin`, `both`).
The default source remains the connection URL. Additional hosts must pass the
existing egress policy. Connection credentials are never forwarded to an extra
host. Token forwarding requires explicit `user_token` configuration.

Endpoints support GET, POST, PUT, PATCH and DELETE. Writes use the endpoint's
`params` and `required` as the input/body schema; path parameters are removed
from the body. Resource `fields` describe the non-sensitive response receipt.
Writes are admin-only in Embed, require a user token and accept ordinary JSON
receipts (including an empty 204 response). They retain schema, privacy,
tool-switch and audit checks. The generic Send probe remains GET-only.

An admin model's write call creates an encrypted pending action and sends an
`action` SSE event, without making an upstream write. The user reviews the method,
path and arguments and clicks Confirm or Cancel. `POST
/api/embed/v1/w/{public_id}/actions/{action_id}` accepts `{decision:
"confirm"|"cancel"}` using that same widget session. Actions expire after ten
minutes, are bound to the session, tool fingerprint and widget configuration,
and are atomically consumed before an upstream write. Confirmations recheck
current role, permissions and source policy. An uncertain/failed write is not
automatically retried. Existing source-managed proposal workflows still require
their application's own approval.

Apply the database migration before starting this branch. Nothing in this
branch automatically deploys or changes a live Hub.

The deployment workflows in this branch select `staging` as the source for the
existing aaPanel server. They deploy only after the full CI pipeline succeeds
and `AAPANEL_DEPLOY_ENABLED=true`. The GitHub environment `aapanel-production`
must allow `staging`. These settings take effect only once the reviewed local
changes are committed and pushed; local verification does not deploy them.

From `backend/`, run `uv run alembic upgrade head` against the intended staging
database. The migration preserves existing customer widget IDs and sessions;
new admin widgets and data actions start disabled.

## Setup

1. In **Endpoints** or **Embed**, open **Customer Service** or **Admin Assistant**.
   Each tab has three steps: API connection, access, and endpoints. Use the main
   application API, an existing source, or enter another API URL.
2. Customer Service offers public access, a member token, or API login, and only
   GET endpoints. Admin Assistant requires token/API login, an identity endpoint,
   role response path and accepted roles (for example `owner, admin`).
3. Add endpoints in the assistant's own tab; their audience and selected API
   source are assigned automatically. Save each assistant separately. Unsaved
   drafts survive switching assistant tabs. Existing shared resources remain
   available under **resource lama dipakai bersama**; **Editor lanjutan** retains
   the combined editor for shared resources and per-resource source overrides.
   For a new API URL, save before using Send. The Send probe only sends GET
   requests; it cannot execute a mutation while configuring the application.
4. In **Embed**, select the assistant. Save its separate instructions, allowed
   skills/tools and permitted website origins. Admin data actions start disabled;
   enable them deliberately when ready. Both assistants inherit the application's
   model, common instructions, welcome message and limits from **Chat**.
5. Install each assistant's own snippet on the intended pages. For an admin
   widget using an existing token, pass the signed-in user's token in
   `data-token`. Never expose a Hub client key or provider key in the website.

When installing both snippets on one page, configure their positions separately.
Use `HubChat.forWidget(publicId).setToken(token)` or assign
`HubChat.forWidget(publicId).getToken` to renew the correct widget's user token.
The existing `HubChat.setToken` API remains the default for the first widget.

Example endpoint list:

```json
{
  "public_chat": true,
  "admin_auth": {
    "me_path": "/api/me", "name_path": "name",
    "role_path": "role", "admin_roles": ["owner", "admin"]
  },
  "resources": {
    "product": {
      "audience": "both", "fields": {"id": "integer", "title": "string"},
      "endpoints": [{"name": "list", "path": "/api/products"}]
    },
    "inventory": {
      "audience": "admin", "fields": {"id": "integer", "status": "string"},
      "endpoints": [{
        "name": "update", "method": "PATCH", "path": "/api/inventory/{id}",
        "params": {"id": "integer", "status": "string"}, "required": ["status"]
      }]
    }
  }
}
```

The API still enforces its own per-user permissions. Registering an action does
not authorize every visitor to execute it. Preview sessions remain read-only,
including previews of an admin widget.

## Activity

**Activity** has a **Chat** filter: *Owner / admin* lists sign-ins, tool calls and
actions from the admin assistant; *Member / visitor* lists the customer assistant's
signed-in members and public visitors. The Actor column labels each row as an
owner/admin, member or visitor chat. The filter reads the existing audit metadata,
so it also covers events recorded before it was added.

If a Confirm or Cancel request fails before the Hub used the action (for example a
lost connection or a temporary identity check failure), the card's buttons become
available again. The Hub consumes an action atomically, so a retry can never send
a write twice; an action already handled or expired stays closed.

Local verification commands and evidence are saved in the repository at
`postman/simulations/embed-assistants.context.md`.
