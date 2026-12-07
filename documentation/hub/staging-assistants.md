# Public and Login embeds, with admin settings (staging)

Each application has at most two embeds, each with its own snippet:

- **Public**: for visitors who have not signed in. It reads only what is open to
  everyone and never changes data.
- **Login**: for everyone who signs in, whatever the sign-in method (API login,
  the token the page already has, or the admin identity). The Hub asks the
  application who signed in. When it reports an allowed admin role, that user is
  an administrator and chats with the **Admins** settings in this same embed;
  everyone else is a customer.

The Admins settings (instructions, skills, tools, confirmed actions) have no
snippet of their own. Choosing an embed or sending a role from the browser never
grants admin access: only the application's identity response does.

## Contract

The admin `/connectors/{id}/embed` endpoints accept an optional
`audience=public|customer|admin` query parameter (default `customer`, the Login
embed). `admin` reads and saves the Admins settings; their `snippet` and
`page_url` are null, and the public widget routes treat them as missing. Signed-in
users, previews and revocation use the Login embed (`customer`). Each listed user
carries `role` (`customer` or `admin`), recorded at sign-in. The settings include
`instructions`, `allowed_skills` (null: all available skills; []: none), and
`allow_actions` (default false, Admins only). Public and customer chats are
always read-only.

At sign-in to the Login embed the Hub calls `admin_auth.me_path` with the user's
token. An allowed role makes the session an admin session; anything else makes
it a customer session when the application also has `user_auth`, and refuses the
sign-in when it has only `admin_auth`. Before every admin turn and every action
the role is checked again: a user who lost it chats as a customer. While the
Admins settings are off, administrators chat with the customer settings.

Custom API endpoint lists may contain `admin_auth`, with the same login/token
fields as `user_auth`, plus a required `me_path`, `role_path` and `admin_roles`.
The Hub checks the role at sign-in, before each admin turn and before an action.
Public access may coexist with admin authentication. Either auth object can
select a `source` to use a separate authenticated API for login and identity.

`sources` is an optional object mapping a stable name to `{base_url, auth}`.
`auth` is `none` (public) or `user_token` (the authenticated user's token).
Each resource may select a `source` and `audience` (`public`, `customer`,
`admin`, `both`). `public` endpoints are read-only (GET). The Public embed reads
them without any credential, also in an application whose other endpoints are
read with the signed-in user's token; signed-in users can read them too. With
`public_chat: true` the Public embed reads every customer endpoint instead.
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
database. Every existing snippet keeps working: a public-API customer widget
becomes the Public embed, and an admin widget becomes the Admins settings of the
Login embed. When the application had no sign-in embed yet, the admin widget's
snippet becomes the Login embed and its settings move to the new Admins row.
Existing admin sessions keep the admin role.

## Setup

1. In **Endpoints** or **Embed**, open **Customer Service** or **Admin Assistant**
   (in **Embed**: **Public**, or **Login** with **Settings for Customers / Admins**).
   Each tab has three steps: API connection, access, and endpoints. Use the main
   application API, an existing source, or enter another API URL.
2. Customer Service offers public access, a member token, or API login, and only
   GET endpoints. Tick **Also for visitors who have not signed in** on an endpoint
   to make the Public embed read it. Admin Assistant requires token/API login, an
   identity endpoint, role response path and accepted roles (for example
   `owner, admin`).
3. Add endpoints in the assistant's own tab; their audience and selected API
   source are assigned automatically. Save each assistant separately. Unsaved
   drafts survive switching assistant tabs. Existing shared resources remain
   available under **resource lama dipakai bersama**; **Editor lanjutan** retains
   the combined editor for shared resources and per-resource source overrides.
   For a new API URL, save before using Send. The Send probe only sends GET
   requests; it cannot execute a mutation while configuring the application.
4. In **Embed**, open **Public** or **Login**. Save each embed's instructions,
   allowed skills/tools and permitted website origins. Under **Login**, switch
   **Settings for** to **Admins** for the administrators' instructions, skills,
   tools and data actions, and turn them on. Data actions start disabled; enable
   them deliberately when ready. Every embed inherits the application's model,
   common instructions, welcome message and limits from **Chat**.
5. Put the Public snippet on public pages and the Login snippet on pages for
   signed-in users. A page already signed in passes its user's token in
   `data-token`, the same for customers and administrators. Never expose a Hub
   client key or provider key in the website.

A page normally shows one of the two: Public for visitors, Login once someone is
signed in. Use `HubChat.forWidget(publicId).setToken(token)` or assign
`HubChat.forWidget(publicId).getToken` to renew the token.
`HubChat.setToken` remains the default for the first widget.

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
including previews of an administrator.

## Activity

**Activity** has a **Chat** filter: *Owner / admin* lists sign-ins, tool calls and
actions of users who signed in as administrators; *Member / visitor* lists
customers who signed in and public visitors. The Actor column labels each row as an
owner/admin, member or visitor chat. The filter reads the existing audit metadata,
so it also covers events recorded before it was added.

If a Confirm or Cancel request fails before the Hub used the action (for example a
lost connection or a temporary identity check failure), the card's buttons become
available again. The Hub consumes an action atomically, so a retry can never send
a write twice; an action already handled or expired stays closed.

Local verification commands and evidence are saved in the repository at
`postman/simulations/embed-assistants.context.md`.
