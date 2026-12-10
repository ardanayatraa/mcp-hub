(function () {
  "use strict";
  var app = document.getElementById("app");
  var id = app.getAttribute("data-widget");
  var api = "/api/embed/v1/w/" + encodeURIComponent(id);
  var storeKey = "hubEmbed:" + id;
  // The page may choose the language (data-lang on the loader, or the Hub's preview); otherwise the browser's.
  var langMatch = /(?:^|[#&])lang=(en|id)(?:&|$)/.exec(location.hash);
  var lang = langMatch ? langMatch[1] : (navigator.language || "en").toLowerCase().indexOf("id") === 0 ? "id" : "en";
  var T = {
    en: { signIn: "Sign in", signInTo: "Sign in to %s", signInHint: "Use your %s account. Only you can see your data.",
      signOut: "Sign out", working: "Signing in…", type: "Type a message…", unavailable: "This chat is not available right now.",
      failed: "Something went wrong. Try again.", reading: "Reading", read: "Read", failedRead: "Could not read", preview: "Admin preview as %s · read-only",
      signedAs: "Signed in as %s", expired: "Your session ended. Sign in again.", offline: "Can't reach the chat. Check your connection.",
      hostOnly: "Open this chat from a page where you are signed in.", reconnecting: "Reconnecting…", publicChat: "Public chat", opening: "Opening chat…",
      publicData: "The requested data is not available publicly.", modelDown: "The assistant is having trouble right now. Try again in a moment.", confirm: "Confirm", cancel: "Cancel", pending: "Nothing changes until you confirm.", actUpdate: "Confirm this change", actCreate: "Confirm adding this", actDelete: "Delete this?", deleteNow: "Delete", actDeleteHint: "Once confirmed, it is deleted for good.", actRecord: "Record", actGone: "This request has expired or was already used. Ask the assistant again.", actDenied: "The app refused this change. Your account may not be allowed to make it.", actInvalid: "The app did not accept these values. Check them and ask the assistant again.", actMissing: "The item to change could not be found.", yes: "Yes", no: "No", empty: "(empty)", completed: "Action completed", cancelled: "Action cancelled", skills: "Skills", runSkill: "Run skill", prepared: "Prepared", download: "Download", view: "View", fileExpires: "Link works for 24 hours", previewLoading: "Opening the report…", previewGone: "This report has expired. Ask the assistant to make it again.", previewFailed: "The report could not be opened. Try downloading it.", previewUnsupported: "This device cannot show a PDF here. Download it to open it.", fileGone: "Deleted after 24 hours · ask the assistant to make it again", closePreview: "Close preview", history: "Conversations", newChat: "New chat", continueLast: "Continue: %s", noHistory: "No saved conversations yet.", remove: "Delete", back: "Back to chat", kept: "Conversations are kept for 30 days.",
      thinking: "Understanding your question…", verifying: "Checking the change…", attach: "Attach a photo or file", runningCode: "Running Python…", removeFile: "Remove", fileTooBig: "%s is too large to attach.", fileType: "This kind of file can't be attached.", tooManyFiles: "You can attach up to %s files.", fileFailed: "This file could not be read.", fetching: "Getting %s…", preparing: "Preparing %s…",
      reporting: "Putting the numbers together…", makingPdf: "Making your PDF report…", remembering: "Checking what I remember…",
      checking: "Checking a few things…", composing: "Writing the answer…", almost: "almost there" },
    id: { signIn: "Masuk", signInTo: "Masuk ke %s", signInHint: "Gunakan akun %s kamu. Hanya kamu yang bisa melihat datamu.",
      signOut: "Keluar", working: "Sedang masuk…", type: "Ketik pesan…", unavailable: "Chat ini sedang tidak tersedia.",
      failed: "Terjadi kesalahan. Coba lagi.", reading: "Membaca", read: "Dibaca:", failedRead: "Gagal membaca", preview: "Pratinjau admin sebagai %s · hanya baca",
      signedAs: "Masuk sebagai %s", expired: "Sesi kamu berakhir. Silakan masuk lagi.", offline: "Chat tidak bisa dihubungi. Periksa koneksimu.",
      hostOnly: "Buka chat ini dari halaman tempat kamu sudah login.", reconnecting: "Menyambungkan ulang…", publicChat: "Chat publik", opening: "Membuka chat…",
      publicData: "Data yang diminta tidak tersedia untuk akses publik.", modelDown: "Asisten sedang bermasalah. Coba lagi sebentar lagi.", confirm: "Konfirmasi", cancel: "Batalkan", pending: "Belum ada yang berubah sampai kamu menekan Konfirmasi.", actUpdate: "Konfirmasi perubahan", actCreate: "Konfirmasi penambahan", actDelete: "Hapus data ini?", deleteNow: "Hapus", actDeleteHint: "Setelah dikonfirmasi, data ini dihapus dan tidak bisa dikembalikan.", actRecord: "Data", actGone: "Permintaan ini sudah kedaluwarsa atau sudah dipakai. Minta asisten menyiapkannya lagi.", actDenied: "Aplikasi menolak perubahan ini. Mungkin akunmu tidak diizinkan melakukannya.", actInvalid: "Aplikasi tidak menerima nilai ini. Periksa lagi lalu minta asisten mengulang.", actMissing: "Data yang mau diubah tidak ditemukan.", yes: "Ya", no: "Tidak", empty: "(kosong)", completed: "Aksi selesai", cancelled: "Aksi dibatalkan", skills: "Skill", runSkill: "Jalankan skill", prepared: "Disiapkan", download: "Unduh", view: "Lihat", fileExpires: "Link berlaku 24 jam", previewLoading: "Membuka laporan…", previewGone: "Laporan ini sudah kedaluwarsa. Minta asisten membuatnya lagi.", previewFailed: "Laporan tidak bisa dibuka. Coba unduh saja.", previewUnsupported: "Perangkat ini tidak bisa menampilkan PDF di sini. Unduh untuk membukanya.", fileGone: "Sudah dihapus (lewat 24 jam) · minta asisten membuatnya lagi", closePreview: "Tutup pratinjau", history: "Riwayat percakapan", newChat: "Percakapan baru", continueLast: "Lanjutkan: %s", noHistory: "Belum ada percakapan tersimpan.", remove: "Hapus", back: "Kembali ke chat", kept: "Percakapan disimpan selama 30 hari.",
      thinking: "Sedang memahami pertanyaanmu…", verifying: "Mengecek perubahannya…", attach: "Lampirkan foto atau file", runningCode: "Menjalankan Python…", removeFile: "Hapus", fileTooBig: "%s terlalu besar untuk dilampirkan.", fileType: "Jenis file ini tidak bisa dilampirkan.", tooManyFiles: "Maksimal %s file per pesan.", fileFailed: "File ini tidak bisa dibaca.", fetching: "Mengambil data %s…", preparing: "Menyiapkan %s…",
      reporting: "Menghitung datanya…", makingPdf: "Membuat laporan PDF…", remembering: "Mengecek catatan…",
      checking: "Sedang mengecek…", composing: "Menyusun jawaban…", almost: "sebentar lagi ya" }
  }[lang];
  var MODEL_CODES = ["MODEL_ERROR", "MODEL_BUSY", "CHAT_NOT_CONFIGURED", "INTERNAL"];
  function t(key, value) { return T[key].replace("%s", value == null ? "" : value); }

  var main = document.getElementById("main");
  var composer = document.getElementById("composer");
  var input = document.getElementById("input");
  var send = document.getElementById("send");
  var attachButton = document.getElementById("attach");
  var fileInput = document.getElementById("file");
  var pendingBox = document.getElementById("pending");
  // Files waiting to go with the next message: { name, media_type, data (base64), ready }.
  var pending = [];
  var signout = document.getElementById("signout");
  var newChat = document.getElementById("newchat");
  var historyButton = document.getElementById("historybtn");
  var banner = document.getElementById("banner");
  var config = null;
  var history = [];
  var busy = false;
  // The saved conversation this chat continues (signed-in users only); kept so a reload picks it up again.
  var conversationKey = storeKey + ":conversation";
  var conversationId = null;
  try { conversationId = localStorage.getItem(conversationKey); } catch (e) { /* private mode */ }
  function setConversation(value) {
    conversationId = value || null;
    try { value ? localStorage.setItem(conversationKey, value) : localStorage.removeItem(conversationKey); } catch (e) { /* private mode */ }
  }
  var volatileToken = null;

  // An admin preview arrives in the fragment (never sent to a server) and lives only in memory.
  var preview = null;
  var match = /(?:^|[#&])preview=([^&]+)/.exec(location.hash);
  if (match) preview = decodeURIComponent(match[1]);
  // The page the chat sits on is already signed in to the app: it hands over the user's app token.
  var host = null;
  var hostMatch = /(?:^|[#&])host=([^&]+)/.exec(location.hash);
  if (hostMatch) host = decodeURIComponent(hostMatch[1]);
  var hostTries = 0;
  var hostError = "";
  // The page may renew its token while the chat is open.
  window.addEventListener("message", function (event) {
    var data = event.data;
    if (event.source !== window.parent || !data || data.widget !== id) return;
    // The page around the chat asks to close the report preview (its backdrop was clicked).
    if (data.hubEmbedPreview === "close") { closePreview(); return; }
    if (typeof data.hubEmbedToken !== "string") return;
    // The same token again would only repeat the failure that made us ask for a new one.
    if (data.hubEmbedToken === host) return;
    host = data.hubEmbedToken;
    hostTries = 0;
    hostError = "";
    load();
  });
  function askHost() {
    if (window.parent !== window) window.parent.postMessage({ hubEmbed: id, action: "need-token" }, "*");
  }
  if (match || hostMatch) {
    try { history_replace(); } catch (e) { /* ignore */ }
  }
  function history_replace() { window.history.replaceState(null, "", location.pathname); }
  function stored() { try { return localStorage.getItem(storeKey); } catch (e) { return null; } }
  function store(value) { volatileToken = value; try { value ? localStorage.setItem(storeKey, value) : localStorage.removeItem(storeKey); } catch (e) { /* private mode */ } }
  function token() { return preview || volatileToken || stored(); }
  function headers(json) {
    var h = { Accept: "application/json" };
    if (json) h["Content-Type"] = "application/json";
    var value = token();
    if (value) h.Authorization = "Bearer " + value;
    return h;
  }

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }
  // Line icons, drawn like the header's. Each entry is one or more SVG paths separated by "|".
  var ICONS = {
    check: "M20 6 9 17l-5-5", x: "M6 6l12 12M18 6 6 18", plus: "M12 5v14M5 12h14", back: "M19 12H5M12 19l-7-7 7-7",
    download: "M12 3v12M7 10l5 5 5-5M5 21h14", eye: "M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z|M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z",
    file: "M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z|M14 3v5h5", trash: "M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14",
    pencil: "M12 20h9|M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z", clip: "M21.4 11.1l-9.2 9.2a6 6 0 0 1-8.5-8.5l9.2-9.2a4 4 0 0 1 5.7 5.7l-9.2 9.2a2 2 0 0 1-2.8-2.8l8.5-8.5",
    lock: "M5 11h14v10H5z|M8 11V7a4 4 0 0 1 8 0v4", zap: "M13 2 4 14h7l-1 8 9-12h-7z",
    chat: "M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"
  };
  function icon(name, size) {
    var s = size || 16;
    return '<svg width="' + s + '" height="' + s + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" ' +
      'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      ICONS[name].split("|").map(function (d) { return '<path d="' + d + '"/>'; }).join("") + "</svg>";
  }
  // An element with an icon in front of its text.
  function iconed(tag, cls, name, text, size) {
    var node = el(tag, cls);
    node.innerHTML = icon(name, size || 14);
    if (text != null) node.appendChild(document.createTextNode(text));
    return node;
  }
  // A button that is only an icon; its label is read out and shown on hover.
  function iconButton(name, label, cls) {
    var button = el("button", "icon-btn" + (cls ? " " + cls : ""));
    button.type = "button"; button.innerHTML = icon(name);
    button.setAttribute("aria-label", label); button.title = label;
    return button;
  }
  function escapeHtml(text) {
    return text.replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; });
  }
  function inline(text) {
    var out = escapeHtml(text);
    out = out.replace(/`([^`]+)`/g, "<code>$1</code>");
    out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    out = out.replace(/(^|[^*\w])\*([^*\n]+)\*(?!\w)/g, "$1<em>$2</em>");
    return out;
  }
  function cells(line) {
    return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map(function (cell) { return cell.trim(); });
  }
  var ROW = /^\s*\|.*\|\s*$/;
  var RULE = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;
  var BULLET = /^\s*[-*\u2022]\s+/;
  var NUMBER = /^\s*\d+[.)]\s+/;
  // A small, safe Markdown subset: everything is escaped first, then headings, lists, tables and code are built.
  function render(text) {
    var lines = text.replace(/\r/g, "").split("\n");
    var out = [];
    var i = 0;
    while (i < lines.length) {
      var line = lines[i];
      if (/^\s*$/.test(line)) { i++; continue; }
      if (/^```/.test(line)) {
        var code = [];
        i++;
        while (i < lines.length && !/^```/.test(lines[i])) code.push(lines[i++]);
        i++;
        out.push("<pre><code>" + escapeHtml(code.join("\n")) + "</code></pre>");
        continue;
      }
      if (ROW.test(line) && i + 1 < lines.length && RULE.test(lines[i + 1])) {
        var head = cells(line);
        var aligns = cells(lines[i + 1]).map(function (rule) { return /^:-+:$/.test(rule) ? "center" : /-:$/.test(rule) ? "right" : "left"; });
        i += 2;
        var rows = [];
        while (i < lines.length && ROW.test(lines[i])) rows.push(cells(lines[i++]));
        out.push("<div class='tw'><table><thead><tr>" + head.map(function (cell, n) {
          return "<th class='a-" + (aligns[n] || "left") + "'>" + inline(cell) + "</th>";
        }).join("") + "</tr></thead><tbody>" + rows.map(function (row) {
          return "<tr>" + head.map(function (_cell, n) {
            return "<td class='a-" + (aligns[n] || "left") + "'>" + inline(row[n] || "") + "</td>";
          }).join("") + "</tr>";
        }).join("") + "</tbody></table></div>");
        continue;
      }
      var heading = /^(#{1,4})\s+(.*)$/.exec(line);
      if (heading) { out.push("<h4>" + inline(heading[2]) + "</h4>"); i++; continue; }
      if (BULLET.test(line)) {
        var items = [];
        while (i < lines.length && BULLET.test(lines[i])) items.push(lines[i++].replace(BULLET, ""));
        out.push("<ul>" + items.map(function (item) { return "<li>" + inline(item) + "</li>"; }).join("") + "</ul>");
        continue;
      }
      if (NUMBER.test(line)) {
        var numbered = [];
        while (i < lines.length && NUMBER.test(lines[i])) numbered.push(lines[i++].replace(NUMBER, ""));
        out.push("<ol>" + numbered.map(function (item) { return "<li>" + inline(item) + "</li>"; }).join("") + "</ol>");
        continue;
      }
      var para = [];
      while (i < lines.length && !/^\s*$/.test(lines[i]) && !/^```/.test(lines[i]) && !/^(#{1,4})\s+/.test(lines[i])
             && !BULLET.test(lines[i]) && !NUMBER.test(lines[i])
             && !(ROW.test(lines[i]) && i + 1 < lines.length && RULE.test(lines[i + 1]))) para.push(lines[i++]);
      out.push("<p>" + para.map(inline).join("<br>") + "</p>");
    }
    return out.join("");
  }
  function scroll() { main.scrollTop = main.scrollHeight; }

  document.getElementById("close").addEventListener("click", function () {
    if (window.parent !== window) window.parent.postMessage({ hubEmbed: id, action: "close" }, "*");
  });
  signout.addEventListener("click", function () {
    fetch(api + "/sign-out", { method: "POST", headers: headers(false) }).catch(function () {});
    store(null);
    history = [];
    setConversation(null);
    load();
  });
  newChat.addEventListener("click", function () {
    if (busy) return;
    history = [];
    setConversation(null);
    chat();
  });
  historyButton.addEventListener("click", function () { if (!busy) showHistory(); });

  function getJson(path, method) {
    return fetch(api + path, { method: method || "GET", headers: headers(false) })
      .then(function (response) { return response.json(); })
      .then(function (body) {
        if (!body || !body.success) throw new Error((body && body.error && body.error.message) || T.failed);
        return body.data;
      });
  }

  // Opens a saved conversation: its messages become this chat's history and the next message continues it.
  function openConversation(conversation) {
    message("…");
    return getJson("/conversations/" + encodeURIComponent(conversation))
      .then(function (data) {
        history = data.messages || [];
        setConversation(history.length ? data.id : null);
        chat();
      })
      .catch(function () { history = []; setConversation(null); chat(); });
  }

  function showHistory() {
    composer.hidden = true;
    main.innerHTML = "";
    var panel = el("div", "history");
    var top = el("div", "history-top");
    var back = iconButton("back", T.back);
    back.addEventListener("click", function () { chat(); });
    top.appendChild(back);
    top.appendChild(el("h2", null, T.history));
    panel.appendChild(top);
    var start = iconed("button", "history-new", "plus", T.newChat, 16); start.type = "button";
    start.addEventListener("click", function () { history = []; setConversation(null); chat(); });
    panel.appendChild(start);
    var list = el("div", "history-list");
    list.appendChild(el("p", "muted center", "…"));
    panel.appendChild(list);
    panel.appendChild(el("p", "foot", T.kept));
    main.appendChild(panel);
    getJson("/conversations").then(function (data) {
      list.innerHTML = "";
      if (!data.conversations.length) { list.appendChild(el("p", "muted center", T.noHistory)); return; }
      data.conversations.forEach(function (item) {
        var row = el("div", "history-row" + (item.id === conversationId ? " current" : ""));
        var open = el("button", "history-open"); open.type = "button";
        open.innerHTML = icon("chat");
        var words = el("span");
        words.appendChild(el("strong", null, item.title));
        var when = new Date(item.updated_at);
        words.appendChild(el("span", "muted", isNaN(when) ? "" : when.toLocaleString(lang === "id" ? "id-ID" : "en-US", { dateStyle: "medium", timeStyle: "short" })));
        open.appendChild(words);
        open.addEventListener("click", function () { openConversation(item.id); });
        var drop = iconButton("trash", T.remove, "history-drop");
        drop.addEventListener("click", function () {
          drop.disabled = true;
          getJson("/conversations/" + encodeURIComponent(item.id), "DELETE")
            .then(function () {
              row.remove();
              if (item.id === conversationId) { history = []; setConversation(null); }
              if (!list.children.length) list.appendChild(el("p", "muted center", T.noHistory));
            })
            .catch(function () { drop.disabled = false; });
        });
        row.appendChild(open); row.appendChild(drop); list.appendChild(row);
      });
    }).catch(function (exc) { list.innerHTML = ""; list.appendChild(el("p", "error", exc.message || T.failed)); });
  }

  // Signs in with the host page's token unless this browser already holds a session for that same token.
  function hostSignIn() {
    if (!host || preview) return Promise.resolve();
    var key = storeKey + ":host";
    var fingerprint = host.slice(-16);
    var last = null;
    try { last = localStorage.getItem(key); } catch (e) { /* private mode */ }
    if (hostTries === 0 && stored() && last === fingerprint) return Promise.resolve();
    return fetch(api + "/sign-in-token", { method: "POST", headers: headers(true), body: JSON.stringify({ token: host }) })
      .then(function (response) { return response.json(); })
      .then(function (body) {
        if (!body.success) throw new Error((body.error && body.error.message) || T.failed);
        store(body.data.session);
        try { localStorage.setItem(key, fingerprint); } catch (e) { /* private mode */ }
        hostError = "";
      })
      .catch(function (exc) { store(null); hostError = (exc && exc.message) || T.failed; });
  }

  function load() {
    main.innerHTML = "";
    main.appendChild(el("p", "muted center", "…"));
    composer.hidden = true;
    fetch(api + "/config", { headers: headers(false) })
      .then(function (response) { return response.json(); })
      .then(function (body) {
        if (!body || !body.success) throw new Error("config");
        config = body.data;
        document.documentElement.style.setProperty("--accent", config.accent);
        document.getElementById("title").textContent = config.title;
        document.title = config.title;
        if (!config.available) return message(T.unavailable);
        if (config.access_mode === "public") {
          preview = null;
          if (config.user) return chat();
          message(T.opening);
          return fetch(api + "/guest-session", { method: "POST", headers: headers(false) })
            .then(function (response) { return response.json(); })
            .then(function (body) {
              if (!body.success) throw new Error("guest-session");
              store(body.data.session);
              return load();
            });
        }
        if (host && !preview && (hostTries === 0 || (!config.user && hostTries < 2))) {
          if (!config.user) store(null);
          var before = hostTries;
          return hostSignIn().then(function () { if (hostTries === before) hostTries++; return load(); });
        }
        if (!config.user) {
          if (preview) { preview = null; return message(T.expired); }
          // No form when the page signs users in: wait for it to hand over a token.
          if (!config.sign_in.length) { askHost(); return message(hostError || T.hostOnly); }
          return signInForm(hostError || undefined);
        }
        chat();
      })
      .catch(function () { message(T.offline); });
  }

  function message(text) {
    composer.hidden = true;
    main.innerHTML = "";
    main.appendChild(el("p", "muted center", text));
    document.getElementById("user").textContent = "";
    signout.hidden = true;
    newChat.hidden = true;
    historyButton.hidden = true;
  }

  function signInForm(note) {
    composer.hidden = true;
    document.getElementById("user").textContent = "";
    signout.hidden = true;
    banner.hidden = true;
    main.innerHTML = "";
    var form = el("form", "card");
    var badge = el("span", "badge"); badge.innerHTML = icon("lock", 18); form.appendChild(badge);
    form.appendChild(el("h2", null, t("signInTo", config.app)));
    form.appendChild(el("p", "muted", t("signInHint", config.app)));
    if (note) form.appendChild(el("p", "error", note));
    config.sign_in.forEach(function (field) {
      var label = el("label", null, field.label);
      var box = document.createElement("input");
      box.name = field.name;
      box.type = field.type;
      box.required = true;
      box.maxLength = 300;
      box.autocomplete = field.type === "password" ? "current-password" : (field.type === "email" ? "username" : "off");
      label.appendChild(box);
      form.appendChild(label);
    });
    var error = el("p", "error");
    error.hidden = true;
    form.appendChild(error);
    var submit = el("button", "primary", T.signIn);
    submit.type = "submit";
    form.appendChild(submit);
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var fields = {};
      config.sign_in.forEach(function (field) { fields[field.name] = form.elements[field.name].value; });
      submit.disabled = true;
      submit.textContent = T.working;
      error.hidden = true;
      fetch(api + "/sign-in", { method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ fields: fields }) })
        .then(function (response) { return response.json(); })
        .then(function (body) {
          if (!body.success) throw new Error((body.error && body.error.message) || T.failed);
          store(body.data.session);
          load();
        })
        .catch(function (exc) {
          error.textContent = exc.message || T.failed;
          error.hidden = false;
          submit.disabled = false;
          submit.textContent = T.signIn;
        });
    });
    main.appendChild(form);
    var first = form.querySelector("input");
    if (first) first.focus();
  }

  function chat() {
    var name = config.user.name;
    document.getElementById("user").textContent = config.access_mode === "public" ? T.publicChat : name ? t("signedAs", name) : "";
    banner.hidden = !config.user.preview;
    banner.textContent = config.user.preview ? t("preview", name || "—") : "";
    signout.hidden = config.access_mode === "public" || !!config.user.preview || !!host;
    signout.textContent = T.signOut;
    var saving = !!config.history;
    newChat.hidden = !saving; historyButton.hidden = !saving;
    newChat.setAttribute("aria-label", T.newChat); newChat.title = T.newChat;
    historyButton.setAttribute("aria-label", T.history); historyButton.title = T.history;
    if (!saving) setConversation(null);
    // A reload continues the conversation this browser was in.
    if (saving && conversationId && !history.length) return openConversation(conversationId);
    main.innerHTML = "";
    if (config.welcome_message) main.appendChild(bubble("bot", config.welcome_message));
    if (config.suggestions && config.suggestions.length && !history.length) {
      var chips = el("div", "chips");
      config.suggestions.forEach(function (text) {
        var chip = el("button", "chip", text);
        chip.type = "button";
        chip.addEventListener("click", function () { chips.remove(); ask(text); });
        chips.appendChild(chip);
      });
      main.appendChild(chips);
    }
    history.forEach(function (item) {
      if (item.text) main.appendChild(bubble(item.role === "user" ? "user" : "bot", item.text));
      if (item.role === "assistant" && item.files) item.files.forEach(fileCard);
    });
    if (config.skills && config.skills.length) {
      var skills = el("div", "chips");
      config.skills.forEach(function (skill) {
        var button = iconed("button", "chip", "zap", skill.title || skill.key, 12);
        button.type = "button";
        button.addEventListener("click", function () { if (!busy) skillForm(skill); });
        skills.appendChild(button);
      });
      main.appendChild(skills);
    }
    if (saving && !history.length) {
      // Offer to pick up the latest saved conversation.
      getJson("/conversations").then(function (data) {
        var last = data.conversations[0];
        if (!last || busy || history.length || conversationId) return;
        var resume = el("div", "chips resume-row");
        var chip = el("button", "chip resume", t("continueLast", last.title)); chip.type = "button";
        chip.addEventListener("click", function () { if (!busy) openConversation(last.id); });
        resume.appendChild(chip);
        main.insertBefore(resume, main.firstChild ? main.firstChild.nextSibling : null);
      }).catch(function () { /* the chat still works without it */ });
    }
    composer.hidden = false;
    attachButton.hidden = !config.attachments;
    composer.classList.toggle("with-attach", !!config.attachments);
    if (config.attachments) {
      attachButton.setAttribute("aria-label", T.attach); attachButton.title = T.attach;
      fileInput.accept = config.attachments.types.concat([".xlsx", ".csv", ".json", ".txt", ".pdf"]).join(",");
    }
    renderPending();
    input.placeholder = T.type;
    input.focus();
    scroll();
  }

  // Saved messages end with the names of the files they carried; they show as a small line, not the raw marker.
  var ATTACHED = /\s*\[Attached: ([^\]]+)\]$/;
  function bubble(kind, text) {
    var node = el("div", "msg " + kind);
    if (kind === "bot") { node.innerHTML = render(text); return node; }
    var match = ATTACHED.exec(text || "");
    node.textContent = match ? text.slice(0, match.index) : text;
    if (match) node.appendChild(iconed("span", "files", "clip", match[1], 12));
    return node;
  }

  // Attachments: photos are shrunk in the browser first, so they upload quickly and stay small.
  var KINDS = { pdf: "application/pdf", csv: "text/csv", txt: "text/plain", json: "application/json",
    xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    jpg: "image/jpeg", jpeg: "image/jpeg", png: "image/png", webp: "image/webp", gif: "image/gif" };
  function mediaType(file) {
    var extension = String(file.name || "").split(".").pop().toLowerCase();
    var type = file.type && config.attachments.types.indexOf(file.type) >= 0 ? file.type : KINDS[extension];
    return type && config.attachments.types.indexOf(type) >= 0 ? type : null;
  }
  function readBase64(blob) {
    return new Promise(function (resolve, reject) {
      var reader = new FileReader();
      reader.onload = function () { resolve(String(reader.result).split(",")[1] || ""); };
      reader.onerror = function () { reject(reader.error); };
      reader.readAsDataURL(blob);
    });
  }
  function shrink(file) {
    if (!window.createImageBitmap) return Promise.resolve({ blob: file, type: file.type, name: file.name });
    return createImageBitmap(file).then(function (image) {
      var scale = Math.min(1, 1600 / Math.max(image.width, image.height));
      var canvas = document.createElement("canvas");
      canvas.width = Math.round(image.width * scale); canvas.height = Math.round(image.height * scale);
      var context = canvas.getContext("2d");
      context.fillStyle = "#fff"; context.fillRect(0, 0, canvas.width, canvas.height);
      context.drawImage(image, 0, 0, canvas.width, canvas.height);
      return new Promise(function (resolve) {
        canvas.toBlob(function (blob) {
          resolve(blob ? { blob: blob, type: "image/jpeg", name: String(file.name || "photo").replace(/\.[^.]+$/, "") + ".jpg" }
            : { blob: file, type: file.type, name: file.name });
        }, "image/jpeg", 0.85);
      });
    }).catch(function () { return { blob: file, type: file.type, name: file.name }; });
  }
  function notify(text) { main.appendChild(el("p", "foot", text)); scroll(); }
  function addFile(file) {
    if (!config || !config.attachments) return;
    if (pending.length >= config.attachments.max_files) { notify(t("tooManyFiles", config.attachments.max_files)); return; }
    var type = mediaType(file);
    if (!type) { notify(T.fileType); return; }
    var item = { name: file.name || "file", media_type: type, data: "", ready: false };
    pending.push(item); renderPending();
    var prepared = /^image\/(jpeg|png|webp)$/.test(type) ? shrink(file) : Promise.resolve({ blob: file, type: type, name: file.name });
    prepared.then(function (result) {
      if (result.blob.size > config.attachments.max_bytes) throw new Error(t("fileTooBig", item.name));
      item.name = result.name || item.name; item.media_type = result.type || type;
      return readBase64(result.blob);
    }).then(function (data) {
      item.data = data; item.ready = true; renderPending();
    }).catch(function (error) {
      pending = pending.filter(function (other) { return other !== item; }); renderPending();
      notify((error && error.message) || T.fileFailed);
    });
  }
  function renderPending() {
    pendingBox.textContent = "";
    pendingBox.hidden = !pending.length || composer.hidden;
    pending.forEach(function (item) {
      var chip = el("span", "att" + (item.ready ? "" : " loading"));
      chip.innerHTML = icon("clip", 13);
      chip.appendChild(el("span", null, item.name));
      var remove = el("button"); remove.type = "button"; remove.innerHTML = icon("x", 12);
      remove.setAttribute("aria-label", T.removeFile); remove.title = T.removeFile;
      remove.addEventListener("click", function () { pending = pending.filter(function (other) { return other !== item; }); renderPending(); });
      chip.appendChild(remove);
      pendingBox.appendChild(chip);
    });
  }
  attachButton.addEventListener("click", function () { if (!busy) fileInput.click(); });
  fileInput.addEventListener("change", function () {
    Array.prototype.forEach.call(fileInput.files || [], addFile);
    fileInput.value = "";
  });
  input.addEventListener("paste", function (event) {
    var items = (event.clipboardData && event.clipboardData.files) || [];
    if (!items.length || !config || !config.attachments) return;
    event.preventDefault();
    Array.prototype.forEach.call(items, addFile);
  });

  input.addEventListener("input", function () { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight, 120) + "px"; });
  input.addEventListener("keydown", function (event) {
    if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); composer.requestSubmit(); }
  });
  composer.addEventListener("submit", function (event) {
    event.preventDefault();
    var text = input.value.trim();
    if (busy || pending.some(function (item) { return !item.ready; })) return;
    if (!text && !pending.length) return;
    var files = pending.map(function (item) { return { name: item.name, media_type: item.media_type, data: item.data }; });
    pending = []; renderPending();
    ask(text, null, null, null, files.length ? files : null);
  });

  function skillForm(skill) {
    var form = el("form", "card inline");
    form.appendChild(iconed("h4", null, "zap", skill.title || skill.key));
    (skill.arguments || []).forEach(function (arg) {
      var label = el("label", null, arg.description || arg.name);
      var box = el("input");
      box.name = arg.name; box.required = !!arg.required; box.maxLength = 300;
      label.appendChild(box); form.appendChild(label);
    });
    var run = el("button", "primary", T.runSkill); run.type = "submit"; form.appendChild(run);
    var cancel = el("button", "chip", T.cancel); cancel.type = "button";
    cancel.addEventListener("click", function () { form.remove(); }); form.appendChild(cancel);
    form.addEventListener("submit", function (event) {
      event.preventDefault(); if (busy) return;
      var args = {}; (skill.arguments || []).forEach(function (arg) { args[arg.name] = form.elements[arg.name].value; });
      form.remove(); ask("", skill.key, args);
    });
    main.appendChild(form); scroll();
  }

  // Field names the app uses, in words people read. Unknown names are spelled out from the key.
  var FIELD_WORDS = {
    id: { name: "Nama", title: "Judul", description: "Deskripsi", price: "Harga", discount_price: "Harga diskon", sale_price: "Harga promo",
      stock: "Stok", quantity: "Jumlah", qty: "Jumlah", status: "Status", active: "Tampil di toko", is_active: "Tampil di toko",
      featured: "Unggulan", is_featured: "Unggulan", material: "Bahan", category: "Kategori", note: "Catatan", notes: "Catatan",
      weight: "Berat", size: "Ukuran", color: "Warna", sku: "SKU", total: "Total", amount: "Jumlah", date: "Tanggal",
      due_date: "Jatuh tempo", address: "Alamat", phone: "Telepon", email: "Email", type: "Jenis", priority: "Prioritas" },
    en: { is_active: "Active", is_featured: "Featured", qty: "Quantity", discount_price: "Discount price" }
  };
  var MONEY_FIELD = /(^|_)(price|harga|amount|total|cost|fee|biaya|subtotal|nominal)(_|$)/;
  function fieldLabel(key) {
    var words = FIELD_WORDS[lang === "id" ? "id" : "en"];
    if (words[key]) return words[key];
    var text = String(key).replace(/([a-z])([A-Z])/g, "$1 $2").replace(/[_-]+/g, " ").trim();
    return text.charAt(0).toUpperCase() + text.slice(1);
  }
  function fieldValue(key, value) {
    if (value === null || value === "" || value === undefined) return T.empty;
    if (typeof value === "boolean") return value ? T.yes : T.no;
    if (typeof value === "number") {
      var number = value.toLocaleString(lang === "id" ? "id-ID" : "en-US");
      return MONEY_FIELD.test(String(key).toLowerCase()) && lang === "id" ? "Rp" + number : number;
    }
    if (typeof value === "object") return Array.isArray(value) ? value.map(function (item) { return typeof item === "object" ? JSON.stringify(item) : String(item); }).join(", ") : JSON.stringify(value);
    return String(value);
  }
  function actionError(code, message) {
    if (code === "CONFLICT") return T.actGone;
    if (code === "PERMISSION_DENIED" || code === "UPSTREAM_UNAUTHORIZED") return T.actDenied;
    if (code === "VALIDATION_FAILED" || code === "SCHEMA_MISMATCH") return T.actInvalid;
    if (code === "NOT_FOUND") return T.actMissing;
    return code === "RATE_LIMITED" ? (message || T.failed) : T.failed;
  }
  // Errors worth another try: nothing was sent, or the app was briefly out of reach.
  var RETRYABLE = { RATE_LIMITED: 1, UPSTREAM_TIMEOUT: 1, UPSTREAM_UNAVAILABLE: 1, UPSTREAM_ERROR: 1, INTERNAL: 1 };

  // A change the assistant prepared: what changes, in plain words, with Confirm and Cancel. The request itself
  // (address, raw body) is never shown. batch holds the cards of one answer: once all are decided and one went
  // through, the assistant checks them and carries on with its plan.
  function actionCard(action, batch) {
    batch.open += 1;
    var removing = action.operation === "delete";
    var card = el("div", "act" + (removing ? " danger" : ""));
    var head = el("div", "act-head");
    var badge = el("span", "act-icon");
    badge.innerHTML = icon(removing ? "trash" : action.operation === "create" ? "plus" : "pencil", 14);
    head.appendChild(badge);
    var words = el("div", "act-text");
    head.appendChild(words);
    words.appendChild(el("strong", null, removing ? T.actDelete : action.operation === "create" ? T.actCreate : T.actUpdate));
    var target = action.target && typeof action.target === "object" ? action.target : {};
    var keys = Object.keys(target);
    var subject = action.subject ? String(action.subject)
      : keys.length ? T.actRecord + " " + keys.map(function (key) { return "#" + fieldValue(key, target[key]); }).join(" ") : "";
    if (subject) words.appendChild(el("span", "act-subject", subject));
    card.appendChild(head);
    var changes = action.changes && typeof action.changes === "object" ? action.changes : {};
    var names = Object.keys(changes);
    if (names.length) {
      var list = el("dl", "act-fields");
      names.forEach(function (key) {
        list.appendChild(el("dt", null, fieldLabel(key)));
        list.appendChild(el("dd", null, fieldValue(key, changes[key])));
      });
      card.appendChild(list);
    }
    var note = el("p", "act-note", removing ? T.actDeleteHint : T.pending); card.appendChild(note);
    var buttons = el("div", "act-buttons");
    var confirm = iconed("button", removing ? "primary bad" : "primary", removing ? "trash" : "check", removing ? T.deleteNow : T.confirm); confirm.type = "button";
    var cancel = iconed("button", "secondary", "x", T.cancel); cancel.type = "button";
    buttons.appendChild(cancel); buttons.appendChild(confirm); card.appendChild(buttons);
    var heading = (removing ? T.actDelete : action.operation === "create" ? T.actCreate : T.actUpdate) + (subject ? " · " + subject : "");
    function decide(decision) {
      if (busy) return;
      busy = true; send.disabled = true; confirm.disabled = true; cancel.disabled = true;
      note.className = "act-note";
      var handled = false;
      fetch(api + "/actions/" + encodeURIComponent(action.id), { method: "POST", headers: headers(true), body: JSON.stringify({ decision: decision }) })
        .then(function (response) { return response.json(); })
        .then(function (body) {
          if (!body.success) {
            var code = body.error && body.error.code;
            // The server uses an action once: unless nothing was sent, this card can't be used again.
            handled = !RETRYABLE[code];
            throw new Error(actionError(code, body.error && body.error.message));
          }
          handled = true;
          var done = body.data.status === "cancelled";
          note.textContent = done ? T.cancelled : T.completed;
          note.className = "act-note " + (done ? "muted" : "ok");
          card.classList.add("closed");
          history.push({ role: "assistant", text: note.textContent + ": " + heading });
          if (!done) batch.completed = true;
        })
        .catch(function (error) {
          note.textContent = (error && error.message) || T.failed; note.className = "act-note error";
          if (handled) card.classList.add("closed");
          else { confirm.disabled = false; cancel.disabled = false; }
        })
        .then(function () {
          busy = false; send.disabled = false; scroll();
          if (!handled) return;
          batch.open -= 1; batch.ids.push(action.id);
          if (batch.open === 0 && batch.completed) ask("", null, null, batch.ids);
        });
    }
    confirm.addEventListener("click", function () { decide("confirm"); });
    cancel.addEventListener("click", function () { decide("cancel"); });
    main.appendChild(card); scroll();
  }

  // A file the assistant made (a PDF report or a file from the code sandbox). Only the Hub's own download path is
  // linked, on this page's origin.
  var FILE_PATH = /^\/api\/files\/v1\/[A-Za-z0-9_-]{40,64}$/;
  function fileCard(file) {
    var path;
    try { path = new URL(String(file.url || ""), location.href).pathname; } catch (e) { return; }
    if (!FILE_PATH.test(path)) return;
    var name = String(file.name || "report.pdf");
    var card = el("div", "file");
    // The icon's colour follows the file's extension: a sandbox script may make Word, Excel or images too.
    var kind = (/\.([a-z0-9]{2,5})$/i.exec(name) || [null, "file"])[1].toUpperCase();
    card.appendChild(fileIcon(kind));
    var info = el("div", "info");
    info.appendChild(el("strong", null, name));
    info.title = name;
    var size = Number(file.size) > 0 ? Math.max(1, Math.round(Number(file.size) / 1024)) + " KB" : "";
    // A file from a saved conversation whose link has run out stays as a record, without buttons.
    var ends = Date.parse(String(file.expires_at || ""));
    var gone = !isNaN(ends) && ends <= Date.now();
    info.appendChild(el("span", "muted", [kind.slice(0, 4), size, gone ? T.fileGone : T.fileExpires].filter(Boolean).join(" · ")));
    card.appendChild(info);
    if (gone) {
      card.classList.add("gone");
      main.appendChild(card); scroll();
      return true;
    }
    var buttons = el("div", "file-actions");
    // Only a PDF can be previewed here; other files are downloaded.
    if (kind === "PDF") {
      var view = iconButton("eye", T.view);
      view.addEventListener("click", function () { openPreview(location.origin + path, name, view); });
      buttons.appendChild(view);
    }
    buttons.appendChild(downloadLink(path, name, true));
    card.appendChild(buttons);
    main.appendChild(card); scroll();
    return true;
  }
  var FAMILIES = { PDF: "pdf", DOC: "doc", DOCX: "doc", ODT: "doc", RTF: "doc", TXT: "doc", MD: "doc",
    XLS: "sheet", XLSX: "sheet", CSV: "sheet", ODS: "sheet", PNG: "image", JPG: "image", JPEG: "image", GIF: "image", WEBP: "image", SVG: "image" };
  function fileIcon(kind) {
    var badge = el("span", "ficon " + (FAMILIES[kind] || "other"));
    badge.innerHTML = icon("file", 18);
    return badge;
  }
  // compact: only the icon, for the file row and the preview's bar.
  function downloadLink(path, name, compact) {
    var link = el("a", compact ? "icon-btn" : "primary", compact ? null : T.download);
    if (compact) { link.innerHTML = icon("download"); link.setAttribute("aria-label", T.download); link.title = T.download; }
    link.href = location.origin + path; link.target = "_blank"; link.rel = "noopener noreferrer";
    link.setAttribute("download", name);
    return link;
  }

  // The report opened in a large preview: the page around the chat widens the panel while it is open.
  // The PDF is fetched here and shown from a blob: URL, so nothing outside this page is framed.
  var viewer = null;
  var CLOSE_ICON = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" ' +
    'stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>';
  function tellHost(action) {
    if (window.parent !== window) window.parent.postMessage({ hubEmbed: id, action: action }, "*");
  }
  function openPreview(url, name, opener) {
    closePreview();
    var path = new URL(url).pathname;
    var box = el("div", "viewer");
    box.setAttribute("role", "dialog"); box.setAttribute("aria-modal", "true"); box.setAttribute("aria-label", name);
    var bar = el("div", "viewer-bar");
    bar.appendChild(fileIcon("PDF"));
    bar.appendChild(el("strong", null, name));
    bar.appendChild(downloadLink(path, name, true));
    var shut = el("button", "icon-btn");
    shut.type = "button"; shut.innerHTML = CLOSE_ICON;
    shut.setAttribute("aria-label", T.closePreview); shut.title = T.closePreview;
    shut.addEventListener("click", closePreview);
    bar.appendChild(shut);
    var body = el("div", "viewer-body");
    var wait = el("div", "viewer-note");
    var dots = el("span", "dots");
    dots.appendChild(el("i")); dots.appendChild(el("i")); dots.appendChild(el("i"));
    wait.appendChild(dots); wait.appendChild(el("span", null, T.previewLoading));
    body.appendChild(wait);
    box.appendChild(bar); box.appendChild(body);
    document.body.appendChild(box);
    // Where the conversation was, measured from its end: the panel's size changes while the preview is open.
    viewer = { box: box, opener: opener, blob: null, gap: main.scrollHeight - main.scrollTop - main.clientHeight };
    var mine = viewer;
    tellHost("expand");
    shut.focus();
    function note(text) {
      if (viewer !== mine) return;
      body.textContent = "";
      var p = el("div", "viewer-note");
      p.appendChild(el("span", null, text));
      p.appendChild(downloadLink(path, name));
      body.appendChild(p);
    }
    fetch(url, { credentials: "omit" }).then(function (response) {
      if (response.status === 404) throw new Error(T.previewGone);
      if (!response.ok) throw new Error(T.previewFailed);
      return response.blob();
    }).then(function (data) {
      if (viewer !== mine) return;
      if (navigator.pdfViewerEnabled === false) { note(T.previewUnsupported); return; }
      mine.blob = URL.createObjectURL(new Blob([data], { type: "application/pdf" }));
      var frame = el("iframe");
      frame.title = name;
      frame.src = mine.blob + "#toolbar=1&view=FitH";
      body.textContent = "";
      body.appendChild(frame);
    }).catch(function (error) { note(error && error.message ? error.message : T.previewFailed); });
  }
  function closePreview() {
    if (!viewer) return;
    var open = viewer;
    viewer = null;
    open.box.remove();
    if (open.blob) URL.revokeObjectURL(open.blob);
    tellHost("collapse");
    function restore() {
      window.removeEventListener("resize", restore);
      main.scrollTop = main.scrollHeight - main.clientHeight - open.gap;
      if (open.opener && open.opener.isConnected) open.opener.focus({ preventScroll: true });
    }
    window.addEventListener("resize", restore);
    setTimeout(restore, 300);
  }
  document.addEventListener("keydown", function (event) {
    if (viewer && event.key === "Escape") { event.preventDefault(); closePreview(); }
  });

  // afterAction: the changes of the last answer, all decided by the user. The assistant checks them and carries on
  // with its plan; no user message is shown.
  // files: attachments sent with this message ({ name, media_type, data }).
  function ask(text, skill, skillArguments, afterAction, files) {
    busy = true;
    send.disabled = true;
    input.value = "";
    input.style.height = "auto";
    var chips = main.querySelector(".chips:not(.resume-row)");
    if (chips) chips.remove();
    var resume = main.querySelector(".resume-row");
    if (resume) resume.remove();
    var displayText = afterAction ? "" : [text || (skill ? "/" + skill : ""),
      files ? "[Attached: " + files.map(function (item) { return item.name; }).join(", ") + "]" : ""].filter(Boolean).join("\n\n");
    if (displayText) main.appendChild(bubble("user", displayText));
    var tools = el("div", "tools");
    var answer = el("div", "msg bot");
    // Until the first words arrive, the bubble says what the assistant is doing, so nobody waits in silence.
    var status = el("span", "status");
    status.setAttribute("role", "status");
    status.innerHTML = "<span class='dots' aria-hidden='true'><i></i><i></i><i></i></span>";
    var statusText = el("span", "status-text");
    status.appendChild(statusText);
    answer.appendChild(status);
    main.appendChild(tools);
    main.appendChild(answer);
    var stage = afterAction ? T.verifying : T.thinking, slow = false, running = {}, made = [];
    var batch = { open: 0, ids: [], completed: false };
    function showStatus() {
      if (full) return;
      var text = stage + (slow ? " · " + T.almost : "");
      if (statusText.textContent === text) return;
      statusText.textContent = text;
      statusText.classList.remove("swap"); void statusText.offsetWidth; statusText.classList.add("swap");
    }
    function stageFor(payload) {
      var name = String(payload.name || "");
      if (name.indexOf("__") >= 0) return t(payload.write ? "preparing" : "fetching", payload.title || name.split("__").pop().replace(/_/g, " "));
      if (name === "create_pdf_report") return T.makingPdf;
      if (name === "run_report") return T.reporting;
      if (name === "run_python") return T.runningCode;
      if (/memory/.test(name)) return T.remembering;
      return T.checking;
    }
    var slowTimer = setTimeout(function () { slow = true; showStatus(); }, 12000);
    showStatus();
    scroll();
    var full = "";
    var expired = false;
    var chipsById = {};
    var sent = history.slice(-40);
    fetch(api + "/turn", { method: "POST", headers: headers(true),
      body: JSON.stringify(afterAction ? { after_action: afterAction, history: sent, locale: lang,
        conversation_id: config.history ? conversationId : undefined }
        : { message: text, history: sent, locale: lang, skill: skill, skill_arguments: skillArguments,
        attachments: files || undefined, conversation_id: config.history ? conversationId : undefined }) })
      .then(function (response) {
        if (!response.ok) {
          return response.json().then(function (body) {
            var error = (body && body.error) || {};
            if (response.status === 401) {
              store(null);
              preview = null;
              if (config.access_mode === "public") { message(T.reconnecting); load(); }
              else if (host) { message(T.reconnecting); askHost(); } else signInForm(T.expired);
              throw null;
            }
            // The saved conversation expired or was deleted elsewhere: the next message starts a new one.
            if (response.status === 404 && error.code === "NOT_FOUND") setConversation(null);
            throw new Error(error.message || T.failed);
          });
        }
        var reader = response.body.getReader();
        var decoder = new TextDecoder();
        var buffer = "";
        function handle(block) {
          var event = "message", data = "";
          block.split("\n").forEach(function (line) {
            if (line.indexOf("event:") === 0) event = line.slice(6).trim();
            else if (line.indexOf("data:") === 0) data += line.slice(5).trim();
          });
          if (!data) return;
          var payload;
          try { payload = JSON.parse(data); } catch (e) { return; }
          if (event === "text") {
            full += payload.delta || "";
            answer.innerHTML = render(full);
          } else if (event === "tool") {
            if (payload.error && payload.error.code === "UPSTREAM_UNAUTHORIZED") expired = true;
            if (payload.status === "running") running[payload.id] = stageFor(payload); else delete running[payload.id];
            var busyWith = Object.keys(running);
            stage = busyWith.length ? running[busyWith[busyWith.length - 1]] : T.composing;
            showStatus();
            // Only the app's own data is worth showing; the Hub's built-in helper tools stay out of sight.
            if (String(payload.name || "").indexOf("__") < 0) return;
            var chip = chipsById[payload.id];
            if (!chip) { chip = el("span", "tool"); chipsById[payload.id] = chip; tools.appendChild(chip); }
            chip.innerHTML = payload.status === "done" ? icon("check", 12) : payload.status === "error" ? icon("x", 12) : "";
            chip.appendChild(document.createTextNode((payload.status === "done" ? (payload.write ? T.prepared : T.read) : payload.status === "error" ? T.failedRead : T.reading) + " " + (payload.title || payload.name)));
            chip.className = "tool" + (payload.status === "running" ? " run" : payload.status === "error" ? " bad" : " ok");
          } else if (event === "action") {
            actionCard(payload, batch);
          } else if (event === "file") {
            if (fileCard(payload)) made.push(payload);
          } else if (event === "done" && payload.conversation_id) {
            setConversation(payload.conversation_id);
          } else if (event === "notice" && payload.message) {
            main.insertBefore(el("p", "foot", payload.message), answer.nextSibling);
          } else if (event === "error") {
            // Files made before the failure were still saved with the conversation.
            if (payload.conversation_id) setConversation(payload.conversation_id);
            // Visitors get a plain message when the AI model fails; an admin preview keeps the details.
            throw new Error(!preview && MODEL_CODES.indexOf(payload.code) >= 0 ? T.modelDown : payload.message || T.failed);
          }
          scroll();
        }
        function pump() {
          return reader.read().then(function (part) {
            if (part.done) return;
            buffer += decoder.decode(part.value, { stream: true });
            var index;
            while ((index = buffer.indexOf("\n\n")) >= 0) {
              var block = buffer.slice(0, index);
              buffer = buffer.slice(index + 2);
              if (block && block[0] !== ":") handle(block);
            }
            return pump();
          });
        }
        return pump();
      })
      .then(function () {
        if (!full) answer.remove();
        if (displayText) history.push({ role: "user", text: displayText });
        if (full || made.length) history.push(made.length ? { role: "assistant", text: full, files: made } : { role: "assistant", text: full });
        // The app refused the user's token: forget it and ask the page for a fresh one.
        if (expired) {
          if (config.access_mode === "public") {
            main.appendChild(el("p", "foot", T.publicData));
            return;
          }
          store(null);
          try { localStorage.removeItem(storeKey + ":host"); } catch (e) { /* private mode */ }
          if (host) { hostTries = 1; askHost(); } else { signInForm(T.expired); }
        }
      })
      .catch(function (exc) {
        if (exc === null) return;
        answer.remove();
        // The cards already shown stay part of this chat, as they do in the saved conversation.
        if (made.length) {
          if (displayText) history.push({ role: "user", text: displayText });
          history.push({ role: "assistant", text: "", files: made });
        }
        main.appendChild(el("div", "msg err", (exc && exc.message) || T.failed));
      })
      .then(function () { clearTimeout(slowTimer); busy = false; send.disabled = false; scroll(); });
  }

  load();
})();
