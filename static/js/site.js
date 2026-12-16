/* Hostel Kenya — shared interactions (reveal-on-scroll, toasts, nav state) */
(function () {
  "use strict";

  var prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* Fade / slide-up reveal for .reveal elements */
  function initReveal() {
    var items = document.querySelectorAll(".reveal");
    if (!items.length) return;
    if (prefersReduced || !("IntersectionObserver" in window)) {
      items.forEach(function (el) { el.classList.add("is-visible"); });
      return;
    }
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          observer.unobserve(entry.target);
        }
      });
    }, { threshold: 0.12 });
    items.forEach(function (el, i) {
      el.style.transitionDelay = Math.min(i % 6, 5) * 60 + "ms";
      observer.observe(el);
    });
  }

  /* Django messages → toast notifications */
  function initToasts() {
    var wrap = document.querySelector(".hk-toast-wrap");
    if (!wrap) return;
    wrap.querySelectorAll(".hk-toast").forEach(function (toast) {
      var dismiss = function () {
        toast.classList.add("is-leaving");
        window.setTimeout(function () { toast.remove(); }, 320);
      };
      toast.addEventListener("click", dismiss);
      window.setTimeout(dismiss, 5200);
    });
  }

  /* Highlight the active nav link */
  function initActiveNav() {
    var path = window.location.pathname;
    document.querySelectorAll(".hk-navbar .nav-link").forEach(function (link) {
      var href = link.getAttribute("href");
      if (href && href !== "/" && path.indexOf(href) === 0) link.classList.add("hk-active");
      else if (href === "/" && path === "/") link.classList.add("hk-active");
    });
  }

  /* Button press feedback + lazy image fade-in */
  function initPolish() {
    document.querySelectorAll(".hk-hostel-media img, .hk-hero-media img").forEach(function (img) {
      if (img.complete) { img.style.opacity = "1"; return; }
      img.style.opacity = "0";
      img.style.transition = "opacity .5s ease";
      img.addEventListener("load", function () { img.style.opacity = "1"; });
    });
  }

  function init() {
    initReveal();
    initToasts();
    initActiveNav();
    initPolish();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
