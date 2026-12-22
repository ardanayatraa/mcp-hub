# Embedded chat

Put an app's AI chat on any website with one line of HTML. It answers from the app's own API: visitors read
public data, signed-in users read only what the app lets them see, and administrators can make changes after
confirming each one. The console's **Embed guide** (Docs → Embed guide) walks admins through the same setup.

```html
<script src="https://YOUR-HUB/api/embed/v1/embed.js" data-widget="w_..." async></script>
```

## Two embeds per app

| Embed | Who | Snippet | Can change data |
|---|---|---|---|
| **Public** | Visitors who have not signed in | its own | never |
| **Login** | Everyone who signs in, whatever the method | its own | never, except for administrators |
| **Admin settings** | Login users whose role the app reports as an allowed admin role | none: they use the Login snippet | only with *confirmed data actions* on, and each change is confirmed |

At sign-in the Hub asks the app who the user is (`admin_auth.me_path`). An allowed role gives that user the
Admin settings (their own instructions, endpoints, skills and confirmed actions) inside the Login embed, checked
again on every turn. Choosing an embed or sending a role from the browser never grants admin access.

## How it works

```
Website (any)                 MCP Hub                                   Your app (its own API)
─────────────                 ───────────────────────────────────       ──────────────────────
snippet → chat button   →     widget page (iframe, Hub origin)
                              1. sign-in: page token or form ────────→  GET /api/me (or POST /api/login)
                              2. stores the token encrypted
                              3. chat turn: model + tools ───────────→  GET /api/... with
                                                                         Authorization: Bearer <user token>
```

- The widget runs in an iframe served by the Hub, so the host page's scripts cannot read the sign-in
  form or the session. The page may only be framed by the sites you list (CSP `frame-ancestors`).
- The Hub keeps each user's app token **encrypted**, plus the display name the app returns. Passwords
  are never stored. The widget holds only a random session id.
- Every call carries that user's own token, so the app's own permissions decide what comes back.
- Public and customer chats are read-only. Rate and daily limits count per user.

## Set it up

All of it happens on the app's **Embed** tab (the endpoint list is part of it) and its **Chat** tab.

1. **Apps → Set up Embed.** Enter the name, base URL and, if the API needs one for the connection itself, its API
   key. You land on the Embed tab.
2. **Customer chat endpoints** (Embed tab, Public or Login selected): add one card per read endpoint and press
   **Send** to test it; tick the **Fields AI may see**. Choose the **Embed access method**: *Public API — no
   sign-in*, *Use an existing token* (the page hands over its user's token, recommended) or *Sign in through the
   API*. Tick *Also for visitors who have not signed in* on endpoints the Public embed may read. Set the identity
   endpoint (`me_path`, with `name_path` and `id_path`) so users have names and saved conversations follow them.
3. **Admin chat endpoints** (optional, Embed tab with *Admin settings* selected): the admin identity endpoint, the
   role location and the allowed roles, then endpoints that may also be POST, PUT, PATCH or DELETE. Switch *Admin
   settings on*, and *Enable confirmed data actions* if administrators may change data.
4. **Chat tab:** turn the chat on and choose the provider and model (from **AI providers**), instructions,
   welcome message and suggested questions. Every embed of the app uses them.
5. **Test and activate the app** (buttons at the top). A protected endpoint answering 401 without a user counts
   as reachable.
6. **Embed tab, Public or Login:** list the websites that may show it (`https://www.example.com`, one per line),
   pick a title, colour and button position, switch it on and copy the snippet. The **Setup** list at the top of
   the tab shows what is still missing.
7. **Limit this assistant's tools (advanced)** narrows the endpoints one embed may call; by default it may call
   all of them. A developer only needs a Hub account with the **App admin** role for that app (Team) to manage
   endpoints and embeds.

JSON for the same setup (the advanced editor accepts it), for a login API:

```json
{
  "user_auth": { "login_path": "/api/login", "fields": ["email", "password"],
                 "token_path": "token", "me_path": "/api/me", "name_path": "name", "id_path": "id" },
  "resources": {
    "order": { "name": "My orders", "fields": { "order_number": "string", "status": "string", "total": "integer" },
               "endpoints": [ { "name": "my_orders", "path": "/api/my/orders", "result_path": "data" } ] }
  }
}
```

## No login API: use the token the page already has

The simplest setup needs nothing new from the app. The page the chat sits on is already signed in, so it hands
the chat the token its user already has, and the app only has to accept that token on the read routes you listed.

In the endpoint list, choose **Use an existing token** as the Embed access method. That is `"user_auth": {}` in
JSON. Then put the token on the Login embed's snippet:

```html
<!-- a server-rendered page: print the signed-in user's token -->
<script src="https://YOUR-HUB/api/embed/v1/embed.js" data-widget="w_..." data-token="{{ $userToken }}" async></script>
```

```js
// a single-page app that already holds the user's token (and renews it)
HubChat.setToken(auth.token);                       // whenever it changes
HubChat.getToken = () => auth.refresh();            // optional: the chat asks when the app says it expired
```

- The token reaches the widget in the iframe's URL fragment, which no server ever receives. The Hub stores it
  encrypted and sends it as `Authorization: Bearer …` to the routes you registered, nothing else.
- `me_path` is recommended: with it the Hub asks the app whose token this is (and shows the name), and refuses a
  token the app does not know. Without it any token opens a chat session (listed as an unnamed user); a wrong token
  then fails when the chat reads, and the chat asks the page for a new one. The same token is never retried.
- `data-lang="id"` or `data-lang="en"` fixes the chat's language; by default it follows the visitor's browser.
- When the AI model fails, visitors see a plain "try again" message; the provider's details stay in Activity and in
  the admin's Chat Agent preview.
- If the app answers 401 during an admin's Chat Agent preview, that user's stored session ends too: the token is dead.
- If the user signs out of the page and another signs in, the new token replaces the old chat session.
- If the app answers 401 to the user's token while chatting, that chat session ends at once and the page has to
  hand over a fresh token.
- Use a short-lived token. If the page has no token (a cookie-session site), have its server create a read-only
  one for the session, for example Laravel Sanctum `$user->createToken('chat', ['read'], now()->addHours(12))`,
  and revoke it on logout. That is one line, not a login API.
- Show the chat only on pages where the user is signed in.

## Or let the chat ask for email and password

Choose **Sign in through the API** and give the app's login path. The Hub posts the form, keeps the
token that comes back and uses it the same way. This suits an app whose login API already exists.

## Chat Agent

**Chat Agent** in the menu shows any embedded chat as its users see it:

- **A new visitor:** sign in with a test account, exactly like a user.
- **A signed-in user:** pick a name to see their view. This preview is read-only, lasts 30 minutes,
  needs an admin who may change the app, and is recorded in Activity as that admin.

## Saved conversations and memory

Signed-in users can pick up where they left off: the chat reopens their last conversation after a reload,
offers **Continue: …** when they come back, and lists their saved conversations (☰), with **+** for a new
one. Conversations are encrypted, kept 30 days, visible only to that user, and not saved in an admin preview.

To keep them (and memory, when it is turned on for the app) across sign-ins, return the user's id from
`me_path`, for example `{"id": 11, "name": "Andi"}`. Use `id_path` when it sits elsewhere
(`"id_path": "data.id"`). The Hub stores only a keyed hash of it.

## Attachments, reports and the code sandbox

- **Attachments** (signed-in users): photos, PDF, Excel, CSV and text files. Images go to the model as images;
  documents arrive as text with emails, phone numbers and ID numbers masked first.
- **Code sandbox** (administrators only, on by default): short Python scripts on attached files, in a separate
  container with no network and a read-only file system. Scripts can hand back Word, Excel, PowerPoint, PDF, CSV
  or chart files as download cards.
- **Confirmed changes** (administrators only): the assistant reads the records first, shows a numbered plan when
  several changes are needed, and every change is a card the administrator confirms. It then reports what changed.

## Reports to download

Ask the chat for a report ("buatkan laporan PDF penjualan minggu ini") and it answers with a short
message, a **View** button and a **Download** button. The tables come from the user's own data, read with their access; the
link works for 24 hours. See [Chat: PDF reports](../documentation/hub/chat.md#pdf-reports).

## Security notes

- The sign-in endpoint is limited per visitor address; the app should rate-limit its own login too.
- **Change id** in the Embed tab stops an old snippet. **Sign out** (one user or everyone) revokes stored tokens.
- **Monitoring** shows chat traffic per app (signed-in users and public visitors), response times and the most
  common reasons requests were refused or failed. **Activity** records every turn and tool call.
- On a server whose front proxy adds `X-Frame-Options: DENY` to every response, give the widget page
  its own location so the backend's CSP applies, as in `infra/nginx.conf`:

  ```nginx
  location ~ ^/api/embed/v1/w/[^/]+$ {
      proxy_pass $backend;
      add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
      add_header X-Content-Type-Options "nosniff" always;
      add_header Referrer-Policy "no-referrer" always;
  }
  ```
