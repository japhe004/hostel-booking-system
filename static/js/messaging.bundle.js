var __getOwnPropNames = Object.getOwnPropertyNames;
var __commonJS = (cb, mod) => function __require() {
  try {
    return mod || (0, cb[__getOwnPropNames(cb)[0]])((mod = { exports: {} }).exports, mod), mod.exports;
  } catch (e) {
    throw mod = 0, e;
  }
};

// frontend/messaging.js
var require_messaging = __commonJS({
  "frontend/messaging.js"() {
    (function() {
      "use strict";
      var panel = document.getElementById("chat-messages");
      if (!panel) return;
      var conversationId = parseInt(panel.dataset.conversationId, 10);
      var currentUserId = parseInt(panel.dataset.currentUserId, 10);
      if (!conversationId) return;
      var input = document.getElementById("message-body");
      var sendBtn = document.getElementById("send-btn");
      var form = document.getElementById("composer-form");
      var hint = document.getElementById("composer-hint");
      var MAX_LEN = parseInt(panel.dataset.maxLength || "4000", 10);
      var socket = null;
      var socketReady = false;
      var pollTimer = null;
      var POLL_INTERVAL = 3500;
      var lastMessageId = parseInt(panel.dataset.lastMessageId || "0", 10);
      var sentIds = {};
      function esc(node, text) {
        node.textContent = text;
      }
      function fmtTime(iso) {
        var d = new Date(iso);
        if (isNaN(d)) return "";
        return d.toLocaleString(void 0, {
          day: "2-digit",
          month: "short",
          hour: "2-digit",
          minute: "2-digit"
        });
      }
      function appendMessage(data) {
        if (data.id && data.id <= lastMessageId) return;
        if (data.id) lastMessageId = Math.max(lastMessageId, data.id);
        if (data.client_message_id && sentIds[data.client_message_id] && data.sender_id === currentUserId) return;
        if (data.sender_id === currentUserId && data.client_message_id) sentIds[data.client_message_id] = true;
        var empty = panel.querySelector(".hk-empty");
        if (empty) empty.remove();
        var article = document.createElement("article");
        article.className = "chat-bubble " + (data.sender_id === currentUserId ? "chat-bubble-me" : "chat-bubble-them");
        if (data.sender_id !== currentUserId) {
          var who = document.createElement("div");
          who.className = "fw-bold small";
          esc(who, data.sender_name || "");
          article.appendChild(who);
        }
        var body = document.createElement("div");
        esc(body, data.content || "");
        article.appendChild(body);
        var meta = document.createElement("div");
        meta.className = "chat-meta";
        esc(meta, fmtTime(data.created_at));
        article.appendChild(meta);
        panel.appendChild(article);
        panel.scrollTop = panel.scrollHeight;
      }
      function connectSocket() {
        if (!window.WebSocket) return false;
        var scheme = window.location.protocol === "https:" ? "wss" : "ws";
        try {
          socket = new WebSocket(scheme + "://" + window.location.host + "/ws/conversations/" + conversationId + "/");
        } catch (e) {
          return false;
        }
        socket.onopen = function() {
          socketReady = true;
          if (hint) hint.textContent = "Live \u2014 new messages appear instantly.";
        };
        socket.onmessage = function(e) {
          try {
            var data = JSON.parse(e.data);
            if (data.type === "message" && data.content) appendMessage(data);
          } catch (err) {
          }
        };
        socket.onclose = socket.onerror = function() {
          socketReady = false;
          startPolling();
        };
        return true;
      }
      function poll() {
        fetch("/messages/" + conversationId + "/messages/?after=" + lastMessageId, {
          credentials: "same-origin",
          headers: { "X-Requested-With": "XMLHttpRequest" }
        }).then(function(r) {
          return r.ok ? r.json() : null;
        }).then(function(data) {
          if (data && data.messages) data.messages.forEach(appendMessage);
        }).catch(function() {
        });
      }
      function startPolling() {
        if (pollTimer) return;
        pollTimer = setInterval(poll, POLL_INTERVAL);
        if (hint) hint.textContent = "Live updates enabled.";
      }
      function sendMessage() {
        var text = input ? input.value.trim() : "";
        if (!text) return;
        if (text.length > MAX_LEN) {
          if (hint) hint.textContent = "Messages are limited to " + MAX_LEN + " characters.";
          return;
        }
        var clientId = crypto && crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + "-" + Math.random();
        sentIds[clientId] = false;
        var payload = { content: text, client_message_id: clientId };
        fetch("/messages/" + conversationId + "/send/", {
          method: "POST",
          credentials: "same-origin",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": getCookie("csrftoken"),
            "X-Requested-With": "XMLHttpRequest"
          },
          body: JSON.stringify(payload)
        }).then(function(r) {
          if (r.status === 400) return r.json().then(function(d) {
            throw new Error(d.error || "Invalid message.");
          });
          if (!r.ok) throw new Error("Send failed.");
          return r.json();
        }).then(function(data) {
          if (input) input.value = "";
          appendMessage({ ...data, client_message_id: clientId, sender_id: currentUserId });
        }).catch(function(err) {
          if (hint) hint.textContent = err.message || "Could not send. Please retry.";
        });
      }
      function getCookie(name) {
        var m = document.cookie.match(new RegExp("(^|;\\s*)" + name + "=([^;]*)"));
        return m ? decodeURIComponent(m[2]) : "";
      }
      if (sendBtn) sendBtn.addEventListener("click", sendMessage);
      if (input) {
        input.addEventListener("keydown", function(e) {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            sendMessage();
          }
        });
      }
      if (form) {
        form.addEventListener("submit", function(e) {
          e.preventDefault();
          sendMessage();
        });
      }
      var hasSocket = connectSocket();
      startPolling();
      if (hasSocket) {
        setTimeout(function() {
          if (socketReady) {
            clearInterval(pollTimer);
            pollTimer = null;
          }
        }, 1500);
      }
      panel.scrollTop = panel.scrollHeight;
    })();
  }
});
export default require_messaging();
