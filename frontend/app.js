/* Swiggy Flock — Consumer-Grade Frontend Controller (Vanilla JS)
 * Connects strictly to relative /api/* endpoints served by FastAPI.
 */

(() => {
  "use strict";

  const SESSION_KEY = "swiggy_flock_session_v2";
  const SOLO_FEE_INR = 48;

  const AVATAR_COLORS = [
    "bg-orange-100 text-orange-700",
    "bg-emerald-100 text-emerald-700",
    "bg-indigo-100 text-indigo-700",
    "bg-rose-100 text-rose-700",
    "bg-amber-100 text-amber-800",
    "bg-sky-100 text-sky-700",
  ];

  const state = {
    session: null, // { role: 'student'|'ops', student?: {...}, ops_manager?: {...} }
    colleges: [],
    windows: [],
    selectedWindowId: null,
    countdownBaseTs: Date.now(),
    countdownTimer: null,

    // Catalog & filters (fetched once per college, filtered locally in 0ms)
    allDishes: [],
    items: [],
    dineoutDeals: [],
    filterCategory: "All", // All | Meals | Instamart
    vegOnly: false,
    under150: false,
    searchQuery: "",

    // Cart: { [itemId]: { item, qty } }
    cart: {},

    // Order History & Tracking
    orders: [],
    pendingCancelOrderId: null,

    // Ops
    opsData: null,
    opsCollegeFilter: "all",
  };

  // ---------------------------------------------------------------------------
  // Utilities
  // ---------------------------------------------------------------------------

  const $ = (id) => document.getElementById(id);
  const inr = (v) => `₹${Number(v || 0).toLocaleString("en-IN")}`;

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function initials(name) {
    return String(name || "S")
      .trim()
      .split(/\s+/)
      .slice(0, 2)
      .map((p) => p[0] || "")
      .join("")
      .toUpperCase();
  }

  function toast(message, type = "success") {
    const host = $("toast-container");
    const el = document.createElement("div");
    const palette =
      type === "error"
        ? "bg-red-600 text-white"
        : type === "info"
        ? "bg-swiggy-ink text-white"
        : "bg-swiggy-green text-white";
    el.className = `pointer-events-auto rounded-2xl px-4 py-3 text-xs font-bold shadow-float flex items-center gap-2 animate-pop-in ${palette}`;
    el.textContent = message;
    host.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transition = "opacity 0.25s ease";
      setTimeout(() => el.remove(), 260);
    }, 3200);
  }

  async function api(path, options = {}) {
    const res = await fetch(path, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    let data = null;
    try {
      data = await res.json();
    } catch {
      data = null;
    }
    if (!res.ok) {
      throw new Error((data && (data.detail || data.message)) || `Request failed (${res.status})`);
    }
    return data;
  }

  function saveSession(session) {
    state.session = session;
    try {
      sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
    } catch {
      // Ignore storage quota issues
    }
  }

  function loadSavedSession() {
    try {
      const raw = sessionStorage.getItem(SESSION_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  function clearSession() {
    state.session = null;
    state.cart = {};
    state.orders = [];
    state.pendingCancelOrderId = null;
    state.selectedWindowId = null;
    stopCountdown();
    try {
      sessionStorage.removeItem(SESSION_KEY);
    } catch {
      // Ignore
    }
  }

  function formatCountdown(minsInitial) {
    const elapsedSec = Math.floor((Date.now() - state.countdownBaseTs) / 1000);
    const remaining = Math.max(0, Math.round(minsInitial * 60) - elapsedSec);
    const m = Math.floor(remaining / 60);
    const s = remaining % 60;
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }

  function startCountdown() {
    stopCountdown();
    state.countdownTimer = setInterval(() => {
      document.querySelectorAll("[data-countdown-mins]").forEach((node) => {
        const mins = Number(node.getAttribute("data-countdown-mins") || 0);
        node.textContent = `Closes in ${formatCountdown(mins)}`;
      });
    }, 1000);
  }

  function stopCountdown() {
    if (state.countdownTimer) {
      clearInterval(state.countdownTimer);
      state.countdownTimer = null;
    }
  }

  function getSelectedWindow() {
    return state.windows.find((w) => w.window_id === state.selectedWindowId) || state.windows[0] || null;
  }

  // ---------------------------------------------------------------------------
  // Screen Routing
  // ---------------------------------------------------------------------------

  function showScreen(name) {
    $("screen-login").classList.toggle("hidden", name !== "login");
    $("screen-student").classList.toggle("hidden", name !== "student");
    $("screen-ops").classList.toggle("hidden", name !== "ops");
    if (name !== "student") {
      $("floating-cart-bar").classList.add("hidden");
    } else {
      renderFloatingCart();
    }
  }

  // ---------------------------------------------------------------------------
  // Screen 1: Login Gateway
  // ---------------------------------------------------------------------------

  function populateCollegeSelect(selectEl, selectedId = null) {
    selectEl.innerHTML = state.colleges
      .map(
        (c) =>
          `<option value="${esc(c.college_id)}" ${c.college_id === selectedId ? "selected" : ""}>${esc(c.name)}</option>`
      )
      .join("");
  }

  function populateHostelSelect(collegeId, hostelSelectEl, preferredHostel = null) {
    const col = state.colleges.find((c) => c.college_id === collegeId) || state.colleges[0];
    if (!col) return;
    hostelSelectEl.innerHTML = (col.hostels || [])
      .map(
        (h) =>
          `<option value="${esc(h)}" ${h === preferredHostel ? "selected" : ""}>${esc(h)}</option>`
      )
      .join("");
  }

  function switchLoginTab(tab) {
    const isStudent = tab === "student";
    $("student-login-form").classList.toggle("hidden", !isStudent);
    $("ops-login-form").classList.toggle("hidden", isStudent);
    $("login-error").classList.add("hidden");

    $("login-tab-student").className = isStudent
      ? "h-10 rounded-xl text-sm font-bold transition bg-white text-swiggy-ink shadow-sm"
      : "h-10 rounded-xl text-sm font-semibold transition text-swiggy-slate hover:text-swiggy-ink";
    $("login-tab-ops").className = !isStudent
      ? "h-10 rounded-xl text-sm font-bold transition bg-white text-swiggy-ink shadow-sm"
      : "h-10 rounded-xl text-sm font-semibold transition text-swiggy-slate hover:text-swiggy-ink";
  }

  async function loadColleges() {
    try {
      const data = await api("/api/colleges");
      state.colleges = data.colleges || [];
      populateCollegeSelect($("stu-college"), "rvce");
      populateHostelSelect($("stu-college").value, $("stu-hostel"));

      // Also hydrate Ops campus filter
      const opsFilter = $("ops-college-filter");
      opsFilter.innerHTML =
        `<option value="all">All Campuses (${state.colleges.length})</option>` +
        state.colleges
          .map((c) => `<option value="${esc(c.college_id)}">${esc(c.name)}</option>`)
          .join("");
    } catch (err) {
      showLoginError(`Could not load campuses: ${err.message}`);
    }
  }

  function showLoginError(msg) {
    const box = $("login-error");
    box.textContent = msg;
    box.classList.remove("hidden");
  }

  async function handleStudentLogin(e) {
    e.preventDefault();
    $("login-error").classList.add("hidden");

    const name = $("stu-name").value.trim();
    const college_id = $("stu-college").value;
    const hostel = $("stu-hostel").value;
    if (!name || !college_id || !hostel) {
      showLoginError("Please fill in your name, college, and hostel block.");
      return;
    }

    const btn = $("stu-login-btn");
    btn.disabled = true;
    btn.textContent = "Entering Campus...";
    try {
      const data = await api("/api/auth/student", {
        method: "POST",
        body: JSON.stringify({ name, college_id, hostel }),
      });
      saveSession(data);
      await enterStudentApp();
    } catch (err) {
      showLoginError(err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "Enter Campus Flock";
    }
  }

  async function handleOpsLogin(e) {
    e.preventDefault();
    $("login-error").classList.add("hidden");

    const ops_id = $("ops-id").value.trim();
    const pin = $("ops-pin").value.trim();
    if (!ops_id || !pin) {
      showLoginError("Enter your Ops Manager ID and PIN.");
      return;
    }

    const btn = $("ops-login-btn");
    btn.disabled = true;
    btn.textContent = "Signing in...";
    try {
      const data = await api("/api/auth/ops", {
        method: "POST",
        body: JSON.stringify({ ops_id, pin }),
      });
      saveSession(data);
      await enterOpsConsole();
    } catch (err) {
      showLoginError(err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "Sign In to Ops Console";
    }
  }

  // ---------------------------------------------------------------------------
  // Screen 2: Student App
  // ---------------------------------------------------------------------------

  async function enterStudentApp() {
    const stu = state.session?.student;
    if (!stu) return showScreen("login");

    $("nav-college-name").textContent = stu.college_short || stu.college_name;
    $("nav-hostel-name").textContent = stu.hostel;
    $("windows-hostel-subtitle").textContent = `${stu.college_short || stu.college_name} • ${stu.hostel}`;
    $("nav-student-name").textContent = stu.name;
    $("nav-student-avatar").textContent = initials(stu.name);

    state.filterCategory = "All";
    state.vegOnly = false;
    state.under150 = false;
    state.searchQuery = "";
    $("dish-search-input").value = "";
    $("dish-search-mobile").value = "";
    updateFilterPillStyles();

    showScreen("student");
    await Promise.all([loadCampusWindows(stu.college_id), loadCatalog(), loadStudentOrders()]);
  }

  async function loadCampusWindows(collegeId) {
    try {
      const data = await api(`/api/campus/${encodeURIComponent(collegeId)}/windows`);
      state.windows = data.windows || [];
      state.countdownBaseTs = Date.now();
      if (!state.selectedWindowId || !state.windows.some((w) => w.window_id === state.selectedWindowId)) {
        state.selectedWindowId = state.windows[0]?.window_id || null;
      }
      renderStudentWindows();
      startCountdown();
      renderFloatingCart();
    } catch (err) {
      toast(`Failed to load gate drops: ${err.message}`, "error");
    }
  }

  function renderStudentWindows() {
    const grid = $("stu-windows-grid");
    if (!state.windows.length) {
      grid.innerHTML = `<div class="col-span-full bg-white rounded-2xl p-6 text-center text-sm text-swiggy-muted shadow-soft">No active drop windows right now.</div>`;
      return;
    }

    grid.innerHTML = state.windows
      .map((win) => {
        const selected = win.window_id === state.selectedWindowId;
        const unlocked = win.free_delivery_unlocked;
        const pct = Math.min(100, Math.round(win.fill_progress_pct));
        const mates = win.joined_students || [];
        const visibleMates = mates.slice(0, 4);
        const overflow = Math.max(0, mates.length - 4);

        const avatarsHtml = visibleMates
          .map((m, i) => {
            const tone = AVATAR_COLORS[i % AVATAR_COLORS.length];
            return `<span title="${esc(m.student_name)} (${esc(m.hostel)})" class="w-7 h-7 rounded-full border-2 border-white ${tone} text-[10px] font-extrabold flex items-center justify-center shadow-sm">${esc(initials(m.student_name))}</span>`;
          })
          .join("");
        const overflowHtml =
          overflow > 0
            ? `<span class="w-7 h-7 rounded-full border-2 border-white bg-gray-200 text-swiggy-ink text-[10px] font-extrabold flex items-center justify-center">+${overflow}</span>`
            : "";

        const statusText = unlocked
          ? `${win.student_count}/${win.min_students} joined — ₹0 delivery unlocked!`
          : `${win.student_count}/${win.min_students} joined — ${win.students_needed} more for ₹0 delivery!`;

        return `
          <button
            type="button"
            data-window-id="${esc(win.window_id)}"
            class="stu-win-card text-left rounded-2xl bg-white p-4 sm:p-5 border transition-all duration-150 flex flex-col justify-between gap-3.5 ${
              selected
                ? "border-swiggy-orange shadow-active"
                : "border-gray-100 shadow-soft hover:shadow-card hover:border-swiggy-border"
            }"
          >
            <div class="w-full flex items-start justify-between gap-2">
              <div class="space-y-1">
                <span class="font-display font-extrabold text-[15px] text-swiggy-ink block leading-snug">
                  ${esc(win.title)}
                </span>
                <span class="inline-flex items-center gap-1.5 text-[11px] font-semibold ${win.closes_in_mins <= 20 ? "text-swiggy-dark" : "text-swiggy-muted"}">
                  <svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2">
                    <circle cx="12" cy="12" r="10" />
                    <polyline points="12 6 12 12 16 14" />
                  </svg>
                  <span data-countdown-mins="${win.closes_in_mins}">Closes in ${formatCountdown(win.closes_in_mins)}</span>
                </span>
              </div>
              ${
                unlocked
                  ? `<span class="px-2.5 py-0.5 rounded-full text-[10px] font-extrabold bg-swiggy-greenSoft text-swiggy-green border border-emerald-200 whitespace-nowrap">₹0 FREE</span>`
                  : `<span class="px-2.5 py-0.5 rounded-full text-[10px] font-extrabold bg-swiggy-soft text-swiggy-dark border border-swiggy-border whitespace-nowrap">${win.students_needed} left</span>`
              }
            </div>

            <div class="w-full space-y-2">
              <div class="flex items-center justify-between gap-2">
                <div class="flex items-center -space-x-2">
                  ${avatarsHtml}${overflowHtml}
                </div>
                <span class="text-[10px] font-bold uppercase tracking-wider ${selected ? "text-swiggy-orange" : "text-swiggy-muted"}">
                  ${selected ? "Selected ✓" : "Select Slot"}
                </span>
              </div>

              <div class="w-full h-2.5 rounded-full bg-gray-100 overflow-hidden">
                <div
                  class="h-full rounded-full transition-all duration-500 ${unlocked ? "bg-swiggy-green" : "bg-swiggy-orange"}"
                  style="width: ${pct}%"
                ></div>
              </div>
              <p class="text-[11px] font-semibold ${unlocked ? "text-swiggy-green" : "text-swiggy-slate"}">
                ${esc(statusText)}
              </p>
            </div>
          </button>
        `;
      })
      .join("");

    grid.querySelectorAll(".stu-win-card").forEach((card) => {
      card.addEventListener("click", () => {
        state.selectedWindowId = card.getAttribute("data-window-id");
        renderStudentWindows();
        renderFloatingCart();
      });
    });
  }

  async function loadCatalog() {
    const stu = state.session?.student;
    if (!stu) return;

    try {
      // Fetch complete unfiltered campus catalog once per college
      const data = await api(`/api/campus/${encodeURIComponent(stu.college_id)}/catalog`);
      state.allDishes = data.items || [];
      state.dineoutDeals = data.dineout_deals || [];
      applyLocalFilters();
      renderDineoutCarousel();
    } catch (err) {
      toast(`Could not load menu: ${err.message}`, "error");
    }
  }

  function applyLocalFilters() {
    const q = state.searchQuery.trim().toLowerCase();
    const tokens = q ? q.split(/\s+/).filter(Boolean) : [];
    const cat = state.filterCategory;

    state.items = state.allDishes.filter((item) => {
      if (cat !== "All" && item.category !== cat) return false;
      if (state.vegOnly && !item.is_veg) return false;
      if (state.under150 && Number(item.price_inr) > 150) return false;
      if (tokens.length > 0) {
        const haystack = `${item.name || ""} ${item.restaurant || ""} ${item.category || ""} ${item.tag || ""} ${item.is_veg ? "veg" : "nonveg non-veg chicken"}`.toLowerCase();
        if (!tokens.every((tok) => haystack.includes(tok))) return false;
      }
      return true;
    });

    renderDishGrid();
  }

  function updateFilterPillStyles() {
    document.querySelectorAll(".cat-pill").forEach((pill) => {
      const active = pill.getAttribute("data-filter") === state.filterCategory;
      pill.className = active
        ? "cat-pill px-4 py-2 rounded-full text-xs font-bold border transition whitespace-nowrap bg-swiggy-orange text-white border-swiggy-orange shadow-sm"
        : "cat-pill px-4 py-2 rounded-full text-xs font-bold border transition whitespace-nowrap bg-white text-swiggy-slate border-gray-200 hover:border-swiggy-orange hover:text-swiggy-dark";
    });

    $("pill-veg").className = state.vegOnly
      ? "px-4 py-2 rounded-full text-xs font-bold border transition whitespace-nowrap bg-swiggy-greenSoft text-swiggy-green border-swiggy-green flex items-center gap-1.5 shadow-sm"
      : "px-4 py-2 rounded-full text-xs font-bold border transition whitespace-nowrap bg-white text-swiggy-slate border-gray-200 hover:border-swiggy-green hover:text-swiggy-green flex items-center gap-1.5";

    $("pill-under150").className = state.under150
      ? "px-4 py-2 rounded-full text-xs font-bold border transition whitespace-nowrap bg-swiggy-orange text-white border-swiggy-orange shadow-sm"
      : "px-4 py-2 rounded-full text-xs font-bold border transition whitespace-nowrap bg-white text-swiggy-slate border-gray-200 hover:border-swiggy-orange hover:text-swiggy-dark";
  }

  function buildStepperMarkup(itemId, qty) {
    if (qty > 0) {
      return `<div class="absolute -bottom-3 left-1/2 -translate-x-1/2 w-[92px] h-9 rounded-lg bg-white border border-swiggy-green shadow-md flex items-center justify-between px-1.5 text-swiggy-green font-display font-extrabold text-sm">
                <button type="button" data-dec="${esc(itemId)}" class="w-6 h-6 flex items-center justify-center rounded hover:bg-emerald-50 text-base leading-none">−</button>
                <span>${qty}</span>
                <button type="button" data-inc="${esc(itemId)}" class="w-6 h-6 flex items-center justify-center rounded hover:bg-emerald-50 text-base leading-none">+</button>
              </div>`;
    }
    return `<button
              type="button"
              data-add="${esc(itemId)}"
              class="absolute -bottom-3 left-1/2 -translate-x-1/2 w-[88px] h-9 rounded-lg bg-white hover:bg-swiggy-soft border border-gray-200 hover:border-swiggy-orange shadow-md text-swiggy-green hover:text-swiggy-orange font-display font-extrabold text-xs tracking-wide transition"
            >
              ADD
            </button>`;
  }

  function bindStepperEvents(root) {
    root.querySelectorAll("[data-add]").forEach((btn) => {
      btn.addEventListener("click", () => adjustCartItem(btn.getAttribute("data-add"), 1));
    });
    root.querySelectorAll("[data-inc]").forEach((btn) => {
      btn.addEventListener("click", () => adjustCartItem(btn.getAttribute("data-inc"), 1));
    });
    root.querySelectorAll("[data-dec]").forEach((btn) => {
      btn.addEventListener("click", () => adjustCartItem(btn.getAttribute("data-dec"), -1));
    });
  }

  function updateCardStepper(itemId) {
    const slot = document.querySelector(`[data-stepper-slot="${CSS.escape(itemId)}"]`);
    if (!slot) return false;
    const qty = state.cart[itemId]?.qty || 0;
    slot.innerHTML = buildStepperMarkup(itemId, qty);
    bindStepperEvents(slot);
    return true;
  }

  function renderDishGrid() {
    const grid = $("dish-grid");
    const countLabel = $("catalog-count-label");
    countLabel.textContent = state.items.length
      ? `${state.items.length} dish${state.items.length === 1 ? "" : "es"} ready for gate-drop batching`
      : "No matching dishes";

    if (!state.items.length) {
      grid.innerHTML = `
        <div class="col-span-full bg-white rounded-2xl border border-dashed border-gray-200 p-10 text-center">
          <p class="font-display font-bold text-base text-swiggy-ink">No dishes match your filters</p>
          <p class="text-xs text-swiggy-muted mt-1">Try clearing your search or toggling off "Under ₹150" / "Veg Only".</p>
        </div>
      `;
      return;
    }

    grid.innerHTML = state.items
      .map((item) => {
        const qty = state.cart[item.id]?.qty || 0;
        const soloPrice = Number(item.price_inr) + SOLO_FEE_INR;
        const isVeg = Boolean(item.is_veg);

        return `
          <article class="bg-white rounded-2xl border border-gray-100 shadow-soft hover:shadow-card transition p-4 pb-6 flex items-start justify-between gap-3.5">
            <!-- Left Details -->
            <div class="min-w-0 flex-1 space-y-1.5">
              <div class="flex items-center flex-wrap gap-1.5">
                <span class="diet-mark ${isVeg ? "text-swiggy-green" : "nonveg text-red-600"}" title="${isVeg ? "Veg" : "Non-Veg"}"></span>
                <span class="text-[10px] font-bold uppercase tracking-wide px-1.5 py-0.5 rounded bg-swiggy-soft text-swiggy-dark">
                  ${esc(item.tag || item.category)}
                </span>
              </div>

              <h3 class="font-display font-bold text-[15px] text-swiggy-ink leading-snug line-clamp-2">
                ${esc(item.name)}
              </h3>
              <p class="text-xs font-medium text-swiggy-muted truncate">
                ${esc(item.restaurant)}
              </p>

              <div class="flex items-center gap-1.5 pt-0.5 text-[11px] font-bold text-swiggy-slate">
                <span class="inline-flex items-center gap-0.5 text-swiggy-green">
                  <span>★</span> ${Number(item.rating || 4.3).toFixed(1)}
                </span>
                <span class="text-gray-300">•</span>
                <span class="font-medium text-swiggy-muted">${item.prep_mins || 15} mins</span>
              </div>

              <div class="pt-1 flex items-baseline gap-2">
                <span class="font-display font-extrabold text-base text-swiggy-ink">${inr(item.price_inr)}</span>
                <span class="text-[11px] text-gray-400 line-through font-medium">Solo: ${inr(soloPrice)}</span>
              </div>
            </div>

            <!-- Right Image + Overlapping ADD Stepper -->
            <div class="relative w-28 h-28 shrink-0 rounded-xl bg-gray-100">
              <img
                src="${esc(item.image_url)}"
                alt="${esc(item.name)}"
                width="112"
                height="112"
                loading="lazy"
                decoding="async"
                class="w-28 h-28 object-cover rounded-xl bg-gray-100"
              />
              <div data-stepper-slot="${esc(item.id)}">
                ${buildStepperMarkup(item.id, qty)}
              </div>
            </div>
          </article>
        `;
      })
      .join("");

    bindStepperEvents(grid);
  }

  function renderDineoutCarousel() {
    const row = $("dineout-carousel");
    if (!state.dineoutDeals.length) {
      row.innerHTML = "";
      return;
    }

    row.innerHTML = state.dineoutDeals
      .slice(0, 4)
      .map(
        (deal) => `
        <article class="snap-start shrink-0 w-[272px] sm:w-[290px] bg-white rounded-2xl border border-gray-100 shadow-soft hover:shadow-card transition overflow-hidden">
          <div class="relative h-32 bg-gray-100">
            <img src="${esc(deal.image_url)}" alt="${esc(deal.restaurant)}" loading="lazy" decoding="async" class="w-full h-32 object-cover bg-gray-100" />
            <div class="absolute inset-0 bg-gradient-to-t from-black/70 via-black/15 to-transparent"></div>
            <span class="absolute bottom-2.5 left-3 right-3 font-display font-extrabold text-xs text-white truncate">
              ${esc(deal.discount)}
            </span>
          </div>
          <div class="p-3.5 space-y-1">
            <div class="flex items-start justify-between gap-2">
              <h3 class="font-display font-bold text-sm text-swiggy-ink truncate">${esc(deal.restaurant)}</h3>
              <span class="inline-flex items-center gap-0.5 text-[11px] font-bold text-white bg-swiggy-green px-1.5 py-0.5 rounded shrink-0">
                ★ ${Number(deal.rating || 4.4).toFixed(1)}
              </span>
            </div>
            <p class="text-[11px] text-swiggy-muted truncate">${esc(deal.cuisine)}</p>
            <p class="text-[11px] font-semibold text-swiggy-slate pt-0.5">${esc(deal.distance)}</p>
          </div>
        </article>
      `
      )
      .join("");
  }

  // ---------------------------------------------------------------------------
  // Cart & Checkout
  // ---------------------------------------------------------------------------

  function adjustCartItem(itemId, delta) {
    const existing = state.cart[itemId];
    const sourceItem =
      (existing && existing.item) ||
      state.allDishes.find((i) => i.id === itemId) ||
      state.items.find((i) => i.id === itemId);
    if (!sourceItem) return;

    const nextQty = (existing ? existing.qty : 0) + delta;
    if (nextQty <= 0) {
      delete state.cart[itemId];
    } else {
      state.cart[itemId] = { item: sourceItem, qty: nextQty };
    }
    // Update stepper in-place (0ms, no image re-decode)
    if (!updateCardStepper(itemId)) {
      renderDishGrid();
    }
    renderFloatingCart();
    if (!$("cart-modal").classList.contains("hidden")) {
      renderCartModal();
    }
  }

  function getCartTotals() {
    const entries = Object.values(state.cart);
    const totalCount = entries.reduce((sum, e) => sum + e.qty, 0);
    const subtotal = entries.reduce((sum, e) => sum + e.item.price_inr * e.qty, 0);
    return { entries, totalCount, subtotal };
  }

  function renderFloatingCart() {
    const bar = $("floating-cart-bar");
    const { totalCount, subtotal } = getCartTotals();
    if (totalCount === 0 || $("screen-student").classList.contains("hidden")) {
      bar.classList.add("hidden");
      return;
    }

    const win = getSelectedWindow();
    $("cart-bar-summary").textContent = `${totalCount} item${totalCount === 1 ? "" : "s"} | ${inr(subtotal)}`;
    $("cart-bar-sub").textContent = win ? `Drop slot: ${win.title}` : "Ready to join your flock";
    bar.classList.remove("hidden");
  }

  function openCartModal() {
    const { totalCount } = getCartTotals();
    if (totalCount === 0) return;
    renderCartModal();
    $("cart-modal").classList.remove("hidden");
  }

  function renderCartModal() {
    const { entries, totalCount, subtotal } = getCartTotals();
    if (totalCount === 0) {
      $("cart-modal").classList.add("hidden");
      return;
    }

    const stu = state.session?.student;
    const win = getSelectedWindow();
    $("cart-modal-location").textContent = `${stu?.name || "Student"} • ${stu?.college_short || ""} • ${stu?.hostel || ""}`;

    const willCount = (win?.student_count || 0) + 1;
    const minNeeded = win?.min_students || 4;
    const getsFreeNow = willCount >= minNeeded;

    if (win) {
      $("cart-window-title").textContent = win.title;
      $("cart-window-status").textContent = win.free_delivery_unlocked
        ? `${win.student_count}/${minNeeded} joined — ₹0 delivery already unlocked!`
        : getsFreeNow
        ? `${win.student_count}/${minNeeded} joined — your order unlocks ₹0 for everyone!`
        : `${win.student_count}/${minNeeded} joined — ${minNeeded - willCount} more after you for ₹0!`;
      $("cart-window-badge").textContent = getsFreeNow ? "FREE Delivery" : `${minNeeded - willCount} more`;
      $("cart-window-badge").className = getsFreeNow
        ? "px-2.5 py-1 rounded-full text-[11px] font-bold bg-swiggy-greenSoft text-swiggy-green border border-emerald-200 whitespace-nowrap"
        : "px-2.5 py-1 rounded-full text-[11px] font-bold bg-white text-swiggy-dark border border-swiggy-border whitespace-nowrap";
    }

    $("cart-items-list").innerHTML = entries
      .map(
        ({ item, qty }) => `
        <div class="py-3 flex items-center justify-between gap-3">
          <div class="flex items-center gap-2.5 min-w-0 flex-1">
            <span class="diet-mark ${item.is_veg ? "text-swiggy-green" : "nonveg text-red-600"}"></span>
            <div class="min-w-0">
              <p class="text-sm font-bold text-swiggy-ink truncate">${esc(item.name)}</p>
              <p class="text-[11px] text-swiggy-muted truncate">${esc(item.restaurant)} • ${inr(item.price_inr)} each</p>
            </div>
          </div>

          <div class="flex items-center gap-3 shrink-0">
            <div class="w-20 h-8 rounded-lg bg-white border border-gray-200 flex items-center justify-between px-1 text-swiggy-green font-display font-extrabold text-xs">
              <button type="button" data-cart-dec="${esc(item.id)}" class="w-5 h-5 flex items-center justify-center rounded hover:bg-emerald-50">−</button>
              <span>${qty}</span>
              <button type="button" data-cart-inc="${esc(item.id)}" class="w-5 h-5 flex items-center justify-center rounded hover:bg-emerald-50">+</button>
            </div>
            <span class="font-display font-bold text-sm text-swiggy-ink w-12 text-right">${inr(item.price_inr * qty)}</span>
          </div>
        </div>
      `
      )
      .join("");

    $("cart-items-list").querySelectorAll("[data-cart-dec]").forEach((b) =>
      b.addEventListener("click", () => adjustCartItem(b.getAttribute("data-cart-dec"), -1))
    );
    $("cart-items-list").querySelectorAll("[data-cart-inc]").forEach((b) =>
      b.addEventListener("click", () => adjustCartItem(b.getAttribute("data-cart-inc"), 1))
    );

    const deliveryFee = getsFreeNow ? 0 : SOLO_FEE_INR;
    const totalPay = subtotal + deliveryFee;

    $("bill-subtotal").textContent = inr(subtotal);
    $("bill-fee").innerHTML = getsFreeNow
      ? `<span class="line-through text-gray-400 font-medium mr-1.5">${inr(SOLO_FEE_INR)}</span><span class="text-swiggy-green font-extrabold">FREE</span>`
      : `<span class="font-semibold text-swiggy-ink">${inr(SOLO_FEE_INR)}</span>`;
    $("bill-total").textContent = inr(totalPay);

    if (getsFreeNow) {
      $("bill-savings-row").className = "rounded-xl bg-swiggy-greenSoft border border-emerald-200 px-3 py-2 text-xs font-bold text-swiggy-green flex items-center justify-between";
      $("bill-savings-row").innerHTML = `<span>Total Flock Savings</span><span>${inr(SOLO_FEE_INR)}</span>`;
    } else {
      $("bill-savings-row").className = "rounded-xl bg-swiggy-soft border border-swiggy-border px-3 py-2 text-xs font-semibold text-swiggy-dark flex items-center justify-between";
      $("bill-savings-row").innerHTML = `<span>Fee drops to ₹0 automatically once 4 students join</span><span>Save ${inr(SOLO_FEE_INR)}</span>`;
    }
  }

  async function submitFlockOrder() {
    const stu = state.session?.student;
    const win = getSelectedWindow();
    const { entries } = getCartTotals();
    if (!stu || !win || !entries.length) return;

    const btn = $("place-order-btn");
    btn.disabled = true;
    btn.textContent = "Confirming your spot...";

    try {
      const payload = {
        student_name: stu.name,
        hostel: stu.hostel,
        window_id: win.window_id,
        items: entries.map(({ item, qty }) => ({
          id: item.id,
          name: item.name,
          restaurant: item.restaurant,
          category: item.category,
          price_inr: item.price_inr,
          qty,
        })),
      };

      const data = await api(`/api/campus/${encodeURIComponent(stu.college_id)}/order`, {
        method: "POST",
        body: JSON.stringify(payload),
      });

      // Update window state live
      const idx = state.windows.findIndex((w) => w.window_id === data.window.window_id);
      if (idx >= 0) {
        state.windows[idx] = data.window;
      }

      // Reset cart & refresh UI
      state.cart = {};
      $("cart-modal").classList.add("hidden");
      renderStudentWindows();
      renderDishGrid();
      renderFloatingCart();
      loadStudentOrders();

      // Show Order Confirmed modal
      const rcpt = data.receipt;
      $("confirm-order-id").textContent = `Order #${rcpt.order_id} • ${rcpt.window_title}`;
      $("confirm-gate-text").textContent = `Meet our Swiggy runner at ${rcpt.college_name} — ${rcpt.hostel} Main Gate table during the ${rcpt.window_title} slot. Show Order #${rcpt.order_id}.`;
      $("confirm-total-paid").textContent = inr(rcpt.total_inr);

      if (rcpt.free_delivery_unlocked) {
        $("confirm-unlock-pill").textContent = rcpt.just_unlocked_free_delivery
          ? `You unlocked ₹0 delivery for everyone! Saved ${inr(rcpt.savings_inr)}`
          : `₹0 Delivery Locked! Saved ${inr(rcpt.savings_inr)}`;
        $("confirm-unlock-pill").className = "inline-flex items-center px-3 py-1 rounded-full text-xs font-extrabold bg-swiggy-greenSoft text-swiggy-green border border-emerald-200 mb-2";
        $("confirm-savings").textContent = `${inr(rcpt.savings_inr)} saved`;
      } else {
        const left = data.window.students_needed;
        $("confirm-unlock-pill").textContent = `Joined Flock! ${left} more for ₹0 delivery`;
        $("confirm-unlock-pill").className = "inline-flex items-center px-3 py-1 rounded-full text-xs font-extrabold bg-swiggy-soft text-swiggy-dark border border-swiggy-border mb-2";
        $("confirm-savings").textContent = `₹0 now (₹48 waived at 4+)`;
      }

      $("confirm-modal").classList.remove("hidden");
    } catch (err) {
      toast(`Could not place order: ${err.message}`, "error");
    } finally {
      btn.disabled = false;
      btn.textContent = "Join Flock & Place Order";
    }
  }

  function openHostelmatesModal() {
    const win = getSelectedWindow();
    if (!win) return;
    $("mates-modal-title").textContent = win.title;
    $("mates-modal-sub").textContent = `${win.student_count}/${win.min_students} hostelmates currently joined`;

    const list = win.joined_students || [];
    $("mates-modal-list").innerHTML = list
      .slice()
      .reverse()
      .map(
        (m, i) => `
        <div class="py-3 flex items-center justify-between gap-3">
          <div class="flex items-center gap-3 min-w-0">
            <span class="w-9 h-9 rounded-full ${AVATAR_COLORS[i % AVATAR_COLORS.length]} font-display font-bold text-xs flex items-center justify-center shrink-0">
              ${esc(initials(m.student_name))}
            </span>
            <div class="min-w-0">
              <p class="text-sm font-bold text-swiggy-ink truncate">${esc(m.student_name)}</p>
              <p class="text-xs text-swiggy-muted truncate">${esc(m.hostel)} • ${esc(m.item_summary)}</p>
            </div>
          </div>
          <span class="font-display font-bold text-sm text-swiggy-ink shrink-0">${inr(m.subtotal_inr)}</span>
        </div>
      `
      )
      .join("");
    $("mates-modal").classList.remove("hidden");
  }

  function openLocationModal() {
    const stu = state.session?.student;
    if (!stu) return;
    populateCollegeSelect($("loc-college"), stu.college_id);
    populateHostelSelect(stu.college_id, $("loc-hostel"), stu.hostel);
    $("location-modal").classList.remove("hidden");
  }

  async function saveLocationChange() {
    const nextCollegeId = $("loc-college").value;
    const nextHostel = $("loc-hostel").value;
    const col = state.colleges.find((c) => c.college_id === nextCollegeId);
    if (!col || !state.session?.student) return;

    const collegeChanged = nextCollegeId !== state.session.student.college_id;
    state.session.student.college_id = col.college_id;
    state.session.student.college_name = col.name;
    state.session.student.college_short = col.short_name;
    state.session.student.hostel = nextHostel;
    saveSession(state.session);

    if (collegeChanged) {
      state.cart = {};
      state.selectedWindowId = null;
    }

    $("nav-college-name").textContent = col.short_name;
    $("nav-hostel-name").textContent = nextHostel;
    $("windows-hostel-subtitle").textContent = `${col.short_name} • ${nextHostel}`;
    $("location-modal").classList.add("hidden");

    await Promise.all([loadCampusWindows(col.college_id), loadCatalog()]);
    toast(`Updated drop gate to ${col.short_name} • ${nextHostel}`);
  }

  // ---------------------------------------------------------------------------
  // My Orders, Live Tracking Drawer & Cancellation
  // ---------------------------------------------------------------------------

  const TRACKER_STEPS = [
    { key: "joined", label: "Joined Flock" },
    { key: "preparing", label: "Kitchen Preparing" },
    { key: "route", label: "Rider En Route" },
    { key: "gate", label: "At Hostel Gate" },
  ];

  function statusToStepIndex(status) {
    switch (status) {
      case "Batch Filling":
        return 0;
      case "Kitchen Preparing":
        return 1;
      case "Rider En Route":
        return 2;
      case "At Hostel Gate":
      case "Delivered":
        return 3;
      default:
        return -1;
    }
  }

  function statusBadgeClasses(status) {
    switch (status) {
      case "Batch Filling":
        return "bg-swiggy-soft text-swiggy-dark border-swiggy-border";
      case "Kitchen Preparing":
        return "bg-amber-50 text-amber-700 border-amber-200";
      case "Rider En Route":
        return "bg-blue-50 text-blue-700 border-blue-200";
      case "At Hostel Gate":
      case "Delivered":
        return "bg-swiggy-greenSoft text-swiggy-green border-emerald-200";
      case "Cancelled":
        return "bg-red-50 text-red-600 border-red-200";
      default:
        return "bg-gray-100 text-swiggy-slate border-gray-200";
    }
  }

  function formatOrderTime(isoStr) {
    if (!isoStr) return "";
    const d = new Date(isoStr);
    if (Number.isNaN(d.getTime())) return "";
    return d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  }

  async function loadStudentOrders() {
    const stu = state.session?.student;
    if (!stu) return;
    try {
      const data = await api(`/api/orders?student_name=${encodeURIComponent(stu.name)}`);
      state.orders = data.orders || [];
      renderOrdersBadge(data.active_count ?? 0);
      if (!$("orders-drawer").classList.contains("hidden")) {
        renderOrdersDrawer();
      }
    } catch (err) {
      toast(`Could not load orders: ${err.message}`, "error");
    }
  }

  function renderOrdersBadge(activeCount) {
    const badge = $("nav-orders-badge");
    const pill = $("orders-drawer-active-pill");
    if (activeCount > 0) {
      badge.textContent = String(activeCount);
      badge.classList.remove("hidden");
    } else {
      badge.classList.add("hidden");
    }
    if (pill) {
      pill.textContent = `${activeCount} active`;
    }
  }

  async function openOrdersDrawer() {
    $("orders-drawer").classList.remove("hidden");
    renderOrdersDrawer();
    await loadStudentOrders();
  }

  function closeOrdersDrawer() {
    state.pendingCancelOrderId = null;
    $("orders-drawer").classList.add("hidden");
  }

  function renderOrdersDrawer() {
    const container = $("orders-drawer-list");
    const activeCount = state.orders.filter(
      (o) => o.status !== "Cancelled" && o.status !== "Delivered"
    ).length;
    renderOrdersBadge(activeCount);

    if (!state.orders.length) {
      container.innerHTML = `
        <div class="bg-white rounded-2xl border border-dashed border-gray-200 p-10 text-center mt-4">
          <div class="w-12 h-12 mx-auto rounded-2xl bg-swiggy-soft text-swiggy-orange flex items-center justify-center mb-3">
            <svg class="w-6 h-6" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2">
              <path d="M6 2L3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4z" />
              <line x1="3" y1="6" x2="21" y2="6" />
              <path d="M16 10a4 4 0 0 1-8 0" />
            </svg>
          </div>
          <p class="font-display font-bold text-sm text-swiggy-ink">No orders placed yet</p>
          <p class="text-xs text-swiggy-muted mt-1">Join a hostel gate-drop slot and track your order live right here.</p>
        </div>
      `;
      return;
    }

    container.innerHTML = state.orders
      .map((order) => {
        const isCancelled = order.status === "Cancelled";
        const isDelivered = order.status === "Delivered";
        const isActive = !isCancelled && !isDelivered;
        const canCancel = order.status === "Batch Filling" || order.status === "Kitchen Preparing";
        const stepIdx = statusToStepIndex(order.status);
        const progressPct = isDelivered ? 100 : Math.max(0, (stepIdx / (TRACKER_STEPS.length - 1)) * 100);
        const isConfirmingCancel = state.pendingCancelOrderId === order.order_id;

        const itemsHtml = (order.items || [])
          .map(
            (it) =>
              `<div class="flex items-center justify-between text-xs text-swiggy-slate">
                <span class="truncate pr-2">${it.qty || 1}× ${esc(it.name)}</span>
                <span class="font-semibold text-swiggy-ink shrink-0">${inr((it.price_inr || 0) * (it.qty || 1))}</span>
              </div>`
          )
          .join("");

        const stepperHtml = !isCancelled
          ? `
            <div class="pt-2 pb-1">
              <div class="relative flex items-start justify-between">
                <div class="absolute top-2.5 left-4 right-4 h-0.5 bg-gray-200 rounded-full">
                  <div
                    class="h-full rounded-full transition-all duration-500 ${isDelivered ? "bg-swiggy-green" : "bg-swiggy-orange"}"
                    style="width: ${progressPct}%"
                  ></div>
                </div>
                ${TRACKER_STEPS.map((st, idx) => {
                  const done = isDelivered || idx < stepIdx;
                  const current = !isDelivered && idx === stepIdx;
                  const dotClass = done
                    ? "bg-swiggy-green border-swiggy-green text-white"
                    : current
                    ? "bg-swiggy-orange border-swiggy-orange text-white ring-4 ring-orange-100"
                    : "bg-white border-gray-300 text-transparent";
                  return `
                    <div class="relative z-10 flex flex-col items-center w-1/4 px-0.5">
                      <span class="w-5 h-5 rounded-full border-2 ${dotClass} flex items-center justify-center transition-all duration-300">
                        ${done ? `<svg class="w-3 h-3" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3"><polyline points="20 6 9 17 4 12"/></svg>` : current ? `<span class="w-1.5 h-1.5 rounded-full bg-white"></span>` : ""}
                      </span>
                      <span class="text-[9.5px] leading-tight text-center font-bold mt-1.5 ${done ? "text-swiggy-green" : current ? "text-swiggy-ink" : "text-swiggy-muted"}">
                        ${esc(st.label)}
                      </span>
                    </div>
                  `;
                }).join("")}
              </div>
            </div>
          `
          : "";

        let actionsHtml = "";
        if (isConfirmingCancel) {
          actionsHtml = `
            <div class="rounded-xl bg-red-50 border border-red-200 px-3 py-2.5 flex items-center justify-between gap-2">
              <span class="text-xs font-bold text-red-700">Cancel #${esc(order.order_id)}?</span>
              <div class="flex items-center gap-1.5 shrink-0">
                <button type="button" data-confirm-cancel="${esc(order.order_id)}" class="h-7 px-3 rounded-lg bg-red-600 hover:bg-red-700 text-white text-[11px] font-bold transition">
                  Yes, Cancel
                </button>
                <button type="button" data-abort-cancel="${esc(order.order_id)}" class="h-7 px-2.5 rounded-lg bg-white border border-gray-200 text-swiggy-slate text-[11px] font-bold hover:bg-gray-50 transition">
                  Keep
                </button>
              </div>
            </div>
          `;
        } else if (isActive || canCancel) {
          actionsHtml = `
            <div class="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-gray-100">
              ${
                isActive
                  ? `<button type="button" data-advance="${esc(order.order_id)}" class="h-8 px-3 rounded-lg bg-gray-100 hover:bg-swiggy-soft hover:text-swiggy-dark text-swiggy-slate text-[11px] font-bold transition">
                       Simulate Live Status →
                     </button>`
                  : `<span></span>`
              }
              ${
                canCancel
                  ? `<button type="button" data-ask-cancel="${esc(order.order_id)}" class="h-8 px-3 rounded-lg border border-red-200 bg-white hover:bg-red-50 text-red-600 text-[11px] font-bold transition">
                       Cancel Order
                     </button>`
                  : ""
              }
            </div>
          `;
        }

        return `
          <article class="bg-white rounded-2xl border border-gray-100 shadow-soft p-4 space-y-3 animate-fade-up">
            <div class="flex items-start justify-between gap-2">
              <div class="min-w-0">
                <div class="flex items-center flex-wrap gap-1.5">
                  <span class="font-display font-extrabold text-sm text-swiggy-ink">#${esc(order.order_id)}</span>
                  <span class="px-2 py-0.5 rounded-full text-[10px] font-bold border ${statusBadgeClasses(order.status)}">
                    ${esc(order.status)}
                  </span>
                </div>
                <p class="text-[11px] font-semibold text-swiggy-muted mt-0.5 truncate">
                  ${esc(order.window_label)} • ${esc(order.hostel)} • ${esc(formatOrderTime(order.created_at))}
                </p>
              </div>
              ${
                Number(order.savings_inr || 0) > 0 && !isCancelled
                  ? `<span class="px-2 py-0.5 rounded-full text-[10px] font-extrabold bg-swiggy-greenSoft text-swiggy-green border border-emerald-200 shrink-0">Saved ${inr(order.savings_inr)}</span>`
                  : ""
              }
            </div>

            ${stepperHtml}

            <div class="rounded-xl bg-gray-50 border border-gray-100 px-3 py-2.5 space-y-1">
              ${itemsHtml}
              <div class="flex items-center justify-between pt-1.5 mt-1 border-t border-gray-200/70 text-xs">
                <span class="font-bold text-swiggy-slate">Total Paid</span>
                <span class="font-display font-extrabold text-sm text-swiggy-ink">${inr(order.total_inr)}</span>
              </div>
            </div>

            ${actionsHtml}
          </article>
        `;
      })
      .join("");

    // Bind drawer actions
    container.querySelectorAll("[data-advance]").forEach((btn) => {
      btn.addEventListener("click", () => handleAdvanceOrder(btn.getAttribute("data-advance"), btn));
    });
    container.querySelectorAll("[data-ask-cancel]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.pendingCancelOrderId = btn.getAttribute("data-ask-cancel");
        renderOrdersDrawer();
      });
    });
    container.querySelectorAll("[data-abort-cancel]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.pendingCancelOrderId = null;
        renderOrdersDrawer();
      });
    });
    container.querySelectorAll("[data-confirm-cancel]").forEach((btn) => {
      btn.addEventListener("click", () => handleCancelOrder(btn.getAttribute("data-confirm-cancel"), btn));
    });
  }

  async function handleAdvanceOrder(orderId, btnEl) {
    btnEl.disabled = true;
    try {
      const data = await api(`/api/orders/${encodeURIComponent(orderId)}/advance`, { method: "POST" });
      const idx = state.orders.findIndex((o) => o.order_id === orderId);
      if (idx >= 0) state.orders[idx] = data.order;
      renderOrdersDrawer();
      toast(`#${orderId} updated: ${data.order.status}`, "info");
    } catch (err) {
      toast(err.message, "error");
      btnEl.disabled = false;
    }
  }

  async function handleCancelOrder(orderId, btnEl) {
    btnEl.disabled = true;
    btnEl.textContent = "Cancelling...";
    try {
      await api(`/api/orders/${encodeURIComponent(orderId)}/cancel`, { method: "POST" });
      state.pendingCancelOrderId = null;
      await Promise.all([
        loadStudentOrders(),
        state.session?.student ? loadCampusWindows(state.session.student.college_id) : Promise.resolve(),
      ]);
      toast("Order cancelled. Refund initiated.");
    } catch (err) {
      toast(err.message, "error");
      btnEl.disabled = false;
      btnEl.textContent = "Yes, Cancel";
    }
  }

  // ---------------------------------------------------------------------------
  // Editable Student Profile Modal
  // ---------------------------------------------------------------------------

  function openProfileModal() {
    const stu = state.session?.student;
    if (!stu) return;

    $("profile-modal-avatar").textContent = initials(stu.name);
    $("prof-name").value = stu.name || "";
    populateCollegeSelect($("prof-college"), stu.college_id);
    populateHostelSelect(stu.college_id, $("prof-hostel"), stu.hostel);
    $("prof-room").value = stu.room_no || "";
    $("prof-phone").value = stu.phone || "";
    $("profile-modal").classList.remove("hidden");
  }

  async function handleSaveProfile(e) {
    e.preventDefault();
    const stu = state.session?.student;
    if (!stu) return;

    const old_name = stu.name;
    const old_college = stu.college_id;
    const name = $("prof-name").value.trim();
    const college_id = $("prof-college").value;
    const hostel = $("prof-hostel").value;
    const room_no = $("prof-room").value.trim();
    const phone = $("prof-phone").value.trim();

    if (!name || !college_id || !hostel) {
      toast("Name, college, and hostel block are required.", "error");
      return;
    }

    const btn = $("save-profile-btn");
    btn.disabled = true;
    btn.textContent = "Saving...";
    try {
      const data = await api("/api/auth/student/profile", {
        method: "PUT",
        body: JSON.stringify({ old_name, name, college_id, hostel, room_no, phone }),
      });

      state.session.student = data.student;
      saveSession(state.session);

      const collegeChanged = old_college !== data.student.college_id;
      if (collegeChanged) {
        state.cart = {};
        state.selectedWindowId = null;
      }

      $("nav-student-name").textContent = data.student.name;
      $("nav-student-avatar").textContent = initials(data.student.name);
      $("nav-college-name").textContent = data.student.college_short || data.student.college_name;
      $("nav-hostel-name").textContent = data.student.hostel;
      $("windows-hostel-subtitle").textContent = `${data.student.college_short || data.student.college_name} • ${data.student.hostel}`;
      $("profile-modal").classList.add("hidden");

      const tasks = [loadStudentOrders(), loadCampusWindows(data.student.college_id)];
      if (collegeChanged) tasks.push(loadCatalog());
      await Promise.all(tasks);

      toast("Profile updated");
    } catch (err) {
      toast(`Could not update profile: ${err.message}`, "error");
    } finally {
      btn.disabled = false;
      btn.textContent = "Save Changes";
    }
  }

  // ---------------------------------------------------------------------------
  // Screen 3: Swiggy Ops Console
  // ---------------------------------------------------------------------------

  async function enterOpsConsole() {
    const mgr = state.session?.ops_manager;
    if (!mgr) return showScreen("login");

    $("ops-manager-label").textContent = `${mgr.ops_id} • ${mgr.region || "Campus Logistics"}`;
    $("ops-college-filter").value = state.opsCollegeFilter;
    showScreen("ops");
    await loadOpsOverview();
  }

  async function loadOpsOverview() {
    try {
      const data = await api("/api/ops/overview");
      state.opsData = data;
      renderOpsConsole();
    } catch (err) {
      toast(`Could not load Ops data: ${err.message}`, "error");
    }
  }

  function renderOpsConsole() {
    const data = state.opsData;
    if (!data) return;

    const filterId = state.opsCollegeFilter;
    let stats;
    let batches;
    let recentOrders;

    if (filterId === "all") {
      stats = data.summary;
      batches = data.active_batches || [];
      recentOrders = data.recent_orders || [];
      $("ops-scope-subtitle").textContent = `Live unit economics across all ${data.summary.total_colleges} partner campuses tonight.`;
    } else {
      const col = (data.colleges || []).find((c) => c.college_id === filterId);
      if (!col) return;
      batches = (data.active_batches || []).filter((b) => b.college_id === filterId);
      recentOrders = (data.recent_orders || []).filter((o) => o.college_id === filterId);
      stats = {
        total_active_batches: col.active_windows,
        unlocked_batches: col.unlocked_windows,
        total_orders: col.total_orders,
        solo_riders_needed: col.solo_riders_needed,
        batched_riders_used: col.batched_riders_used,
        riders_saved: col.riders_saved,
        last_mile_cost_reduction_pct: col.last_mile_cost_reduction_pct,
        rider_consolidation_ratio:
          col.batched_riders_used > 0
            ? Number((col.solo_riders_needed / col.batched_riders_used).toFixed(2))
            : 0,
        student_savings_inr: col.student_savings_inr,
        recovered_gmv_inr: col.recovered_gmv_inr,
      };
      $("ops-scope-subtitle").textContent = `Live batching & economics for ${col.name}.`;
    }

    // Sidebar stats
    $("ops-side-batches").textContent = String(stats.total_active_batches);
    $("ops-side-unlocked").textContent = String(stats.unlocked_batches);
    $("ops-side-orders").textContent = String(stats.total_orders);
    $("ops-side-ratio").textContent = `${Number(stats.rider_consolidation_ratio || 0).toFixed(2)}×`;

    // 4 KPI Cards
    const kpis = [
      {
        label: "Riders Saved Tonight",
        val: `${stats.riders_saved}`,
        sub: `${stats.batched_riders_used} rider${stats.batched_riders_used === 1 ? "" : "s"} vs ${stats.solo_riders_needed} solo`,
        badge: "bg-swiggy-soft text-swiggy-orange",
      },
      {
        label: "Last-Mile Cost Drop",
        val: `${Number(stats.last_mile_cost_reduction_pct || 0).toFixed(1)}%`,
        sub: `${Number(stats.rider_consolidation_ratio || 0).toFixed(2)} orders per rider`,
        badge: "bg-swiggy-greenSoft text-swiggy-green",
      },
      {
        label: "Student Fees Saved",
        val: inr(stats.student_savings_inr),
        sub: `${stats.unlocked_batches} unlocked drop${stats.unlocked_batches === 1 ? "" : "s"}`,
        badge: "bg-blue-50 text-blue-700",
      },
      {
        label: "Recovered Offline GMV",
        val: inr(stats.recovered_gmv_inr),
        sub: `${stats.total_orders} hostel orders tonight`,
        badge: "bg-purple-50 text-purple-700",
      },
    ];

    $("ops-kpi-cards").innerHTML = kpis
      .map(
        (k) => `
        <div class="bg-white rounded-2xl shadow-soft border border-gray-100 p-5 flex flex-col justify-between gap-2.5">
          <div class="flex items-center justify-between gap-2">
            <span class="text-xs font-bold text-swiggy-slate">${esc(k.label)}</span>
            <span class="w-2.5 h-2.5 rounded-full ${k.badge}"></span>
          </div>
          <div>
            <p class="font-display font-extrabold text-3xl text-swiggy-ink leading-tight">${esc(k.val)}</p>
            <p class="text-[11px] font-medium text-swiggy-muted mt-1">${esc(k.sub)}</p>
          </div>
        </div>
      `
      )
      .join("");

    // Unit Economics Visual
    const soloCost = stats.solo_riders_needed * SOLO_FEE_INR;
    const flockCost = stats.batched_riders_used * SOLO_FEE_INR;
    const netSaved = Math.max(0, soloCost - flockCost);
    const flockPct = soloCost > 0 ? Math.max(18, Math.round((flockCost / soloCost) * 100)) : 20;

    $("ops-cost-drop-badge").textContent = `${Number(stats.last_mile_cost_reduction_pct || 0).toFixed(1)}% lower cost`;
    $("ops-solo-cost-label").textContent = `${inr(soloCost)} (${stats.solo_riders_needed} riders)`;
    $("ops-flock-cost-label").textContent = `${inr(flockCost)} (${stats.batched_riders_used} riders)`;
    $("ops-flock-bar-fill").style.width = `${flockPct}%`;
    $("ops-flock-bar-tag").textContent = `${Math.round((flockCost / Math.max(1, soloCost)) * 100)}%`;
    $("ops-net-savings-tag").textContent = `Save ${inr(netSaved)}`;

    // Live Batch Dispatch Table
    $("ops-dispatch-tbody").innerHTML = batches
      .map((b) => {
        const unlocked = b.free_delivery_unlocked;
        const ratio =
          b.batched_riders_used > 0
            ? (b.solo_riders_needed / b.batched_riders_used).toFixed(1)
            : "0.0";
        const statusPill = unlocked
          ? `<span class="inline-flex items-center px-2.5 py-1 rounded-full text-[11px] font-bold bg-swiggy-greenSoft text-swiggy-green border border-emerald-200 whitespace-nowrap">${b.student_count}/${b.min_students} Ready for 1-Rider Dispatch</span>`
          : `<span class="inline-flex items-center px-2.5 py-1 rounded-full text-[11px] font-bold bg-swiggy-soft text-swiggy-dark border border-swiggy-border whitespace-nowrap">${b.student_count}/${b.min_students} Filling</span>`;

        return `
          <tr class="hover:bg-gray-50/70 transition">
            <td class="px-5 py-3.5">
              <p class="font-bold text-swiggy-ink text-sm">${esc(b.college_short)} — ${esc(b.title)}</p>
              <p class="text-[11px] text-swiggy-muted truncate max-w-[260px]">${esc((b.active_restaurants || []).join(", "))}</p>
            </td>
            <td class="px-5 py-3.5 text-xs font-semibold text-swiggy-slate whitespace-nowrap">${b.closes_in_mins} mins</td>
            <td class="px-5 py-3.5">${statusPill}</td>
            <td class="px-5 py-3.5 text-right font-display font-bold text-swiggy-ink whitespace-nowrap">${inr(b.recovered_gmv_inr)}</td>
            <td class="px-5 py-3.5 text-right font-bold text-swiggy-slate whitespace-nowrap">${ratio}×</td>
          </tr>
        `;
      })
      .join("");

    // Recent Orders
    $("ops-recent-orders").innerHTML = recentOrders
      .slice(0, 8)
      .map(
        (o) => `
        <div class="px-6 py-3 flex items-center justify-between gap-3">
          <div class="min-w-0">
            <p class="text-sm font-bold text-swiggy-ink truncate">
              ${esc(o.student_name)}
              <span class="text-xs font-normal text-swiggy-muted">• ${esc(o.college_name)} (${esc(o.hostel)})</span>
            </p>
            <p class="text-xs text-swiggy-slate truncate">${esc(o.item_summary)} — ${esc(o.window_title)}</p>
          </div>
          <div class="text-right shrink-0">
            <p class="font-display font-bold text-sm text-swiggy-ink">${inr(o.total_inr)}</p>
            <p class="text-[10px] font-bold ${o.delivery_fee_inr === 0 ? "text-swiggy-green" : "text-swiggy-muted"}">
              ${o.delivery_fee_inr === 0 ? "₹0 delivery" : `+${inr(o.delivery_fee_inr)} fee`}
            </p>
          </div>
        </div>
      `
      )
      .join("");
  }

  // ---------------------------------------------------------------------------
  // Event Binding & Boot
  // ---------------------------------------------------------------------------

  function bindEvents() {
    // Login tabs & forms
    $("login-tab-student").addEventListener("click", () => switchLoginTab("student"));
    $("login-tab-ops").addEventListener("click", () => switchLoginTab("ops"));
    $("stu-college").addEventListener("change", () =>
      populateHostelSelect($("stu-college").value, $("stu-hostel"))
    );
    $("student-login-form").addEventListener("submit", handleStudentLogin);
    $("ops-login-form").addEventListener("submit", handleOpsLogin);

    // Logout buttons
    const doLogout = () => {
      clearSession();
      showScreen("login");
      switchLoginTab("student");
    };
    $("stu-logout-btn").addEventListener("click", doLogout);
    $("ops-logout-btn").addEventListener("click", doLogout);

    // Student search (instant 0ms local filtering, zero network requests)
    const onSearchInput = (value) => {
      state.searchQuery = value;
      if ($("dish-search-input").value !== value) $("dish-search-input").value = value;
      if ($("dish-search-mobile").value !== value) $("dish-search-mobile").value = value;
      applyLocalFilters();
    };
    $("dish-search-input").addEventListener("input", (e) => onSearchInput(e.target.value));
    $("dish-search-mobile").addEventListener("input", (e) => onSearchInput(e.target.value));

    // Category & dietary filter pills (instant 0ms local filtering, zero network requests)
    document.querySelectorAll(".cat-pill").forEach((pill) => {
      pill.addEventListener("click", () => {
        state.filterCategory = pill.getAttribute("data-filter");
        updateFilterPillStyles();
        applyLocalFilters();
      });
    });
    $("pill-veg").addEventListener("click", () => {
      state.vegOnly = !state.vegOnly;
      updateFilterPillStyles();
      applyLocalFilters();
    });
    $("pill-under150").addEventListener("click", () => {
      state.under150 = !state.under150;
      updateFilterPillStyles();
      applyLocalFilters();
    });

    // Cart & checkout modals
    $("open-cart-btn").addEventListener("click", openCartModal);
    $("close-cart-btn").addEventListener("click", () => $("cart-modal").classList.add("hidden"));
    $("cart-modal").addEventListener("click", (e) => {
      if (e.target === $("cart-modal")) $("cart-modal").classList.add("hidden");
    });
    $("place-order-btn").addEventListener("click", submitFlockOrder);

    $("close-confirm-btn").addEventListener("click", () => $("confirm-modal").classList.add("hidden"));
    $("confirm-track-btn").addEventListener("click", () => {
      $("confirm-modal").classList.add("hidden");
      openOrdersDrawer();
    });
    $("confirm-modal").addEventListener("click", (e) => {
      if (e.target === $("confirm-modal")) $("confirm-modal").classList.add("hidden");
    });

    // My Orders drawer
    $("open-orders-btn").addEventListener("click", openOrdersDrawer);
    $("close-orders-btn").addEventListener("click", closeOrdersDrawer);
    $("orders-drawer").addEventListener("click", (e) => {
      if (e.target === $("orders-drawer")) closeOrdersDrawer();
    });

    // Editable Profile modal
    $("open-profile-btn").addEventListener("click", openProfileModal);
    $("close-profile-btn").addEventListener("click", () => $("profile-modal").classList.add("hidden"));
    $("prof-college").addEventListener("change", () =>
      populateHostelSelect($("prof-college").value, $("prof-hostel"))
    );
    $("prof-name").addEventListener("input", (e) => {
      $("profile-modal-avatar").textContent = initials(e.target.value || "S");
    });
    $("profile-form").addEventListener("submit", handleSaveProfile);
    $("profile-modal").addEventListener("click", (e) => {
      if (e.target === $("profile-modal")) $("profile-modal").classList.add("hidden");
    });

    // Hostelmates & location switch modals
    $("show-hostelmates-btn").addEventListener("click", openHostelmatesModal);
    $("close-mates-btn").addEventListener("click", () => $("mates-modal").classList.add("hidden"));
    $("mates-modal").addEventListener("click", (e) => {
      if (e.target === $("mates-modal")) $("mates-modal").classList.add("hidden");
    });

    $("open-location-modal").addEventListener("click", openLocationModal);
    $("loc-college").addEventListener("change", () =>
      populateHostelSelect($("loc-college").value, $("loc-hostel"))
    );
    $("close-location-btn").addEventListener("click", () => $("location-modal").classList.add("hidden"));
    $("save-location-btn").addEventListener("click", saveLocationChange);
    $("location-modal").addEventListener("click", (e) => {
      if (e.target === $("location-modal")) $("location-modal").classList.add("hidden");
    });

    // Ops console controls
    $("ops-college-filter").addEventListener("change", (e) => {
      state.opsCollegeFilter = e.target.value;
      renderOpsConsole();
    });
    $("ops-refresh-btn").addEventListener("click", loadOpsOverview);
  }

  async function init() {
    bindEvents();
    await loadColleges();

    const saved = loadSavedSession();
    if (saved && saved.role === "student" && saved.student) {
      state.session = saved;
      await enterStudentApp();
    } else if (saved && saved.role === "ops" && saved.ops_manager) {
      state.session = saved;
      await enterOpsConsole();
    } else {
      showScreen("login");
    }
  }

  init();
})();
