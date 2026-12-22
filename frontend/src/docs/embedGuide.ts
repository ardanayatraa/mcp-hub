// Embedded chat guide: the console's default setup, from adding an API to the snippet on a website.
// Written in English and Indonesian; the page shows the one that matches the console's language.
// Code examples use https://hub.example.com, replaced on the page with this Hub's own address.

import type { GuideMeta, GuideSection } from "@/docs/guide";

const SNIPPET = String.raw`<script src="https://hub.example.com/api/embed/v1/embed.js" data-widget="w_your_widget_id" async></script>`;

const SNIPPET_TOKEN = String.raw`<!-- Login embed on a server-rendered page (Laravel Blade): pass the signed-in user's token -->
@auth
<script src="https://hub.example.com/api/embed/v1/embed.js"
        data-widget="w_your_widget_id"
        data-token="{{ $chatToken }}"
        async></script>
@endauth`;

const SPA_TOKEN = String.raw`// A single-page app that already holds the user's token
HubChat.setToken(auth.token);              // call again whenever the token changes
HubChat.getToken = () => auth.refresh();   // optional: the chat asks for a new one when the API says it expired`;

const SANCTUM = String.raw`// No API token yet (cookie-session site)? Make a short read token per session, revoke it on logout.
$chatToken = $request->user()->createToken('chat', ['read'], now()->addHours(12))->plainTextToken;`;

const ME_JSON = String.raw`{
  "id": 11,
  "name": "Andi",
  "role": "seller"
}`;

const EN_GUIDE: GuideMeta = {
  badge: "Embed guide",
  title: "Embedded chat",
  summary: "Put an AI chat on your website that answers from your own API. Visitors get a public chat, signed-in users see only their own data, and administrators can make confirmed changes, all from one snippet per embed.",
  meta: ["For Hub admins and developers", "Setup in about 15 minutes", "Updated December 2026"],
};

const EN_SECTIONS: GuideSection[] = [
  {
    id: "overview",
    title: "How it works",
    body: [
      "Every app in the Hub is an API you register: its address and the endpoints the chat may call. Each app has **two embeds**, each with its own snippet: **Public** for visitors who have not signed in, and **Login** for everyone who signs in. The chat runs in a frame served by the Hub, so the website's own scripts never see the sign-in or the conversation.",
      "There is no third snippet for administrators. They sign in to the same Login embed; when your API reports that the user has an allowed role, the Hub gives them the **Admin settings** (their own instructions, endpoints and, if you allow it, confirmed changes). The role is checked again on every message, and nothing sent from the browser can grant it.",
    ],
    table: {
      head: ["In the console", "What it is"],
      rows: [
        ["App", "Your API: base address, optional API key, and the endpoints the chat may call."],
        ["Endpoint", "One request, such as `GET /api/my/orders`. Each endpoint becomes a tool the AI can use."],
        ["Public embed", "For visitors. Reads only endpoints marked for visitors, never changes data."],
        ["Login embed", "For signed-in users. Every call carries that user's own token, so your API decides what they see."],
        ["Admin settings", "Settings for administrators inside the Login embed. No snippet of its own."],
        ["Chat tab", "The AI model, instructions, welcome message and suggested questions shared by every embed of the app."],
        ["Chat Agent", "A preview of any embed exactly as its users see it."],
      ],
    },
  },
  {
    id: "quick-start",
    title: "Quick start",
    body: ["The shortest path from nothing to a working chat bubble. The step numbers match the sections below."],
    steps: [
      "**Apps → Set up Embed**: enter the app's name, base URL and, if the API needs one, its API key. (Step 1)",
      "On the app's **Embed** tab, add endpoints, press **Send** to test each one, and choose how users sign in. (Step 2)",
      "Optional: set up **Admin settings** so administrators get their own assistant in the Login embed. (Step 3)",
      "On the **Chat** tab, switch the chat on and choose the model. (Step 4)",
      "Press **Test** and **Activate** at the top, list the websites that may show the chat, switch the embed on and copy its snippet. (Step 5)",
      "Check it in **Chat Agent**, then paste the snippet before `</body>` on your site. (Step 6)",
    ],
  },
  {
    id: "add-api",
    title: "Add your API",
    step: 1,
    body: ["Open **Apps → Set up Embed** and fill in the form. You land on the app's Embed tab when you save."],
    table: {
      head: ["Field", "What to enter"],
      rows: [
        ["App name", "The name people know, for example Your App."],
        ["App key", "A unique lowercase id, for example `your_app`. It cannot change later."],
        ["Base URL", "The API's address, for example `https://app.example.com`. The Hub calls only endpoints you list under it."],
        ["Environment", "Development, Test, Staging or Production. It shows next to the app's name."],
        ["How the API checks the connection", "**Public API — no API key**, **Bearer token** or **API key in a header**. A key is stored encrypted and never shown to the AI. Users' own sign-in is set in the next step, not here."],
        ["Advanced settings", "Timeout (100 to 30,000 ms) and the TLS certificate check."],
      ],
    },
  },
  {
    id: "endpoints",
    title: "Add endpoints and choose how users sign in",
    step: 2,
    body: [
      "The Embed tab has the endpoint list for the **Customer chat** (used by the Public and Login embeds). Add one card per endpoint: a name, the method and the address, for example `/api/my/orders`. Press **Send** to call it: the Hub shows what came back, finds where the records are and lists their fields.",
      "Then choose the **Embed access method**:",
    ],
    table: {
      head: ["Access method", "When to use it"],
      rows: [
        ["Public API — no sign-in", "The data is open to everyone, such as a product catalogue. Visitors chat right away."],
        ["Use an existing token", "Recommended for sites where users are already signed in. The page hands the chat the user's token on the snippet (`data-token`); your API must accept that token on the endpoints you listed."],
        ["Sign in through the API", "Your API has a login route that returns a token. The chat shows a sign-in form and keeps the token, encrypted."],
      ],
    },
    list: [
      "**Fields AI may see**: only the fields you tick reach the AI, whatever else the API returns. Names that look personal or secret (email, phone, password, token and similar) are always blocked.",
      "**Also for visitors who have not signed in** on an endpoint makes it readable in the Public embed, sent without a token. Leave it off for anything personal.",
      "**More options** on a card: where the records are in the answer, parameters (`{id}` in the address becomes a required parameter) and fixed, non-secret headers.",
      "Set the **identity endpoint** (for example `/api/me`) with the name and user ID in its answer. With it the Hub knows who signed in, shows their name, refuses tokens your API does not know, and lets users continue saved conversations after they sign in again.",
      "Endpoints for the Customer chat are always read-only (GET). Press **Save Customer chat API** when the list is done. **Limit this assistant's tools (advanced)** lower on the tab narrows which endpoints one embed may call; by default it may call all of them.",
    ],
    files: [
      { path: "GET /api/me", lang: "json", kind: "snippet", caption: "What the identity endpoint should answer (role is only needed for Admin settings)", code: ME_JSON },
    ],
  },
  {
    id: "admins",
    title: "Admin settings (optional)",
    step: 3,
    body: [
      "Choose **Admin settings** in the Embed tab's left column. Administrators keep using the Login embed's snippet; this only decides what they get once your API says they are an administrator.",
    ],
    steps: [
      "Under **2. Admin chat access**, choose **How admins sign in**: usually **Use the admin token from the website**.",
      "Fill in the **Admin identity endpoint** (for example `/api/me`), the **Role location in the response** (for example `role`) and the **Allowed roles** (for example `admin, seller`).",
      "Add the endpoints administrators may use. They may include POST, PUT, PATCH and DELETE.",
      "Write instructions for administrators if they need any, switch **Admin settings on**, and switch on **Enable confirmed data actions** if they may change data. Save both the Admin chat API and the settings.",
    ],
    after: [
      "Every change is shown as a card the administrator confirms first; several changes come as a numbered plan. Customers and visitors never get endpoints that change data. Users who were already signed in need to sign in again to pick up a new role.",
    ],
  },
  {
    id: "model",
    title: "Choose the model and the chat's voice",
    step: 4,
    body: [
      "The app's **Chat** tab holds what every embed of the app shares. Switch the chat on, then:",
    ],
    list: [
      "**Model provider** and **Model**: the providers come from **AI providers** in the menu, where a super admin adds keys (Claude, or any OpenAI-compatible or Anthropic-compatible server). With other providers pick a model that supports tool calling.",
      "**Instructions for the assistant**, in your users' words, for example: Amounts are in IDR. Keep answers short. The Hub's safety rules always apply on top.",
      "**Welcome message** and up to six **Suggested questions**, shown when a user opens the chat.",
      "**Tool steps per answer** and **Messages per user per day** (0 means no limit).",
    ],
    after: [
      "Each embed can add its own instructions on top of these in the Embed tab, under **Instructions for this assistant**.",
    ],
  },
  {
    id: "publish",
    title: "Activate and copy the snippet",
    step: 5,
    body: [
      "Press **Test** at the top of the app page (an endpoint that answers 401 without a user still counts as reachable), then **Activate**. The **Setup** list at the top of the Embed tab shows what is still missing.",
      "Choose **Public** or **Login** in the left column. For each: set the title, colour and button position, list the **Websites that may show it** (scheme and host, one per line, for example `https://www.example.com`), switch the embed on and copy the **Chat bubble script**. The live preview shows how it will look.",
    ],
    files: [
      { path: "index.html", lang: "html", kind: "snippet", caption: "Paste before </body> on the websites you listed", code: SNIPPET },
      { path: "layout.blade.php", lang: "html", kind: "snippet", caption: "Login embed with the token the page already has: no sign-in form", code: SNIPPET_TOKEN },
      { path: "app.js", lang: "js", kind: "snippet", caption: "Single-page apps hand over and renew the token from script", code: SPA_TOKEN },
      { path: "ChatToken.php", lang: "php", kind: "snippet", caption: "A site without API tokens can make one read token per session", code: SANCTUM },
    ],
    list: [
      "Show the Login embed only on pages where the user is signed in. When another user signs in, the new token replaces the old chat session.",
      "`data-lang=\"id\"` or `data-lang=\"en\"` fixes the chat's language; by default it follows the visitor's browser.",
      "**Change id** stops an old snippet, for example one copied to another site. **Sign out** or **Sign everyone out** (Login embed) ends stored sessions.",
      "**Session length (days)** sets how long a sign-in lasts in the Login embed.",
    ],
  },
  {
    id: "chat-agent",
    title: "Check it in Chat Agent",
    step: 6,
    body: [
      "**Chat Agent** in the menu (or **Try in Chat Agent** on the Embed tab) opens any embed as its users see it, in a chat window or phone size.",
    ],
    list: [
      "**A new visitor**: sign in with a test account, exactly like a user.",
      "**A signed-in user**: pick a name to see their view. This preview is read-only, lasts 30 minutes and is recorded in Activity under your name.",
      "When the model fails, visitors see a plain \"try again\" message; the provider's reason is shown here and in Activity.",
    ],
  },
  {
    id: "using",
    title: "What users can do in the chat",
    body: ["Users ask in plain words; the AI picks the endpoints, reads with the user's own access and answers in Markdown with tables and lists."],
    table: {
      head: ["Feature", "Who", "How it works"],
      rows: [
        ["Answers from your data", "Everyone", "Public visitors read only visitor endpoints; signed-in users read with their own token."],
        ["Saved conversations", "Signed-in users", "The chat reopens the last conversation and lists earlier ones (☰), with **+** for a new one. Encrypted, kept 30 days, only for that user. Needs the user ID from the identity endpoint."],
        ["Attachments", "Signed-in users", "Photos, PDF, Excel, CSV and text files. Emails, phone numbers and ID numbers in documents are masked before the model sees them."],
        ["Reports and files", "Signed-in users", "\"Make a PDF report of this week's sales\" gives a card with **View** and **Download** (link valid 24 hours)."],
        ["Code sandbox", "Administrators", "Short Python scripts on attached files, for totals, Word or Excel files and charts, in a separate container without internet."],
        ["Confirmed changes", "Administrators", "Only with confirmed data actions on. Each change waits for the administrator's confirmation, then the assistant reports what changed."],
      ],
    },
  },
  {
    id: "monitor",
    title: "Monitoring and team",
    body: ["Where to look once the chat is live:"],
    list: [
      "**Monitoring**: a live board of chat traffic per app (signed-in users and public visitors), a requests timeline, response times and the most common reasons requests were refused or failed, each with what to do.",
      "**Overview**: active apps, calls and response time over 24 hours, 7 or 30 days.",
      "**Activity**: every chat turn, endpoint call and configuration change, with who, which app, the result and a trace id.",
      "**Team** (super admins): add people. An **App admin** can manage the apps assigned to them, including endpoints and embeds; an **Auditor** can only look.",
    ],
  },
  {
    id: "troubleshooting",
    title: "Troubleshooting",
    body: ["The most common problems and what fixes them."],
    table: {
      head: ["You see", "Usual cause", "Fix"],
      rows: [
        ["The embed switch cannot be turned on", "A setup step is missing", "Follow the **Setup** list on the Embed tab: endpoints, access method, app active, chat on."],
        ["The chat does not appear on the site", "The site is not in **Websites that may show it**, or a proxy adds `X-Frame-Options: DENY`", "Add the exact scheme and host (`https://www.example.com`). On the server, give the widget page its own proxy location (see the deployment docs)."],
        ["Users are asked to sign in again and again", "The token on `data-token` is expired or not accepted by the endpoints", "Hand over a fresh token, or set `HubChat.getToken`. Check the endpoint with **Send** while signed in as a test user."],
        ["Every user shows as Unnamed user", "No identity endpoint", "Set the identity endpoint with the name and user ID in its answer."],
        ["An administrator gets the customer chat", "The role is missing from the identity answer, not in **Allowed roles**, or **Admin settings on** is off", "Fix the role location and list, switch Admin settings on, and have the user sign in again."],
        ["The chat says to try again", "The model provider refused or failed", "Read the reason in Chat Agent or Activity; check the key under **AI providers** or pick another model on the Chat tab."],
        ["An answer misses some data", "The field is not ticked under **Fields AI may see**, or the endpoint is limited for that embed", "Tick the field, or check **Limit this assistant's tools (advanced)**."],
      ],
    },
  },
  {
    id: "security",
    title: "Security and privacy",
    body: ["What the Hub guarantees, in short:"],
    list: [
      "Your API keeps its data. The Hub stores settings, encrypted keys and user tokens, encrypted saved conversations and an activity log.",
      "Passwords are never stored. The widget holds only a random session id; user tokens stay encrypted in the Hub and are sent only to the endpoints you registered.",
      "Public visitors and customers can only read. Changes exist only in the admin chat, only when you allow them, and only after the administrator confirms each one.",
      "Fields that look personal or secret never reach the model, and the same masking applies to attachments and sandbox output.",
      "The chat page can only be shown on the websites you list, and its sign-in is rate-limited per visitor.",
    ],
  },
];

const ID_GUIDE: GuideMeta = {
  badge: "Panduan Embed",
  title: "Chat sematan (Embed)",
  summary: "Pasang chat AI di website Anda yang menjawab dari API Anda sendiri. Pengunjung mendapat chat publik, pengguna yang login hanya melihat datanya sendiri, dan admin bisa melakukan perubahan setelah konfirmasi, cukup satu snippet per embed.",
  meta: ["Untuk admin Hub dan developer", "Penyiapan sekitar 15 menit", "Diperbarui Desember 2026"],
};

const ID_SECTIONS: GuideSection[] = [
  {
    id: "overview",
    title: "Cara kerjanya",
    body: [
      "Setiap aplikasi di Hub adalah API yang Anda daftarkan: alamatnya dan endpoint yang boleh dipanggil chat. Setiap aplikasi punya **dua embed**, masing-masing dengan snippet sendiri: **Publik** untuk pengunjung yang belum login, dan **Login** untuk semua orang yang login. Chat berjalan di frame yang disajikan Hub, jadi script website tidak pernah melihat proses login maupun percakapannya.",
      "Tidak ada snippet ketiga untuk admin. Admin login di embed Login yang sama; jika API Anda melaporkan bahwa pengguna punya role yang diizinkan, Hub memberinya **Pengaturan admin** (instruksi, endpoint, dan, jika Anda izinkan, perubahan data yang dikonfirmasi). Role dicek ulang di setiap pesan, dan tidak ada yang dikirim dari browser yang bisa memberikan role itu.",
    ],
    table: {
      head: ["Di console", "Artinya"],
      rows: [
        ["Aplikasi", "API Anda: alamat dasar, API key (opsional), dan endpoint yang boleh dipanggil chat."],
        ["Endpoint", "Satu request, misalnya `GET /api/my/orders`. Setiap endpoint menjadi tool yang bisa dipakai AI."],
        ["Embed Publik", "Untuk pengunjung. Hanya membaca endpoint yang ditandai untuk pengunjung, tidak pernah mengubah data."],
        ["Embed Login", "Untuk pengguna yang login. Setiap panggilan membawa token pengguna itu sendiri, jadi API Anda yang menentukan apa yang mereka lihat."],
        ["Pengaturan admin", "Pengaturan untuk admin di dalam embed Login. Tidak punya snippet sendiri."],
        ["Tab Chat", "Model AI, instruksi, pesan sambutan, dan pertanyaan saran yang dipakai semua embed aplikasi."],
        ["Agen Chat", "Pratinjau embed mana pun persis seperti yang dilihat penggunanya."],
      ],
    },
  },
  {
    id: "quick-start",
    title: "Mulai cepat",
    body: ["Jalur terpendek sampai bubble chat berfungsi. Nomor langkah sesuai dengan bagian di bawah."],
    steps: [
      "**Aplikasi → Siapkan Embed**: isi nama aplikasi, base URL dan, jika API membutuhkannya, API key-nya. (Langkah 1)",
      "Di tab **Embed** aplikasi, tambahkan endpoint, tekan **Kirim** untuk menguji tiap endpoint, lalu pilih cara pengguna login. (Langkah 2)",
      "Opsional: siapkan **Pengaturan admin** agar admin mendapat asisten sendiri di embed Login. (Langkah 3)",
      "Di tab **Chat**, aktifkan chat dan pilih modelnya. (Langkah 4)",
      "Tekan **Uji** lalu **Aktifkan** di bagian atas, isi website yang boleh menampilkan chat, aktifkan embed, dan salin snippet-nya. (Langkah 5)",
      "Cek di **Agen Chat**, lalu tempel snippet sebelum `</body>` di website Anda. (Langkah 6)",
    ],
  },
  {
    id: "add-api",
    title: "Tambahkan API Anda",
    step: 1,
    body: ["Buka **Aplikasi → Siapkan Embed** dan isi formulirnya. Setelah disimpan, Anda langsung masuk ke tab Embed aplikasi."],
    table: {
      head: ["Kolom", "Isi dengan"],
      rows: [
        ["Nama aplikasi", "Nama yang dikenal orang, misalnya Your App."],
        ["Kunci aplikasi", "ID unik huruf kecil, misalnya `your_app`. Tidak bisa diubah nanti."],
        ["Base URL", "Alamat API, misalnya `https://app.example.com`. Hub hanya memanggil endpoint yang Anda daftarkan di bawah alamat ini."],
        ["Environment", "Development, Test, Staging, atau Production. Tampil di samping nama aplikasi."],
        ["Cara API memeriksa koneksi", "**API publik — tanpa API key**, **Bearer token**, atau **API key di header**. Key disimpan terenkripsi dan tidak pernah diperlihatkan ke AI. Login milik pengguna diatur di langkah berikutnya, bukan di sini."],
        ["Pengaturan lanjutan", "Timeout (100 sampai 30.000 ms) dan pemeriksaan sertifikat TLS."],
      ],
    },
  },
  {
    id: "endpoints",
    title: "Tambahkan endpoint dan pilih cara pengguna login",
    step: 2,
    body: [
      "Tab Embed berisi daftar endpoint untuk **Chat pelanggan** (dipakai embed Publik dan Login). Tambahkan satu kartu per endpoint: nama, metode, dan alamat, misalnya `/api/my/orders`. Tekan **Kirim** untuk memanggilnya: Hub menampilkan jawabannya, menemukan letak datanya, dan mendaftar field-nya.",
      "Lalu pilih **Metode akses Embed**:",
    ],
    table: {
      head: ["Metode akses", "Kapan dipakai"],
      rows: [
        ["API publik — tanpa login", "Datanya terbuka untuk semua orang, misalnya katalog produk. Pengunjung langsung bisa chat."],
        ["Pakai token yang sudah ada", "Disarankan untuk website yang penggunanya sudah login. Halaman menyerahkan token pengguna lewat snippet (`data-token`); API Anda harus menerima token itu di endpoint yang didaftarkan."],
        ["Login melalui API", "API Anda punya route login yang mengembalikan token. Chat menampilkan form login dan menyimpan tokennya secara terenkripsi."],
      ],
    },
    list: [
      "**Field yang boleh dilihat AI**: hanya field yang dicentang yang sampai ke AI, apa pun yang dikembalikan API. Nama yang terlihat pribadi atau rahasia (email, telepon, password, token, dan sejenisnya) selalu diblokir.",
      "Centang **Juga untuk pengunjung yang belum masuk** pada endpoint agar bisa dibaca di embed Publik, dikirim tanpa token. Biarkan mati untuk data pribadi.",
      "**Opsi lain** di kartu: letak data di jawaban, parameter (`{id}` di alamat menjadi parameter wajib), dan header tetap yang tidak rahasia.",
      "Isi **endpoint identitas** (misalnya `/api/me`) beserta nama dan ID pengguna di jawabannya. Dengan ini Hub tahu siapa yang login, menampilkan namanya, menolak token yang tidak dikenal API Anda, dan pengguna bisa melanjutkan percakapan tersimpan setelah login lagi.",
      "Endpoint Chat pelanggan selalu hanya-baca (GET). Tekan **Simpan API Chat pelanggan** setelah daftar selesai. **Batasi tool asisten ini (lanjutan)** di bagian bawah tab mempersempit endpoint yang boleh dipanggil satu embed; secara bawaan semua boleh.",
    ],
    files: [
      { path: "GET /api/me", lang: "json", kind: "snippet", caption: "Jawaban yang diharapkan dari endpoint identitas (role hanya perlu untuk Pengaturan admin)", code: ME_JSON },
    ],
  },
  {
    id: "admins",
    title: "Pengaturan admin (opsional)",
    step: 3,
    body: [
      "Pilih **Pengaturan admin** di kolom kiri tab Embed. Admin tetap memakai snippet embed Login; bagian ini hanya menentukan apa yang mereka dapat setelah API Anda menyatakan mereka admin.",
    ],
    steps: [
      "Di **2. Akses Chat admin**, pilih **Cara admin masuk**: biasanya **Pakai token admin dari website**.",
      "Isi **Endpoint identitas admin** (misalnya `/api/me`), **Lokasi role pada respons** (misalnya `role`), dan **Role yang diizinkan** (misalnya `admin, seller`).",
      "Tambahkan endpoint yang boleh dipakai admin. Boleh termasuk POST, PUT, PATCH, dan DELETE.",
      "Tulis instruksi khusus admin bila perlu, aktifkan **Pengaturan admin aktif**, dan aktifkan **Aktifkan aksi data yang dikonfirmasi** jika admin boleh mengubah data. Simpan API Chat admin dan pengaturannya.",
    ],
    after: [
      "Setiap perubahan tampil sebagai kartu yang harus dikonfirmasi admin dulu; beberapa perubahan sekaligus muncul sebagai rencana bernomor. Pelanggan dan pengunjung tidak pernah mendapat endpoint yang mengubah data. Pengguna yang sudah login perlu login ulang agar role barunya terbaca.",
    ],
  },
  {
    id: "model",
    title: "Pilih model dan gaya bicara chat",
    step: 4,
    body: [
      "Tab **Chat** aplikasi berisi pengaturan yang dipakai bersama semua embed aplikasi. Aktifkan chat, lalu:",
    ],
    list: [
      "**Penyedia model** dan **Model**: daftar penyedia berasal dari **Penyedia AI** di menu, tempat super admin menambahkan key (Claude, atau server yang kompatibel dengan OpenAI atau Anthropic). Untuk penyedia selain Claude, pilih model yang mendukung tool calling.",
      "**Instruksi untuk asisten**, dengan bahasa pengguna Anda, misalnya: Nominal dalam Rupiah. Jawab singkat. Aturan keamanan Hub selalu berlaku di atasnya.",
      "**Pesan sambutan** dan maksimal enam **Pertanyaan saran**, tampil saat pengguna membuka chat.",
      "**Langkah tool per jawaban** dan **Pesan per pengguna per hari** (0 berarti tanpa batas).",
    ],
    after: [
      "Setiap embed bisa menambah instruksinya sendiri di tab Embed, pada **Instruksi untuk asisten ini**.",
    ],
  },
  {
    id: "publish",
    title: "Aktifkan dan salin snippet",
    step: 5,
    body: [
      "Tekan **Uji** di bagian atas halaman aplikasi (endpoint yang menjawab 401 tanpa pengguna tetap dianggap bisa dijangkau), lalu **Aktifkan**. Daftar **Penyiapan** di atas tab Embed menunjukkan apa yang masih kurang.",
      "Pilih **Publik** atau **Login** di kolom kiri. Untuk masing-masing: atur judul, warna, dan posisi tombol, isi **Situs web yang boleh menampilkannya** (skema dan host, satu per baris, misalnya `https://www.example.com`), aktifkan embed, lalu salin **Skrip bubble chat**. Pratinjau langsung menunjukkan tampilannya.",
    ],
    files: [
      { path: "index.html", lang: "html", kind: "snippet", caption: "Tempel sebelum </body> di website yang Anda daftarkan", code: SNIPPET },
      { path: "layout.blade.php", lang: "html", kind: "snippet", caption: "Embed Login dengan token yang sudah dimiliki halaman: tanpa form login", code: SNIPPET_TOKEN },
      { path: "app.js", lang: "js", kind: "snippet", caption: "Aplikasi satu halaman menyerahkan dan memperbarui token lewat script", code: SPA_TOKEN },
      { path: "ChatToken.php", lang: "php", kind: "snippet", caption: "Website tanpa token API bisa membuat satu token baca per sesi", code: SANCTUM },
    ],
    list: [
      "Tampilkan embed Login hanya di halaman saat pengguna sudah login. Jika pengguna lain login, token barunya menggantikan sesi chat yang lama.",
      "`data-lang=\"id\"` atau `data-lang=\"en\"` mengunci bahasa chat; secara bawaan mengikuti bahasa browser pengunjung.",
      "**Ganti ID** menghentikan snippet lama, misalnya yang disalin ke website lain. **Keluar** atau **Keluarkan semua orang** (embed Login) mengakhiri sesi yang tersimpan.",
      "**Durasi sesi (hari)** menentukan berapa lama login bertahan di embed Login.",
    ],
  },
  {
    id: "chat-agent",
    title: "Cek di Agen Chat",
    step: 6,
    body: [
      "**Agen Chat** di menu (atau **Coba di Agen Chat** di tab Embed) membuka embed mana pun seperti yang dilihat penggunanya, dalam ukuran jendela chat atau ponsel.",
    ],
    list: [
      "**Pengunjung baru**: login dengan akun uji, persis seperti pengguna.",
      "**Pengguna yang sudah login**: pilih namanya untuk melihat tampilannya. Pratinjau ini hanya-baca, berlaku 30 menit, dan tercatat di Aktivitas atas nama Anda.",
      "Jika model gagal, pengunjung hanya melihat pesan \"coba lagi\"; alasan dari penyedia model terlihat di sini dan di Aktivitas.",
    ],
  },
  {
    id: "using",
    title: "Apa yang bisa dilakukan pengguna di chat",
    body: ["Pengguna bertanya dengan bahasa biasa; AI memilih endpoint, membaca dengan akses pengguna itu sendiri, dan menjawab dalam Markdown dengan tabel dan daftar."],
    table: {
      head: ["Fitur", "Untuk siapa", "Cara kerjanya"],
      rows: [
        ["Jawaban dari data Anda", "Semua", "Pengunjung publik hanya membaca endpoint pengunjung; pengguna yang login membaca dengan token miliknya."],
        ["Percakapan tersimpan", "Pengguna yang login", "Chat membuka percakapan terakhir dan mendaftar yang sebelumnya (☰), dengan **+** untuk percakapan baru. Terenkripsi, disimpan 30 hari, hanya untuk pengguna itu. Butuh ID pengguna dari endpoint identitas."],
        ["Lampiran", "Pengguna yang login", "Foto, PDF, Excel, CSV, dan file teks. Email, nomor telepon, dan nomor identitas di dokumen disamarkan sebelum dilihat model."],
        ["Laporan dan file", "Pengguna yang login", "\"Buatkan laporan PDF penjualan minggu ini\" menghasilkan kartu dengan tombol **Lihat** dan **Unduh** (link berlaku 24 jam)."],
        ["Sandbox kode", "Admin", "Script Python singkat untuk file yang dilampirkan, untuk total, file Word atau Excel, dan grafik, di container terpisah tanpa internet."],
        ["Perubahan dengan konfirmasi", "Admin", "Hanya jika aksi data yang dikonfirmasi aktif. Setiap perubahan menunggu konfirmasi admin, lalu asisten melaporkan apa yang berubah."],
      ],
    },
  },
  {
    id: "monitor",
    title: "Pemantauan dan tim",
    body: ["Tempat yang perlu dilihat setelah chat aktif:"],
    list: [
      "**Pemantauan**: papan langsung lalu lintas chat per aplikasi (pengguna yang login dan pengunjung publik), linimasa request, waktu respons, dan alasan paling sering request ditolak atau gagal, masing-masing dengan saran tindakan.",
      "**Ringkasan**: aplikasi aktif, jumlah panggilan, dan waktu respons dalam 24 jam, 7, atau 30 hari.",
      "**Aktivitas**: setiap giliran chat, panggilan endpoint, dan perubahan pengaturan, lengkap dengan siapa, aplikasi mana, hasil, dan trace id.",
      "**Tim** (super admin): tambahkan orang. **Admin aplikasi** bisa mengelola aplikasi yang ditugaskan kepadanya, termasuk endpoint dan embed; **Auditor** hanya bisa melihat.",
    ],
  },
  {
    id: "troubleshooting",
    title: "Pemecahan masalah",
    body: ["Masalah yang paling sering muncul dan cara memperbaikinya."],
    table: {
      head: ["Yang terlihat", "Penyebab umum", "Perbaikan"],
      rows: [
        ["Tombol embed tidak bisa diaktifkan", "Ada langkah penyiapan yang belum selesai", "Ikuti daftar **Penyiapan** di tab Embed: endpoint, metode akses, aplikasi aktif, chat aktif."],
        ["Chat tidak muncul di website", "Website belum ada di **Situs web yang boleh menampilkannya**, atau proxy menambahkan `X-Frame-Options: DENY`", "Tambahkan skema dan host yang persis (`https://www.example.com`). Di server, beri halaman widget location proxy sendiri (lihat dokumen deployment)."],
        ["Pengguna terus diminta login ulang", "Token di `data-token` kedaluwarsa atau tidak diterima endpoint", "Serahkan token baru, atau atur `HubChat.getToken`. Cek endpoint dengan **Kirim** sambil login sebagai pengguna uji."],
        ["Semua pengguna tampil sebagai Pengguna tanpa nama", "Endpoint identitas belum diisi", "Isi endpoint identitas beserta nama dan ID pengguna di jawabannya."],
        ["Admin malah mendapat chat pelanggan", "Role tidak ada di jawaban identitas, tidak ada di **Role yang diizinkan**, atau **Pengaturan admin aktif** mati", "Perbaiki lokasi dan daftar role, aktifkan Pengaturan admin, lalu minta pengguna login ulang."],
        ["Chat meminta untuk mencoba lagi", "Penyedia model menolak atau gagal", "Baca alasannya di Agen Chat atau Aktivitas; cek key di **Penyedia AI** atau pilih model lain di tab Chat."],
        ["Jawaban tidak memuat sebagian data", "Field belum dicentang di **Field yang boleh dilihat AI**, atau endpoint dibatasi untuk embed itu", "Centang field-nya, atau cek **Batasi tool asisten ini (lanjutan)**."],
      ],
    },
  },
  {
    id: "security",
    title: "Keamanan dan privasi",
    body: ["Yang dijamin Hub, singkatnya:"],
    list: [
      "API Anda tetap memegang datanya. Hub menyimpan pengaturan, key dan token pengguna yang terenkripsi, percakapan tersimpan yang terenkripsi, serta log aktivitas.",
      "Password tidak pernah disimpan. Widget hanya memegang ID sesi acak; token pengguna tetap terenkripsi di Hub dan hanya dikirim ke endpoint yang Anda daftarkan.",
      "Pengunjung publik dan pelanggan hanya bisa membaca. Perubahan data hanya ada di chat admin, hanya jika Anda mengizinkannya, dan hanya setelah admin mengonfirmasi tiap perubahan.",
      "Field yang terlihat pribadi atau rahasia tidak pernah sampai ke model, dan penyamaran yang sama berlaku untuk lampiran dan output sandbox.",
      "Halaman chat hanya bisa ditampilkan di website yang Anda daftarkan, dan login-nya dibatasi per pengunjung.",
    ],
  },
];

export function embedGuide(language: "en" | "id"): { guide: GuideMeta; sections: GuideSection[] } {
  return language === "id" ? { guide: ID_GUIDE, sections: ID_SECTIONS } : { guide: EN_GUIDE, sections: EN_SECTIONS };
}
