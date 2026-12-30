// Theme toggle + table-of-contents scroll highlighting.
(function () {
  "use strict";

  var root = document.documentElement;
  var media = matchMedia("(prefers-color-scheme: dark)");

  function savedTheme() {
    try { return localStorage.getItem("theme"); } catch (e) { return null; }
  }

  // ---------- Theme toggle ----------
  var button = document.querySelector(".theme-toggle");
  if (button) {
    button.addEventListener("click", function () {
      var next = root.dataset.theme === "dark" ? "light" : "dark";
      root.dataset.theme = next;
      try { localStorage.setItem("theme", next); } catch (e) {}
    });
  }

  // Follow the OS setting until the visitor picks a theme themselves.
  media.addEventListener("change", function (e) {
    if (!savedTheme()) root.dataset.theme = e.matches ? "dark" : "light";
  });

  // ---------- TOC ----------
  var toc = document.querySelector(".toc");
  if (!toc) return;

  // Collapse the TOC by default on narrow screens.
  var details = toc.querySelector("details");
  if (details && matchMedia("(max-width: 1179px)").matches) details.open = false;

  var links = Array.prototype.slice.call(toc.querySelectorAll("a[href^='#']"));
  var byId = {};
  var headings = [];
  links.forEach(function (a) {
    var id = decodeURIComponent(a.getAttribute("href").slice(1));
    var h = document.getElementById(id);
    if (h) { byId[id] = a; headings.push(h); }
  });
  if (!headings.length) return;

  var current = null;
  function setActive(id) {
    if (id === current) return;
    if (current && byId[current]) byId[current].classList.remove("active");
    current = id;
    if (id && byId[id]) {
      var a = byId[id];
      a.classList.add("active");
      // Keep the active entry visible when the TOC itself scrolls.
      var box = toc.getBoundingClientRect();
      var r = a.getBoundingClientRect();
      if (r.top < box.top || r.bottom > box.bottom) {
        toc.scrollTop += r.top - box.top - box.height / 3;
      }
    }
  }

  // The active heading is the last one whose top has passed 30% of the viewport.
  var ticking = false;
  function update() {
    ticking = false;
    var line = window.innerHeight * 0.3;
    var id = headings[0].id;
    for (var i = 0; i < headings.length; i++) {
      if (headings[i].getBoundingClientRect().top <= line) id = headings[i].id;
      else break;
    }
    setActive(id);
  }
  window.addEventListener("scroll", function () {
    if (!ticking) { ticking = true; requestAnimationFrame(update); }
  }, { passive: true });
  window.addEventListener("resize", update);
  update();
})();
