/* Общие утилиты: язык, тема, сайдбар, выпадающие меню, фильтры, CSRF, DOM-хелперы. */
(function () {
  const root = document.documentElement;

  function setLang(lang) {
    if (lang !== "ru" && lang !== "qq") return;
    root.dataset.lang = lang;
    root.lang = lang;
    document.cookie = "lang=" + lang + "; path=/; max-age=31536000; SameSite=Lax";
    try { localStorage.setItem("lang", lang); } catch (e) {}
    document.querySelectorAll("[data-placeholder-" + lang + "]").forEach(function (el) {
      el.placeholder = el.getAttribute("data-placeholder-" + lang);
    });
    document.querySelectorAll("[data-title-" + lang + "]").forEach(function (el) {
      el.title = el.getAttribute("data-title-" + lang);
    });
  }

  // Приоритет: cookie (уже учтена сервером в data-lang) -> localStorage
  try {
    const saved = localStorage.getItem("lang");
    if (saved && !/(?:^|; )lang=/.test(document.cookie)) setLang(saved);
    else setLang(root.dataset.lang);
  } catch (e) { setLang(root.dataset.lang); }

  function closeDropdowns(except) {
    document.querySelectorAll("[data-dropdown]").forEach(function (dd) {
      if (dd === except) return;
      const btn = dd.querySelector("[aria-expanded]");
      const menu = dd.querySelector('[role="menu"]');
      if (btn) btn.setAttribute("aria-expanded", "false");
      if (menu) menu.hidden = true;
    });
  }

  function toggleDropdown(dd) {
    const btn = dd.querySelector("[aria-expanded]");
    const menu = dd.querySelector('[role="menu"]');
    if (!btn || !menu) return;
    const willOpen = menu.hidden;
    closeDropdowns(dd);
    menu.hidden = !willOpen;
    btn.setAttribute("aria-expanded", willOpen ? "true" : "false");
  }

  document.addEventListener("click", function (e) {
    const langBtn = e.target.closest("[data-set-lang]");
    if (langBtn) {
      setLang(langBtn.dataset.setLang);
      closeDropdowns();
      return;
    }

    const langToggle = e.target.closest("[data-lang-toggle]");
    if (langToggle) {
      toggleDropdown(langToggle.closest("[data-dropdown]"));
      return;
    }

    const userToggle = e.target.closest("[data-user-toggle]");
    if (userToggle) {
      toggleDropdown(userToggle.closest("[data-dropdown]"));
      return;
    }

    if (!e.target.closest("[data-dropdown]")) {
      closeDropdowns();
    }

    const sidebarToggle = e.target.closest("[data-sidebar-toggle]");
    if (sidebarToggle) {
      const collapsed = root.classList.toggle("sidebar-collapsed");
      try { localStorage.setItem("sidebarCollapsed", collapsed ? "1" : "0"); } catch (err) {}
      return;
    }

    if (e.target.closest("[data-mobile-nav]")) {
      root.classList.add("sidebar-mobile-open");
      return;
    }

    if (e.target.closest("[data-mobile-close]")) {
      root.classList.remove("sidebar-mobile-open");
      return;
    }

    const themeBtn = e.target.closest("[data-theme-toggle]");
    if (themeBtn) {
      const next = root.dataset.theme === "dark" ? "light" : "dark";
      if (next === "dark") root.dataset.theme = "dark";
      else delete root.dataset.theme;
      try { localStorage.setItem("theme", next); } catch (err) {}
      return;
    }

    const filterBtn = e.target.closest("[data-filter-modules]");
    if (filterBtn) {
      const mode = filterBtn.dataset.filterModules;
      document.querySelectorAll("[data-filter-modules]").forEach(function (b) {
        b.classList.toggle("is-active", b === filterBtn);
      });
      document.querySelectorAll("#modules-grid [data-module-state]").forEach(function (card) {
        card.hidden = mode !== "all" && card.dataset.moduleState !== mode;
      });
    }
  });

  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") {
      closeDropdowns();
      root.classList.remove("sidebar-mobile-open");
    }
  });

  // ---- хелперы для скриптов страниц ----
  window.App = {
    lang: function () { return root.dataset.lang; },
    csrf: function () { return document.querySelector('meta[name="csrf-token"]').content; },

    /** Элемент с обоими языками: <span data-l="ru">..</span><span data-l="qq">..</span> */
    bi: function (ru, qq, tag) {
      const wrap = document.createElement(tag || "span");
      wrap.style.display = "contents";
      [["ru", ru], ["qq", qq]].forEach(function (p) {
        const s = document.createElement(tag === "div" ? "div" : "span");
        s.dataset.l = p[0];
        s.textContent = p[1];
        wrap.appendChild(s);
      });
      return wrap;
    },

    el: function (tag, cls, children) {
      const n = document.createElement(tag);
      if (cls) n.className = cls;
      (children || []).forEach(function (c) { n.append(c); });
      return n;
    },

    post: async function (url, body) {
      const res = await fetch(url, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRFToken": App.csrf() },
        body: JSON.stringify(body || {}),
      });
      let data = {};
      try { data = await res.json(); } catch (e) {}
      if (!res.ok) { const err = new Error(data.message || data.error || res.statusText); err.status = res.status; throw err; }
      return data;
    },
  };
})();
