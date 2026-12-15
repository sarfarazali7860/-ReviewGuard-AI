// Shared helpers for every page: menu, light/dark toggle and small utilities (window.RG).
(function () {
  "use strict";

  var SUN = '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5.3 5.3l1.6 1.6M17.1 17.1l1.6 1.6M18.7 5.3l-1.6 1.6M6.9 17.1l-1.6 1.6"/></svg>';
  var MOON = '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5Z"/></svg>';

  function currentTheme() { return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light"; }

  function paintToggles() {
    var dark = currentTheme() === "dark";
    document.querySelectorAll(".theme-btn").forEach(function (btn) {
      var label = dark ? "Light mode" : "Dark mode";
      btn.innerHTML = (dark ? SUN : MOON) + (btn.classList.contains("theme-toggle") ? "<span>" + label + "</span>" : "");
      btn.setAttribute("aria-label", "Switch to " + label.toLowerCase());
    });
  }

  function setTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    try { localStorage.setItem("rg-theme", theme); } catch (e) { /* ignore */ }
    paintToggles();
    document.dispatchEvent(new CustomEvent("themechange", { detail: theme }));
  }

  document.querySelectorAll(".theme-btn").forEach(function (btn) {
    btn.addEventListener("click", function () { setTheme(currentTheme() === "dark" ? "light" : "dark"); });
  });
  paintToggles();

  // ---- mobile menu
  var sidebar = document.getElementById("sidebar");
  var toggle = document.getElementById("nav-toggle");
  var scrim = document.getElementById("scrim");
  function setMenu(open) {
    if (!sidebar || !toggle) return;
    sidebar.classList.toggle("open", open);
    scrim.hidden = !open;
    toggle.setAttribute("aria-expanded", open ? "true" : "false");
  }
  if (toggle) {
    toggle.addEventListener("click", function () { setMenu(!sidebar.classList.contains("open")); });
    scrim.addEventListener("click", function () { setMenu(false); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") setMenu(false); });
  }

  // ---- utilities
  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /** Count a number up from 0 (skipped when the user prefers reduced motion). */
  function countUp(el, end, opts) {
    opts = opts || {};
    var decimals = opts.decimals || 0;
    var fmt = function (v) { return v.toLocaleString(undefined, { minimumFractionDigits: decimals, maximumFractionDigits: decimals }); };
    if (end === null || end === undefined || isNaN(end)) { el.textContent = "—"; return; }
    if (reduceMotion) { el.textContent = fmt(end); return; }
    var start = null, duration = opts.duration || 900;
    function frame(ts) {
      if (start === null) start = ts;
      var t = Math.min(1, (ts - start) / duration);
      var eased = 1 - Math.pow(1 - t, 3);
      el.textContent = fmt(end * eased);
      if (t < 1) requestAnimationFrame(frame); else el.textContent = fmt(end);
    }
    requestAnimationFrame(frame);
  }

  /** Build an element. Text is always added with textContent, never as HTML. */
  function h(tag, attrs, children) {
    var node = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === "text") node.textContent = attrs[k];
      else if (k === "class") node.className = attrs[k];
      else node.setAttribute(k, attrs[k]);
    });
    (children || []).forEach(function (c) { if (c) node.appendChild(typeof c === "string" ? document.createTextNode(c) : c); });
    return node;
  }

  /** GET JSON. Resolves {ok, status, data}. */
  function getJSON(url) {
    return fetch(url, { headers: { Accept: "application/json" } }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (data) { return { ok: r.ok, status: r.status, data: data }; });
    });
  }

  function pct(v) { return v === null || v === undefined ? "—" : v.toLocaleString(undefined, { maximumFractionDigits: 2 }) + "%"; }

  window.RG = { countUp: countUp, h: h, getJSON: getJSON, pct: pct, reduceMotion: reduceMotion };
})();
