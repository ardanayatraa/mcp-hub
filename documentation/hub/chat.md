# Chat and the model gateway

Provider credentials stay in the Hub. Application servers use scoped client keys; browsers never receive provider keys, Hub client keys, or delegation secrets.

| Integration | API | Use case |
|---|---|---|
| Hub chat | `/chat/v1/config`, `/chat/v1/turn` | Conversations using Hub tools and chat settings |
| Model gateway | `/gateway/v1/models`, `/gateway/v1/chat/completions` | Application-managed orchestration |
| Laravel SDK/UI | `Gateway`, `/mcp-hub/chat` | Integration with host identity and permissions |

## Configuration

Add a provider under AI providers, save its key, test the connection, then select the application's chat provider and model. Set its gateway model allowlist and monthly budget. Enable chat when using Hub chat, then call the API from the application server with actor context.

For an embedded chat, open **Embed → Choose model**. The provider and model saved on the application's **Chat** tab run every embed of the application. The application's access mode and data permissions still apply.

Each application has a Public embed and a Login embed; administrators get their own
settings inside the Login embed, with additional API sources and confirmed data
actions. See [Public and Login embeds, with admin settings](staging-assistants.md).
The console's **Docs → Embed guide** walks through the whole setup.

Custom providers support these protocols:

| API protocol | Base URL example | Completion endpoint | Default authentication |
|---|---|---|---|
| OpenAI-compatible | `https://gateway.example.com/v1` | `/chat/completions` | `Authorization: Bearer …` |
| Anthropic-compatible | `https://gateway.example.com/v1` | `/messages` | `x-api-key` |

Choose **Custom Anthropic-compatible** in **AI providers → Add provider**, or change **API protocol** in the provider form. Both protocols support a named authentication header, bearer authentication, or no key. Use a model with tool calling for app data. The Anthropic-compatible transport sends basic Messages requests with `anthropic-version: 2023-06-01`; a different version can be set in extra headers. It supports ordinary and streamed answers and tool results without requiring Anthropic-specific beta features.

If the server has no `/models` endpoint, set **Default model** to its exact model ID so **Add and test** can test a minimal completion. The Model gateway keeps its OpenAI-style public API and translates requests when the selected upstream provider uses Messages.

!!! important "Production model access must be configured"
    Production rejects discovery and completions until the allowlist and budget are set. An empty list or a zero budget does not mean unlimited access.

## Embed access

Choose **Metode akses Embed** in the endpoint editor (Simple or Advanced):

| Mode | Visitor experience | API credentials |
|---|---|---|
| Public API — tanpa login | Chat opens immediately | Public endpoints, without a connection key or user token |
| Pakai token yang sudah ada | The host page supplies its signed-in user's token with `data-token`; set the identity path (for example `/api/me`) so the Hub can verify it | That user's token |
| Login via API | The visitor signs in using the configured API login form | The token returned by the login API |

New Custom API connections created with **Public API — tanpa API key** start with public Embed access selected. Save the endpoints, test and activate the app, configure its model, then enable Embed. For an existing app, explicitly choose the access mode and save endpoints. Existing private or unconfigured endpoint lists are never published automatically.

The JSON endpoint list represents public access with `"public_chat": true`. It cannot be combined with `user_auth` or a connection credential. Public visitors receive a temporary guest session automatically; no login form, account token, or stored user link is needed. Public chat can only read the configured tools and fields, cannot use user memory, and retains per-client message limits when a visitor reopens the chat. Turning Embed off or rotating the widget invalidates access. A public endpoint returning 401 is an API configuration problem, so the widget does not ask the visitor to sign in.

The widget follows the visitor's browser language (English or Indonesian). Add `data-lang="id"` or `data-lang="en"` to the snippet to fix it. The Chat Agent preview uses the dashboard's language.

## PDF reports

When a user asks for a report, PDF or something to download, the assistant can call the built-in
`create_pdf_report` tool. The model writes only the title, summary and section text; each table names a
read tool the turn may already call (usually `run_report`) with its arguments. The Hub runs those calls
with the same permissions and audit as any other call, draws the tables and simple bar charts itself, and
shows a **Download** button under the answer. The model never writes or sees the link.

In the embedded chat the card also has a **View** button. It widens the chat panel over a dimmed page and
shows the PDF inside it: the widget fetches the file itself and frames it from a `blob:` URL, so its CSP
allows only `frame-src blob:` and the download link keeps `frame-ancestors 'none'`. Escape, the close
button or a click on the backdrop closes it. Browsers that cannot show a PDF inline (most phones) get a
short note and the Download button instead.

When a signed-in user's conversation is saved, each answer keeps its report cards (name, link, size and
expiry, never the file itself), so they come back after a refresh or when the conversation is opened from
history. The model is never sent them. After 24 hours the card stays as a grey record marked expired,
without buttons, and the user can ask for the report again. Public visitors have no saved conversations,
so for them a refresh starts an empty chat.

The PDF reads like a business document rather than a data export: a header with the business name the
model takes from the data, KPI cards, tables with readable column labels and an optional total row,
highlights, a conclusion, and a footer with the page number. A4, with long tables carried onto the next
page with their header row repeated.

- **Numbers come from the data.** The model names a section, column and operation (count, sum, average,
  min, max) for each KPI card, and a column plus highest or lowest for each highlight. The Hub computes them
  from every row the tool returned (up to 5,000), and works out a highlight's share of the total. A card it
  cannot compute is left out.
- **Formats follow the user's language.** Money as `Rp41.028.000` (the report's `currency`, IDR by
  default), dates as `7 Des 2026` in the reader's zone (Asia/Jakarta for Indonesian unless the report says
  otherwise), booleans as Ya/Tidak or Aktif/Nonaktif. Money columns are recognised by name (price, harga,
  total, nilai...) when the model does not set a format. Prices, ratings and ids are not added up in totals.
- **Nothing technical is printed.** No app, connection, tool or database names (the PDF's author is the
  business, not the system), no raw field names such as `count` or `sum_total`, no True/False, and none of
  the tool's own summary sentence ("record(s)", "Showing...", "group(s)"). Resource aliases ("also called")
  are also kept out of the step titles shown in the chat.
- The tool is offered only when the turn can read data, and only with tools that turn can read. It cannot
  call write tools.
- Text with personal data is refused. A user can make 10 reports an hour.
- Files are kept 24 hours, then the link stops working and the regular clean-up deletes them. Anyone with
  the link can download it in that time, so treat it like the report itself.
- Each report is audited as `chat.file_create` under the turn's trace.

## History and memory

Through `/chat/v1/turn` the Hub stores no conversation: the application sends history with each request. Memory is a separate optional feature, encrypted per user. Audit metadata and report files have different lifecycles.

The **embedded chat** saves each signed-in user's conversations so they can continue later: the widget offers
"Continue: …" and a list of saved conversations (delete per conversation, new chat button). They are
encrypted, kept 30 days after the last message (newest 20 per user, last 60 messages each), never shown
to admins, and never saved during an admin preview. When `me_path`'s answer includes the user's id
(`id_path`, default `id`), conversations and memory follow the user across sign-ins; without it they last
one widget session and memory stays off.

Laravel's `Gateway::turn()` uses non-streaming JSON. The Hub streaming contract is documented in the [API reference](../reference/admin-api.md) for custom clients.

Write tools (create, update, delete) are offered only when the user's current message asks for a change, for example "create", "cancel" or "mark as paid", or in Indonesian "buat", "buatkan", "bikinin", "tambahkan", "ubah", "batalkan" or "tandai". Questions such as "pesanan yang batal ada berapa?" only read. Every change is still a proposal the user approves in the application.

Show a pending proposal as awaiting user approval. Approval remains inside the application's authenticated session. See [Laravel chat](../laravel/chat.md) and [CRUD proposals](../laravel/commands.md).
