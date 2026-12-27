/* Lapor Kampus — Interaksi UI Vanilla JS (tanpa CDN / dependency eksternal) */
(function () {
  "use strict";

  // ---------- 1. Dark / Light Mode Toggle ----------
  const root = document.documentElement;
  const themeBtn = document.getElementById("btn-tema");
  const ICON_SUN = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="5"/><path d="M12 1v2M12 21v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42M1 12h2M21 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42"/></svg>';
  const ICON_MOON = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>';

  function syncThemeIcon() {
    if (!themeBtn) return;
    const isDark = root.getAttribute("data-theme") === "dark";
    themeBtn.innerHTML = isDark ? ICON_SUN : ICON_MOON;
    themeBtn.title = isDark ? "Ganti ke mode terang" : "Ganti ke mode gelap";
    themeBtn.setAttribute("aria-label", themeBtn.title);
  }

  if (themeBtn) {
    syncThemeIcon();
    themeBtn.addEventListener("click", function () {
      const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      try { localStorage.setItem("tema", next); } catch (_) {}
      syncThemeIcon();
    });
  }

  // ---------- 2. Active Navigation Highlight ----------
  const currentPath = window.location.pathname;
  document.querySelectorAll("header nav a[href]").forEach(function (link) {
    const href = link.getAttribute("href");
    if (href === currentPath || (href !== "/" && href !== "/admin" && currentPath.startsWith(href))) {
      link.classList.add("aktif");
    }
  });

  // ---------- 3. Auto-dismiss Toast Notifications ----------
  document.querySelectorAll(".toast").forEach(function (toast) {
    const closeBtn = toast.querySelector(".toast-close");
    function dismiss() {
      toast.classList.add("keluar-toast");
      setTimeout(function () { toast.remove(); }, 260);
    }
    if (closeBtn) closeBtn.addEventListener("click", dismiss);
    setTimeout(dismiss, 4500);
  });

  // ---------- 4. Custom Confirm Modal (XSS-safe via textContent) ----------
  const modal = document.getElementById("modal-konfirmasi");
  const modalTitle = document.getElementById("modal-judul");
  const modalText = document.getElementById("modal-pesan");
  const modalCancel = document.getElementById("modal-batal");
  const modalOk = document.getElementById("modal-ya");
  let pendingForm = null;

  function closeModal() {
    if (!modal) return;
    modal.classList.remove("buka");
    modal.setAttribute("aria-hidden", "true");
    pendingForm = null;
  }

  if (modal && modalCancel && modalOk) {
    document.querySelectorAll("form[data-confirm]").forEach(function (form) {
      form.addEventListener("submit", function (e) {
        e.preventDefault();
        pendingForm = form;
        if (modalTitle) modalTitle.textContent = form.dataset.confirmTitle || "Konfirmasi Hapus";
        if (modalText) modalText.textContent = form.dataset.confirm;
        modalOk.textContent = form.dataset.confirmButton || "Ya, Hapus";
        modal.classList.add("buka");
        modal.setAttribute("aria-hidden", "false");
        modalOk.focus();
      });
    });

    modalCancel.addEventListener("click", closeModal);
    modalOk.addEventListener("click", function () {
      if (pendingForm) {
        const f = pendingForm;
        closeModal();
        f.submit();
      }
    });
    modal.addEventListener("click", function (e) {
      if (e.target === modal) closeModal();
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && modal.classList.contains("buka")) closeModal();
    });
  }

  // ---------- 5. Show / Hide Password Toggle ----------
  const ICON_EYE = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>';
  const ICON_EYE_OFF = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg>';

  document.querySelectorAll("[data-toggle-pw]").forEach(function (btn) {
    btn.innerHTML = ICON_EYE;
    btn.addEventListener("click", function () {
      const target = document.getElementById(btn.dataset.togglePw);
      if (!target) return;
      const show = target.type === "password";
      target.type = show ? "text" : "password";
      btn.innerHTML = show ? ICON_EYE_OFF : ICON_EYE;
      btn.setAttribute("aria-label", show ? "Sembunyikan password" : "Lihat password");
    });
  });

  // ---------- 6. Password Strength Meter ----------
  const pwMeterInput = document.querySelector("[data-pw-strength]");
  const pwFill = document.getElementById("pw-strength-fill");
  const pwLabel = document.getElementById("pw-strength-label");
  if (pwMeterInput && pwFill && pwLabel) {
    pwMeterInput.addEventListener("input", function () {
      const val = pwMeterInput.value;
      if (!val) {
        pwFill.style.width = "0";
        pwLabel.textContent = "Minimal 6 karakter";
        pwLabel.style.color = "";
        return;
      }
      let score = 0;
      if (val.length >= 6) score += 1;
      if (val.length >= 10) score += 1;
      if (/[A-Z]/.test(val) && /[a-z]/.test(val)) score += 1;
      if (/\d/.test(val)) score += 1;
      if (/[^A-Za-z0-9]/.test(val)) score += 1;

      if (val.length < 6) {
        pwFill.style.width = "18%";
        pwFill.style.background = "#dc2626";
        pwLabel.textContent = "Terlalu pendek (minimal 6 karakter)";
        pwLabel.style.color = "#dc2626";
      } else if (score <= 2) {
        pwFill.style.width = "40%";
        pwFill.style.background = "#f59e0b";
        pwLabel.textContent = "Kekuatan: Lemah";
        pwLabel.style.color = "#d97706";
      } else if (score === 3) {
        pwFill.style.width = "70%";
        pwFill.style.background = "#2563eb";
        pwLabel.textContent = "Kekuatan: Sedang";
        pwLabel.style.color = "#2563eb";
      } else {
        pwFill.style.width = "100%";
        pwFill.style.background = "#16a34a";
        pwLabel.textContent = "Kekuatan: Kuat";
        pwLabel.style.color = "#16a34a";
      }
    });
  }

  // ---------- 7. Animated Counter Roll-Up ----------
  document.querySelectorAll("[data-count-to]").forEach(function (el) {
    const target = parseInt(el.dataset.countTo, 10) || 0;
    if (target <= 0) { el.textContent = "0"; return; }
    const duration = 450;
    const start = performance.now();
    function tick(now) {
      const progress = Math.min((now - start) / duration, 1);
      const eased = 1 - Math.pow(1 - progress, 3);
      el.textContent = Math.round(eased * target);
      if (progress < 1) requestAnimationFrame(tick);
    }
    requestAnimationFrame(tick);
  });

  // ---------- 8. Animated Status Distribution Chart ----------
  document.querySelectorAll("[data-chart-pct]").forEach(function (seg) {
    const pct = parseFloat(seg.dataset.chartPct) || 0;
    requestAnimationFrame(function () {
      seg.style.width = pct + "%";
    });
  });

  // ---------- 9. Live Character Counter ----------
  document.querySelectorAll("textarea[maxlength]").forEach(function (area) {
    const counter = document.querySelector('[data-counter-for="' + area.id + '"]');
    if (!counter) return;
    const max = parseInt(area.getAttribute("maxlength"), 10);
    function update() {
      const len = area.value.length;
      counter.textContent = len + " / " + max;
      counter.classList.toggle("hampir", len >= max * 0.8 && len < max);
      counter.classList.toggle("penuh-batas", len >= max);
    }
    update();
    area.addEventListener("input", update);
  });

  // ---------- 10. Live Table Search Filter ----------
  document.querySelectorAll("[data-live-table]").forEach(function (input) {
    const table = document.querySelector(input.dataset.liveTable);
    if (!table) return;
    const rows = Array.from(table.querySelectorAll("tbody tr")).filter(function (r) {
      return !r.classList.contains("baris-kosong");
    });
    const emptyMsg = table.querySelector(".baris-kosong-live");
    input.addEventListener("input", function () {
      const q = input.value.trim().toLowerCase();
      let visible = 0;
      rows.forEach(function (row) {
        const match = !q || row.textContent.toLowerCase().includes(q);
        row.style.display = match ? "" : "none";
        if (match) visible += 1;
      });
      if (emptyMsg) emptyMsg.style.display = visible === 0 && rows.length > 0 ? "" : "none";
    });
  });

  // ---------- 11. Category Chips & Live Filter on /lapor ----------
  const kategoriChips = document.querySelectorAll("[data-kategori-filter]");
  const kerusakanSearch = document.getElementById("cari-kerusakan");
  const pilihanCards = Array.from(document.querySelectorAll("[data-kerusakan-item]"));
  if (pilihanCards.length > 0 && (kategoriChips.length > 0 || kerusakanSearch)) {
    let activeKategori = "semua";
    function filterPilihan() {
      const q = kerusakanSearch ? kerusakanSearch.value.trim().toLowerCase() : "";
      pilihanCards.forEach(function (card) {
        const matchKat = activeKategori === "semua" || card.dataset.kategori === activeKategori;
        const matchQ = !q || card.textContent.toLowerCase().includes(q);
        card.style.display = matchKat && matchQ ? "" : "none";
      });
    }
    kategoriChips.forEach(function (chip) {
      chip.addEventListener("click", function () {
        activeKategori = chip.dataset.kategoriFilter;
        kategoriChips.forEach(function (c) { c.classList.toggle("aktif", c === chip); });
        filterPilihan();
      });
    });
    if (kerusakanSearch) kerusakanSearch.addEventListener("input", filterPilihan);
  }
})();
