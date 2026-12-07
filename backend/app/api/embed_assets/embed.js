/* MCP Hub embedded chat loader. Usage:
   <script src="https://YOUR-HUB/api/embed/v1/embed.js" data-widget="w_..." async></script>
   Adds a chat button; the chat itself runs in an iframe served by the Hub.
   Add data-lang="id" or data-lang="en" to fix the chat's language (default: the visitor's browser language).
   Add data-token="<the signed-in user's app token>" to sign the user in automatically. A page that renews the token
   calls HubChat.setToken(newToken), or sets HubChat.getToken = () => token (may return a promise) so the chat can ask. */
(function () {
  "use strict";
  var script = document.currentScript;
  if (!script) return;
  var id = script.getAttribute("data-widget");
  if (!id || !/^w_[A-Za-z0-9_-]{8,36}$/.test(id) || window["__hubEmbed_" + id]) return;
  window["__hubEmbed_" + id] = true;
  var base = new URL(script.src).origin;
  var pageUrl = base + "/api/embed/v1/w/" + encodeURIComponent(id);
  // Optional: when the page is already signed in to the app, its server puts a short-lived app token here
  // and the chat signs in by itself. It travels in the iframe's fragment, which is never sent to a server.
  var hostToken = script.getAttribute("data-token");
  var lang = (script.getAttribute("data-lang") || "").toLowerCase();
  if (lang !== "en" && lang !== "id") lang = "";
  var openLabel = lang === "id" ? "Buka chat" : "Open chat", closeLabel = lang === "id" ? "Tutup chat" : "Close chat";
  var frame = null;
  var hub = window.HubChat = window.HubChat || {};
  hub.widgets = hub.widgets || {};
  var control = hub.widgets[id] = hub.widgets[id] || {};
  hub.forWidget = function (widgetId) { return hub.widgets[widgetId]; };
  control.setToken = function (token) {
    hostToken = typeof token === "string" && token ? token : null;
    if (frame && frame.contentWindow && hostToken) frame.contentWindow.postMessage({ hubEmbedToken: hostToken, widget: id }, base);
  };
  if (!hub.setToken) hub.setToken = control.setToken;

  function start(config) {
    var accent = /^#[0-9a-fA-F]{6}$/.test(config.accent || "") ? config.accent : "#2563eb";
    var side = config.position === "left" ? "left" : "right";
    var host = document.createElement("div");
    host.setAttribute("data-hub-embed", id);
    var root = host.attachShadow ? host.attachShadow({ mode: "closed" }) : host;
    root.innerHTML =
      "<style>" +
      ".b{position:fixed;bottom:20px;" + side + ":20px;width:56px;height:56px;border-radius:50%;border:0;cursor:pointer;" +
      "background:" + accent + ";color:#fff;box-shadow:0 8px 24px rgba(15,23,42,.22),0 2px 6px rgba(15,23,42,.12);" +
      "display:flex;align-items:center;justify-content:center;z-index:2147483646;transition:transform .2s ease}" +
      ".b:hover{transform:scale(1.06)}.b:active{transform:scale(.96)}" +
      ".b:focus-visible{outline:3px solid " + accent + ";outline-offset:3px}" +
      ".b svg{position:absolute;transition:opacity .2s ease,transform .2s ease}" +
      ".b .x{opacity:0;transform:rotate(-90deg) scale(.6)}.b.on .c{opacity:0;transform:rotate(90deg) scale(.6)}" +
      ".b.on .x{opacity:1;transform:none}" +
      ".p{position:fixed;bottom:90px;" + side + ":20px;width:384px;height:620px;max-height:calc(100vh - 112px);" +
      "border-radius:20px;overflow:hidden;background:#fff;z-index:2147483647;border:1px solid rgba(15,23,42,.08);" +
      "box-shadow:0 24px 60px rgba(15,23,42,.22),0 4px 14px rgba(15,23,42,.1);visibility:hidden;opacity:0;" +
      "transform:translateY(12px) scale(.98);transform-origin:bottom " + side + ";" +
      "transition:opacity .2s ease,transform .2s ease,visibility 0s linear .2s}" +
      ".p.o{visibility:visible;opacity:1;transform:none;transition:opacity .2s ease,transform .2s ease}" +
      ".p iframe{width:100%;height:100%;border:0;display:block}" +
      // While the chat shows a report preview the panel grows to most of the page, over a dimmed backdrop.
      ".d{position:fixed;inset:0;background:rgba(15,23,42,.5);z-index:2147483646;opacity:0;visibility:hidden;" +
      "transition:opacity .2s ease,visibility 0s linear .2s}.d.o{opacity:1;visibility:visible;transition:opacity .2s ease}" +
      ".b.w{display:none}" +
      "@media (min-width:481px){.p.w{top:24px;bottom:24px;left:0;right:0;margin:auto;width:min(1000px,calc(100vw - 48px));" +
      "height:auto;max-height:none;transform-origin:center}}" +
      "@media (prefers-reduced-motion:reduce){.p,.b,.b svg,.d{transition:none}}" +
      "@media (max-width:480px){.p{left:0;right:0;bottom:0;width:100%;height:100%;max-height:none;border-radius:0;border:0}" +
      ".b.h{display:none}}</style>" +
      "<div class='d'></div><div class='p' role='dialog' aria-label='Chat'></div>" +
      "<button class='b' type='button' aria-label='" + openLabel + "' aria-expanded='false'>" +
      "<svg class='c' width='26' height='26' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2' " +
      "stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'><path d='M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 " +
      "0 0 1 2-2h14a2 2 0 0 1 2 2z'/></svg>" +
      "<svg class='x' width='24' height='24' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2.2' " +
      "stroke-linecap='round' aria-hidden='true'><path d='M6 6l12 12M18 6 6 18'/></svg></button>";
    var panel = root.querySelector(".p");
    var button = root.querySelector(".b");
    var backdrop = root.querySelector(".d");
    function widen(on) {
      panel.classList.toggle("w", on);
      backdrop.classList.toggle("o", on);
      button.classList.toggle("w", on);
    }
    backdrop.addEventListener("click", function () {
      if (frame && frame.contentWindow) frame.contentWindow.postMessage({ hubEmbedPreview: "close", widget: id }, base);
    });
    function toggle(open) {
      if (open && !frame) {
        frame = document.createElement("iframe");
        var fragment = [];
        if (hostToken) fragment.push("host=" + encodeURIComponent(hostToken));
        if (lang) fragment.push("lang=" + lang);
        frame.src = pageUrl + (fragment.length ? "#" + fragment.join("&") : "");
        frame.title = config.title || "Chat";
        frame.setAttribute("allow", "clipboard-write");
        panel.appendChild(frame);
      }
      if (!open) widen(false);
      panel.classList.toggle("o", open);
      button.classList.toggle("h", open);
      button.classList.toggle("on", open);
      button.setAttribute("aria-expanded", open ? "true" : "false");
      button.setAttribute("aria-label", open ? closeLabel : openLabel);
    }
    button.addEventListener("click", function () { toggle(!panel.classList.contains("o")); });
    window.addEventListener("message", function (event) {
      if (event.origin !== base || !frame || event.source !== frame.contentWindow || !event.data || event.data.hubEmbed !== id) return;
      if (event.data.action === "close") toggle(false);
      if (event.data.action === "expand") widen(true);
      if (event.data.action === "collapse") widen(false);
      // The chat found its token expired: ask the page for a new one, if the page said how.
      var getToken = control.getToken || hub.getToken;
      if (event.data.action === "need-token" && typeof getToken === "function") {
        Promise.resolve(getToken()).then(function (token) { if (token) control.setToken(token); }).catch(function () {});
      }
    });
    (document.body || document.documentElement).appendChild(host);
  }

  fetch(pageUrl + "/config", { credentials: "omit" })
    .then(function (response) { return response.ok ? response.json() : null; })
    .then(function (body) { if (body && body.data) start(body.data); })
    .catch(function () { /* the chat stays hidden when the Hub cannot be reached */ });
})();
