/* GCC FIND GOODS — Complete SPA Application */
window.App = {
  state: {
    user: null,
    categories: [],
    locations: [],
    settings: {},
    announcements: [],
    pages: {},
    theme: localStorage.getItem("bd_theme") || "light",
    wizard: { step: 1, images: [], data: { show_phone: true, show_email: false, show_whatsapp: true, location: "manama" } },
  },

  startConversation(listingId) {
    if (!this.state.user) return this.go("#login");
    this.go(`#messages?listing=${listingId}`);
  },

  async viewMessages(root, listingId) {
    if (!this.state.user) return this.go("#login");

    root.innerHTML = `
      <div class="container section">
        <h1 style="margin:0 0 18px;font-size:24px">${I18N.t("messages")}</h1>
        <div class="message-layout">
          <aside class="message-conversations">
            <div id="conversation-list"></div>
          </aside>
          <section class="message-thread" id="message-thread">
            <div class="empty-state"><h3>${I18N.t("select_conversation")}</h3></div>
          </section>
        </div>
      </div>`;

    try {
      let selectedId = null;
      if (listingId) {
        const started = await API.post("/api/messages/conversations", { listing_id: Number(listingId) });
        selectedId = started.conversation_id;
      }
      const res = await API.get("/api/messages/conversations");
      const list = document.getElementById("conversation-list");
      if (!res.conversations.length) {
        list.innerHTML = `<div class="empty-state"><h3>${I18N.t("no_conversations")}</h3></div>`;
      } else {
        list.innerHTML = res.conversations.map((c) => `
          <button type="button" class="conversation-item ${c.id === selectedId ? "active" : ""}" onclick="App.loadConversation(${c.id})">
            <strong>${UI.esc(c.other_user_name)}</strong>
            <span>${UI.esc(c.listing_title)}</span>
            <small>${UI.esc(c.last_message || I18N.t("no_messages"))}</small>
          </button>`).join("");
      }
      if (selectedId) await this.loadConversation(selectedId);
      else if (res.conversations.length) await this.loadConversation(res.conversations[0].id);
    } catch (e) {
      UI.toast(e.message);
    }
  },

  async loadConversation(conversationId) {
    const thread = document.getElementById("message-thread");
    if (!thread) return;
    try {
      const res = await API.get(`/api/messages/conversations/${conversationId}`);
      document.querySelectorAll(".conversation-item").forEach((item) => item.classList.remove("active"));
      const active = [...document.querySelectorAll(".conversation-item")].find((item) => item.onclick && item.onclick.toString().includes(`loadConversation(${conversationId})`));
      if (active) active.classList.add("active");

      thread.innerHTML = `
        <div class="message-thread-header">
          <strong>${UI.esc(res.listing.title)}</strong>
        </div>
        <div class="message-history" id="message-history">
          ${res.messages.length ? res.messages.map((m) => `
            <div class="message-bubble ${m.sender_id === this.state.user.id ? "message-self" : "message-other"}">
              <div>${UI.esc(m.body)}</div>
              <small>${UI.formatDate(m.created_at)}</small>
            </div>`).join("") : `<div class="empty-state"><h3>${I18N.t("no_messages")}</h3></div>`}
        </div>
        <form class="message-compose" id="message-form">
          <input class="form-control" id="message-body" placeholder="${UI.esc(I18N.t("type_message"))}" maxlength="2000" required />
          <button type="submit" class="btn btn-dark">${I18N.t("send")}</button>
        </form>`;

      document.getElementById("message-form").onsubmit = async (e) => {
        e.preventDefault();
        const input = document.getElementById("message-body");
        try {
          await API.post(`/api/messages/conversations/${conversationId}/messages`, { body: input.value });
          input.value = "";
          await this.loadConversation(conversationId);
        } catch (err) {
          UI.toast(err.message);
        }
      };
      const history = document.getElementById("message-history");
      history.scrollTop = history.scrollHeight;
    } catch (e) {
      UI.toast(e.message);
    }
  },

  async init() {
    this.applyTheme(this.state.theme);
    try {
      const [boot, cats] = await Promise.all([
        API.get("/api/site/bootstrap"),
        API.get("/api/categories"),
      ]);
      this.state.settings = boot.settings || {};
      this.state.announcements = boot.announcements || [];
      this.state.pages = boot.pages || {};
      this.state.locations = boot.locations || [];
      this.state.categories = cats.categories || [];
      if (this.state.settings.accent_color) {
        document.documentElement.style.setProperty("--accent", this.state.settings.accent_color);
      }
    } catch (e) {
      console.error("Bootstrap error:", e);
    }

    if (API.getToken()) {
      try {
        const me = await API.get("/api/auth/me");
        this.state.user = me.user;
      } catch (e) {
        API.setToken("");
      }
    }

    window.addEventListener("hashchange", () => this.route());
    this.renderChrome();
    this.route();
  },

  applyTheme(theme) {
    this.state.theme = theme;
    localStorage.setItem("bd_theme", theme);
    document.documentElement.setAttribute("data-theme", theme);
  },

  toggleTheme() {
    this.applyTheme(this.state.theme === "dark" ? "light" : "dark");
    this.renderChrome();
  },

  toggleLang() {
    I18N.setLang(I18N.lang === "en" ? "ar" : "en");
    this.renderChrome();
    this.route();
  },

  go(hash) {
    window.location.hash = hash;
  },

  async saveSearch() {
    if (!this.state.user) return this.go("#login");
    const queryString = window.location.hash.split("?")[1] || "";
    const params = new URLSearchParams(queryString);
    const q = params.get("q") || "";
    const category = params.get("category") || "";
    const payload = {
      name: q || category || I18N.t("saved_search"),
      query: q,
      category,
      subcategory: params.get("subcategory") || "",
      location: params.get("location") || "",
      condition: params.get("condition") || "",
      min_price: params.get("min_price") ? Number(params.get("min_price")) : null,
      max_price: params.get("max_price") ? Number(params.get("max_price")) : null,
      sort: params.get("sort") || "newest",
      alert_enabled: true,
    };
    try {
      await API.post("/api/searches", payload);
      UI.toast(I18N.t("search_saved"));
    } catch (e) {
      UI.toast(e.message);
    }
  },

  async runSavedSearch(searchId) {
    try {
      const res = await API.get("/api/searches");
      const search = res.searches.find((s) => s.id === searchId);
      if (!search) throw new Error(I18N.t("saved_search_not_found"));
      const params = new URLSearchParams();
      ["query", "category", "subcategory", "location", "condition", "sort"].forEach((key) => {
        const value = key === "query" ? search.query : search[key];
        if (value) params.set(key === "query" ? "q" : key, value);
      });
      if (search.min_price !== null) params.set("min_price", search.min_price);
      if (search.max_price !== null) params.set("max_price", search.max_price);
      this.go(`#search?${params.toString()}`);
    } catch (e) {
      UI.toast(e.message);
    }
  },

  async toggleSavedSearchAlert(searchId, enabled) {
    try {
      await API.post(`/api/searches/${searchId}/alerts`, { alert_enabled: enabled });
      UI.toast(enabled ? I18N.t("alerts_enabled") : I18N.t("alerts_disabled"));
      this.viewDashboard(document.getElementById("app-root"), "saved-searches");
    } catch (e) {
      UI.toast(e.message);
    }
  },

  async deleteSavedSearch(searchId) {
    try {
      await API.del(`/api/searches/${searchId}`);
      UI.toast(I18N.t("search_deleted"));
      this.viewDashboard(document.getElementById("app-root"), "saved-searches");
    } catch (e) {
      UI.toast(e.message);
    }
  },

  async toggleFavorite(button, listingId) {
    if (!this.state.user) return this.go("#login");

    const isCardToggle = button.classList.contains("favorite-toggle");
    button.disabled = true;
    try {
      const r = await API.post(`/api/listings/${listingId}/favorite`);
      const favorited = Boolean(r.favorited);
      button.classList.toggle("is-favorited", favorited);
      button.setAttribute("aria-pressed", String(favorited));

      if (isCardToggle) {
        const label = favorited ? I18N.t("saved_favorite") : I18N.t("save_favorite");
        button.setAttribute("aria-label", label);
        button.title = label;
      } else {
        button.textContent = favorited ? I18N.t("saved_favorite") : I18N.t("save_favorite");
      }

      UI.toast(favorited ? I18N.t("favorite_saved") : I18N.t("favorite_removed"));

      if (!favorited && button.closest("#dash-content")) {
        const card = button.closest(".listing-card");
        const grid = card ? card.parentElement : null;
        if (card) card.remove();
        if (grid && !grid.querySelector(".listing-card")) {
          grid.outerHTML = `<div class="empty-state"><h3>${UI.esc(I18N.t("no_favorites"))}</h3></div>`;
        }
      }
    } catch (e) {
      UI.toast(e.message || I18N.t("favorite_error"));
    } finally {
      button.disabled = false;
    }
  },

  renderChrome() {
    const u = this.state.user;
    const isAdmin = u && (u.role === "admin" || u.role === "super_admin");
    const siteName = I18N.lang === "ar" ? (this.state.settings.site_name_ar || I18N.t("brand")) : (this.state.settings.site_name || I18N.t("brand"));
    const logoUrl = this.state.settings.logo_url || "/static/favicon.svg";

    // Announcements
    const annEl = document.getElementById("announcement-bar");
    if (this.state.announcements.length) {
      const a = this.state.announcements[0];
      annEl.innerHTML = `<div class="announcement-banner"><strong>${UI.esc(I18N.lang === "ar" ? a.title_ar : a.title_en)}</strong> — ${UI.esc(I18N.lang === "ar" ? a.body_ar : a.body_en)}</div>`;
    } else {
      annEl.innerHTML = "";
    }

    // Top Nav
    document.getElementById("top-nav").innerHTML = `
      <div class="navbar-inner">
        <a href="#home" class="brand">
          <img src="${UI.esc(logoUrl)}" alt="${UI.esc(siteName)}" />
          <span>${UI.esc(siteName)}</span>
        </a>
        <div class="nav-links">
          <a href="#home">${I18N.t("nav_home")}</a>
          <a href="#categories">${I18N.t("nav_categories")}</a>
          <a href="#search">${I18N.t("nav_latest")}</a>
        </div>
        <div class="nav-actions">
          <button class="btn-icon nav-lang-btn" onclick="App.toggleLang()" title="Language">${I18N.lang === "en" ? "العربية" : "EN"}</button>
          <button class="btn-icon" onclick="App.toggleTheme()" title="Theme">${this.state.theme === "dark" ? "☀" : "☾"}</button>
          <a href="#post" class="btn btn-primary btn-sm nav-post-link">
            <span class="nav-post-desktop">${I18N.t("nav_post")}</span>
            <span class="nav-post-mobile">${I18N.t("mob_sell")}</span>
          </a>
          ${u ? `
            <a href="#messages" class="btn btn-outline btn-sm">${I18N.t("messages")}</a>
            <a href="#dashboard" class="btn btn-outline btn-sm">${I18N.t("nav_dashboard")}</a>
            ${isAdmin ? `<a href="#admin" class="btn btn-dark btn-sm">${I18N.t("nav_admin")}</a>` : ""}
            <button class="btn btn-ghost btn-sm" onclick="App.logout()">${I18N.t("nav_logout")}</button>
          ` : `
            <a href="#login" class="btn btn-ghost btn-sm">${I18N.t("nav_login")}</a>
            <a href="#register" class="btn btn-outline btn-sm">${I18N.t("nav_register")}</a>
          `}
        </div>
      </div>`;

    // Footer
    document.getElementById("site-footer").innerHTML = `
      <div class="container">
        <div class="footer-grid">
          <div>
            <div class="brand" style="margin-bottom:10px">
              <img src="${UI.esc(logoUrl)}" alt="${UI.esc(siteName)}" />
              <span>${UI.esc(siteName)}</span>
            </div>
            <p style="font-size:13px;color:var(--text-muted);max-width:280px">${I18N.t("footer_tagline")}</p>
          </div>
          <div>
            <h4>Platform</h4>
            <ul>
              <li><a href="#page/about">${I18N.t("footer_about")}</a></li>
              <li><a href="#page/contact">${I18N.t("footer_contact")}</a></li>
              <li><a href="#categories">${I18N.t("nav_categories")}</a></li>
              <li><a href="#admin-login">${I18N.t("nav_admin")}</a></li>
            </ul>
          </div>
          <div>
            <h4>Trust & Safety</h4>
            <ul>
              <li><a href="#page/terms">${I18N.t("footer_terms")}</a></li>
              <li><a href="#page/privacy">${I18N.t("footer_privacy")}</a></li>
              <li><a href="#page/guidelines">${I18N.t("footer_guidelines")}</a></li>
              <li><a href="#page/safety">${I18N.t("footer_safety")}</a></li>
            </ul>
          </div>
          <div>
            <h4>Bahrain</h4>
            <ul>
              <li><a href="#search?location=manama">Manama</a></li>
              <li><a href="#search?location=muharraq">Muharraq</a></li>
              <li><a href="#search?location=riffa">Riffa</a></li>
              <li><a href="#search?location=seef">Seef & Juffair</a></li>
            </ul>
          </div>
        </div>
        <div class="footer-bottom">
          <span>© ${new Date().getFullYear()} ${UI.esc(siteName)} — Kingdom of Bahrain</span>
          <span>100% Free Classifieds · Direct Buyer & Seller Contact</span>
        </div>
      </div>`;

    // Mobile Bottom Nav
    document.getElementById("mobile-bottom-nav").innerHTML = `
      <a href="#home">${UI.icon("home")}<span>${I18N.t("mob_home")}</span></a>
      <a href="#categories">${UI.icon("grid")}<span>${I18N.t("mob_cats")}</span></a>
      <a href="#search">${UI.icon("search")}<span>${I18N.t("mob_search")}</span></a>
      <a href="#post" style="color:var(--accent);font-weight:600">+<span>${I18N.t("mob_sell")}</span></a>
      <a href="${u ? "#dashboard" : "#login"}">${UI.icon("users")}<span>${I18N.t("mob_account")}</span></a>`;
  },

  logout() {
    API.setToken("");
    this.state.user = null;
    this.renderChrome();
    this.go("#home");
    UI.toast("Signed out.");
  },

  async route() {
    const raw = (window.location.hash || "#home").slice(1);
    const [path, queryStr] = raw.split("?");
    const params = new URLSearchParams(queryStr || "");
    const parts = path.split("/");
    const root = document.getElementById("app-root");

    if (path === "home" || path === "") return this.viewHome(root);
    if (path === "categories") return this.viewCategories(root);
    if (path === "search") return this.viewSearch(root, params);
    if (parts[0] === "listing" && parts[1]) return this.viewListingDetail(root, parts[1]);
    if (parts[0] === "seller" && parts[1]) return this.viewSellerProfile(root, parts[1]);
    if (path === "messages") return this.viewMessages(root, params.get("listing"));
    if (path === "post") return this.viewPostWizard(root);
    if (parts[0] === "edit" && parts[1]) return this.viewEditListing(root, parts[1]);
    if (path === "login") return this.viewAuth(root, "login");
    if (path === "register") return this.viewAuth(root, "register");
    if (path === "forgot-password") return this.viewForgotPassword(root);
    if (path === "reset-password") return this.viewResetPassword(root, params.get("token"));
    if (path === "admin-login") return this.viewAuth(root, "admin");
    if (path === "dashboard") return this.viewDashboard(root, params.get("tab") || "overview");
    if (path === "admin") return this.viewAdmin(root, params.get("tab") || "overview");
    if (parts[0] === "page" && parts[1]) return this.viewStaticPage(root, parts[1]);
    if (path === "verify-email") return this.handleVerifyEmail(root, params.get("token"));
    return this.viewHome(root);
  },

  async handleVerifyEmail(root, token) {
    try {
      await API.post(`/api/auth/verify-email?token=${encodeURIComponent(token || "")}`);
      if (this.state.user) this.state.user.email_verified = true;
      root.innerHTML = `<div class="container section"><div class="card" style="max-width:480px;margin:0 auto;text-align:center"><h2>Email Verified</h2><p>Your email is now verified.</p><a href="#dashboard" class="btn btn-primary">Go to Dashboard</a></div></div>`;
    } catch (e) {
      root.innerHTML = `<div class="container section"><div class="card" style="max-width:480px;margin:0 auto;text-align:center"><h2>Verification Failed</h2><p>${UI.esc(e.message)}</p></div></div>`;
    }
  },

  async viewHome(root) {
    const heroTitle = I18N.lang === "ar" ? (this.state.settings.hero_title_ar || I18N.t("hero_title")) : (this.state.settings.hero_title_en || I18N.t("hero_title"));
    const heroSub = I18N.lang === "ar" ? (this.state.settings.hero_subtitle_ar || I18N.t("hero_sub")) : (this.state.settings.hero_subtitle_en || I18N.t("hero_sub"));

    root.innerHTML = `
      <section class="hero">
        <div class="hero-inner">
          <h1>${UI.esc(heroTitle)}</h1>
          <p>${UI.esc(heroSub)}</p>
          <form class="hero-search" id="hero-search-form">
            <input type="text" id="hero-q" placeholder="${I18N.t("search_placeholder")}" autocomplete="off" />
            <select id="hero-loc">
              <option value="">${I18N.t("all_bahrain")}</option>
              ${this.state.locations.map((l) => `<option value="${l.slug}">${UI.esc(I18N.lang === "ar" ? l.ar : l.en)}</option>`).join("")}
            </select>
            <button type="submit" class="btn btn-dark">${I18N.t("search_btn")}</button>
            <div id="hero-suggestions" class="suggestions-dropdown" style="display:none"></div>
          </form>
          <div class="hero-cta-row">
            <a href="#post" class="btn btn-primary">${I18N.t("post_free_ad")}</a>
            <a href="#search" class="btn btn-outline">${I18N.t("nav_latest")}</a>
          </div>
        </div>
      </section>

      <section class="section">
        <div class="container">
          <div class="section-header">
            <h2 class="section-title">${I18N.t("popular_categories")}</h2>
            <a href="#categories" class="section-link">${I18N.t("view_all")}</a>
          </div>
          <div class="category-grid">
            ${this.state.categories.map((c) => `
              <div class="category-card" onclick="App.go('#search?category=${c.slug}')">
                <div class="category-icon">${UI.icon(c.icon)}</div>
                <div class="category-name">${UI.esc(I18N.lang === "ar" ? c.name_ar : c.name_en)}</div>
                <div class="category-count">${c.listings_count} ${I18N.t("ads_count")}</div>
              </div>
            `).join("")}
          </div>
        </div>
      </section>

      <section class="section section-subtle" id="featured-section" style="display:none">
        <div class="container">
          <div class="section-header">
            <h2 class="section-title">${I18N.t("featured_ads")}</h2>
            <a href="#search?featured=true" class="section-link">${I18N.t("view_all")}</a>
          </div>
          <div id="featured-grid" class="listings-grid"></div>
        </div>
      </section>

      <section class="section">
        <div class="container">
          <div class="section-header">
            <h2 class="section-title">${I18N.t("latest_ads")}</h2>
            <a href="#search" class="section-link">${I18N.t("view_all")}</a>
          </div>
          <div id="latest-grid" class="listings-grid"></div>
        </div>
      </section>

      <section class="section section-subtle" id="popular-searches-section" style="display:none">
        <div class="container">
          <h2 class="section-title" style="margin-bottom:14px">${I18N.t("popular_searches")}</h2>
          <div id="popular-chips" class="chips-row"></div>
        </div>
      </section>
    `;

    // Search form + live suggestions
    const form = document.getElementById("hero-search-form");
    const qInput = document.getElementById("hero-q");
    const sugBox = document.getElementById("hero-suggestions");

    form.onsubmit = (e) => {
      e.preventDefault();
      const q = encodeURIComponent(qInput.value.trim());
      const loc = encodeURIComponent(document.getElementById("hero-loc").value);
      this.go(`#search?q=${q}&location=${loc}`);
    };

    let sugTimer;
    qInput.oninput = () => {
      clearTimeout(sugTimer);
      const val = qInput.value.trim();
      if (!val) { sugBox.style.display = "none"; return; }
      sugTimer = setTimeout(async () => {
        try {
          const res = await API.get(`/api/listings/suggestions?q=${encodeURIComponent(val)}`);
          const items = [
            ...res.categories.map((c) => `<div class="suggestion-item" onclick="App.go('#search?category=${c.slug}')"><span>${UI.esc(I18N.lang === "ar" ? c.name_ar : c.name_en)}</span><span class="badge">${I18N.t("category")}</span></div>`),
            ...res.titles.map((t) => `<div class="suggestion-item" onclick="App.go('#search?q=${encodeURIComponent(t)}')"><span>${UI.esc(t)}</span></div>`),
          ];
          if (items.length) {
            sugBox.innerHTML = items.join("");
            sugBox.style.display = "block";
          } else {
            sugBox.style.display = "none";
          }
        } catch (e) {}
      }, 200);
    };

    // Load real featured, latest, and popular searches
    try {
      const [feat, latest, pop] = await Promise.all([
        API.get("/api/listings?featured=true&limit=4"),
        API.get("/api/listings?limit=12"),
        API.get("/api/listings/popular-searches"),
      ]);
      if (feat.listings.length) {
        document.getElementById("featured-section").style.display = "block";
        document.getElementById("featured-grid").innerHTML = feat.listings.map((i) => UI.listingCard(i, this.state.locations)).join("");
      }
      const latestGrid = document.getElementById("latest-grid");
      if (latest.listings.length) {
        latestGrid.className = "listings-grid";
        latestGrid.innerHTML = latest.listings.map((i) => UI.listingCard(i, this.state.locations)).join("");
      } else {
        latestGrid.className = "";
        latestGrid.innerHTML = `
          <div class="empty-state">
            <h3>${I18N.t("no_listings_title")}</h3>
            <p>${I18N.t("no_listings_desc")}</p>
            <a href="#post" class="btn btn-primary">${I18N.t("post_free_ad")}</a>
          </div>`;
      }
      if (pop.keywords && pop.keywords.length) {
        document.getElementById("popular-searches-section").style.display = "block";
        document.getElementById("popular-chips").innerHTML = pop.keywords.map((k) => `<button class="chip" onclick="App.go('#search?q=${encodeURIComponent(k.keyword)}')">${UI.esc(k.keyword)}</button>`).join("");
      }
    } catch (e) {}
  },

  viewCategories(root) {
    root.innerHTML = `
      <div class="container section">
        <h1 style="margin:0 0 24px;font-size:28px">${I18N.t("popular_categories")}</h1>
        <div class="listings-grid">
          ${this.state.categories.map((c) => `
            <div class="card">
              <div style="display:flex;align-items:center;gap:12px;margin-bottom:12px">
                <div class="category-icon">${UI.icon(c.icon)}</div>
                <div>
                  <a href="#search?category=${c.slug}" style="font-weight:600;font-size:16px">${UI.esc(I18N.lang === "ar" ? c.name_ar : c.name_en)}</a>
                  <div style="font-size:12px;color:var(--text-muted)">${c.listings_count} ${I18N.t("ads_count")}</div>
                </div>
              </div>
              <div class="chips-row">
                ${(c.subcategories || []).map((s) => `<a href="#search?category=${c.slug}&subcategory=${s.slug}" class="chip">${UI.esc(I18N.lang === "ar" ? s.name_ar : s.name_en)}</a>`).join("")}
              </div>
            </div>
          `).join("")}
        </div>
      </div>`;
  },

  async viewSearch(root, params) {
    const q = params.get("q") || "";
    const category = params.get("category") || "";
    const subcategory = params.get("subcategory") || "";
    const location = params.get("location") || "";
    const condition = params.get("condition") || "";
    const nearLocation = params.get("near") || "";
    const radiusKm = params.get("radius") || "10";
    const minPrice = params.get("min_price") || "";
    const maxPrice = params.get("max_price") || "";
    const sort = params.get("sort") || "newest";
    const featured = params.get("featured") || "";
    let viewMode = localStorage.getItem("bd_view") || "grid";

    root.innerHTML = `
      <div class="container">
        <div class="search-layout">
          <aside class="filter-sidebar card">
            <h3 style="margin:0 0 16px;font-size:16px">${I18N.t("filters")}</h3>
            <form id="filter-form">
              <div class="form-group">
                <label class="form-label">${I18N.t("search_btn")}</label>
                <input class="form-control" id="f-q" value="${UI.esc(q)}" placeholder="${I18N.t("search_placeholder")}" />
              </div>
              <div class="form-group">
                <label class="form-label">${I18N.t("category")}</label>
                <select class="form-control" id="f-cat" onchange="App.updateSearchSubcategories()">
                  <option value="">${I18N.t("all_categories")}</option>
                  ${this.state.categories.map((c) => `<option value="${c.slug}" ${c.slug === category ? "selected" : ""}>${UI.esc(I18N.lang === "ar" ? c.name_ar : c.name_en)}</option>`).join("")}
                </select>
              </div>
              <div class="form-group">
                <label class="form-label">${I18N.t("subcategory")}</label>
                <select class="form-control" id="f-subcat">
                  <option value="">${I18N.t("subcategory")}</option>
                  ${((this.state.categories.find((c) => c.slug === category) || {}).subcategories || []).map((s) => `<option value="${s.slug}" ${s.slug === subcategory ? "selected" : ""}>${UI.esc(I18N.lang === "ar" ? s.name_ar : s.name_en)}</option>`).join("")}
                </select>
              </div>
              <div class="form-group">
                <label class="form-label">${I18N.t("location")}</label>
                <select class="form-control" id="f-loc">
                  <option value="">${I18N.t("all_bahrain")}</option>
                  ${this.state.locations.map((l) => `<option value="${l.slug}" ${l.slug === location ? "selected" : ""}>${UI.esc(I18N.lang === "ar" ? l.ar : l.en)}</option>`).join("")}
                </select>
              </div>
              <div class="form-group">
                <label class="form-label">${I18N.t("near_location")}</label>
                <select class="form-control" id="f-near" onchange="App.updateRadiusMap()">
                  <option value="">${I18N.t("any_location")}</option>
                  ${this.state.locations.filter((l) => l.lat).map((l) => `<option value="${l.slug}" ${l.slug === nearLocation ? "selected" : ""}>${UI.esc(I18N.lang === "ar" ? l.ar : l.en)}</option>`).join("")}
                </select>
              </div>
              <div class="form-group">
                <label class="form-label">${I18N.t("radius_km")}</label>
                <select class="form-control" id="f-radius" onchange="App.updateRadiusMap()">
                  ${["5", "10", "20", "50"].map((r) => `<option value="${r}" ${r === radiusKm ? "selected" : ""}>${r} km</option>`).join("")}
                </select>
              </div>
              <div class="radius-map" id="radius-map">
                <div class="radius-map-ring"></div>
                <div class="radius-map-pin"></div>
                <span id="radius-map-label">${I18N.t("radius_map")}</span>
              </div>
              <div class="form-group">
                <label class="form-label">${I18N.t("ad_condition")}</label>
                <select class="form-control" id="f-condition">
                  <option value="" ${!condition ? "selected" : ""}>${I18N.t("cond_any")}</option>
                  <option value="new" ${condition === "new" ? "selected" : ""}>${I18N.t("cond_new")}</option>
                  <option value="used" ${condition === "used" ? "selected" : ""}>${I18N.t("cond_used")}</option>
                  <option value="refurbished" ${condition === "refurbished" ? "selected" : ""}>${I18N.t("cond_refurbished")}</option>
                </select>
              </div>
              <div class="form-group price-fields">
                <div class="price-field">
                  <label class="form-label">${I18N.t("min_price")}</label>
                  <input type="number" step="0.001" class="form-control" id="f-min" value="${UI.esc(minPrice)}" />
                </div>
                <div class="price-field">
                  <label class="form-label">${I18N.t("max_price")}</label>
                  <input type="number" step="0.001" class="form-control" id="f-max" value="${UI.esc(maxPrice)}" />
                </div>
              </div>
              <div class="form-group">
                <label class="form-label">${I18N.t("sort_by")}</label>
                <select class="form-control" id="f-sort">
                  <option value="newest" ${sort === "newest" ? "selected" : ""}>${I18N.t("sort_newest")}</option>
                  <option value="oldest" ${sort === "oldest" ? "selected" : ""}>${I18N.t("sort_oldest")}</option>
                  <option value="price_asc" ${sort === "price_asc" ? "selected" : ""}>${I18N.t("sort_price_asc")}</option>
                  <option value="price_desc" ${sort === "price_desc" ? "selected" : ""}>${I18N.t("sort_price_desc")}</option>
                  <option value="popular" ${sort === "popular" ? "selected" : ""}>${I18N.t("sort_popular")}</option>
                </select>
              </div>
              <div class="filter-actions">
                <button type="submit" class="btn btn-dark">${I18N.t("apply_filters")}</button>
                <button type="button" class="btn btn-outline" onclick="App.go('#search')">${I18N.t("clear_filters")}</button>
              </div>
            </form>
          </aside>
          <div>
            <div class="section-header">
              <div>
                <h1 class="section-title">${q ? `"${UI.esc(q)}"` : I18N.t("nav_latest")}</h1>
                <div id="search-count" style="font-size:13px;color:var(--text-muted)"></div>
              </div>
              <div style="display:flex;gap:6px">
                <button class="btn btn-outline btn-sm" id="btn-save-search">${I18N.t("save_search")}</button>
                <button class="btn btn-outline btn-sm" id="btn-view-grid">Grid</button>
                <button class="btn btn-outline btn-sm" id="btn-view-list">List</button>
              </div>
            </div>
            <div id="search-results"></div>
            <div id="search-pagination" style="display:flex;justify-content:center;margin-top:24px"></div>
          </div>
        </div>
      </div>`;

    document.getElementById("filter-form").onsubmit = (e) => {
      e.preventDefault();
      const np = new URLSearchParams();
      if (document.getElementById("f-q").value.trim()) np.set("q", document.getElementById("f-q").value.trim());
      if (document.getElementById("f-cat").value) np.set("category", document.getElementById("f-cat").value);
      if (document.getElementById("f-subcat").value) np.set("subcategory", document.getElementById("f-subcat").value);
      if (document.getElementById("f-loc").value) np.set("location", document.getElementById("f-loc").value);
      if (document.getElementById("f-near").value) {
        np.set("near", document.getElementById("f-near").value);
        np.set("radius", document.getElementById("f-radius").value);
      }
      if (document.getElementById("f-condition").value) np.set("condition", document.getElementById("f-condition").value);
      if (document.getElementById("f-min").value) np.set("min_price", document.getElementById("f-min").value);
      if (document.getElementById("f-max").value) np.set("max_price", document.getElementById("f-max").value);
      np.set("sort", document.getElementById("f-sort").value);
      this.go(`#search?${np.toString()}`);
    };

    const baseParams = new URLSearchParams({ q, category, subcategory, location, condition, sort });
    if (nearLocation) {
      baseParams.set("near_location", nearLocation);
      baseParams.set("radius_km", radiusKm);
    }
    if (minPrice) baseParams.set("min_price", minPrice);
    if (maxPrice) baseParams.set("max_price", maxPrice);
    if (featured) baseParams.set("featured", featured);
    baseParams.set("limit", "24");

    let page = 1;
    let total = 0;
    let allListings = [];
    let loading = false;

    const renderResults = () => {
      const box = document.getElementById("search-results");
      if (!allListings.length) {
        box.className = "";
        box.innerHTML = `<div class="empty-state"><h3>${I18N.t("no_listings_title")}</h3><p>${I18N.t("no_listings_desc")}</p><a href="#post" class="btn btn-primary">${I18N.t("post_free_ad")}</a></div>`;
        return;
      }
      box.className = viewMode === "list" ? "listings-list" : "listings-grid";
      box.innerHTML = allListings.map((i) => UI.listingCard(i, this.state.locations)).join("");
    };

    const updatePagination = () => {
      const container = document.getElementById("search-pagination");
      if (allListings.length >= total) {
        container.innerHTML = "";
        return;
      }
      container.innerHTML = `<button class="btn btn-outline" id="load-more">${I18N.t("load_more")}</button>`;
      document.getElementById("load-more").onclick = loadPage;
    };

    const loadPage = async () => {
      if (loading) return;
      loading = true;
      const loadButton = document.getElementById("load-more");
      if (loadButton) {
        loadButton.disabled = true;
        loadButton.textContent = I18N.t("loading");
      }
      try {
        const apiParams = new URLSearchParams(baseParams);
        apiParams.set("page", String(page));
        const res = await API.get(`/api/listings?${apiParams.toString()}`);
        total = res.total;
        allListings = page === 1 ? res.listings : allListings.concat(res.listings);
        page += 1;
        document.getElementById("search-count").textContent = `${total} ${I18N.t("ads_count")}`;
        renderResults();
        updatePagination();
      } catch (e) {
        UI.toast(e.message);
      } finally {
        loading = false;
      }
    };

    document.getElementById("btn-view-grid").onclick = () => { viewMode = "grid"; localStorage.setItem("bd_view", "grid"); renderResults(); };
    document.getElementById("btn-view-list").onclick = () => { viewMode = "list"; localStorage.setItem("bd_view", "list"); renderResults(); };
    document.getElementById("btn-save-search").onclick = () => this.saveSearch();
    await loadPage();
    this.updateRadiusMap();
  },

  updateRadiusMap() {
    const nearSelect = document.getElementById("f-near");
    const radiusSelect = document.getElementById("f-radius");
    const map = document.getElementById("radius-map");
    const label = document.getElementById("radius-map-label");
    if (!nearSelect || !radiusSelect || !map || !label) return;
    const location = this.state.locations.find((l) => l.slug === nearSelect.value);
    const radius = Number(radiusSelect.value || 10);
    map.classList.toggle("is-active", Boolean(location));
    map.style.setProperty("--radius-size", `${Math.min(140, 28 + radius * 2)}px`);
    label.textContent = location ? `${I18N.lang === "ar" ? location.ar : location.en} · ${radius} km` : I18N.t("radius_map");
  },

  updateSearchSubcategories() {
    const categorySlug = document.getElementById("f-cat").value;
    const category = this.state.categories.find((c) => c.slug === categorySlug);
    const select = document.getElementById("f-subcat");
    select.innerHTML = `<option value="">${I18N.t("subcategory")}</option>${(category ? category.subcategories || [] : []).map((s) => `<option value="${s.slug}">${UI.esc(I18N.lang === "ar" ? s.name_ar : s.name_en)}</option>`).join("")}`;
  },

  async viewListingDetail(root, id) {
    try {
      const res = await API.get(`/api/listings/${id}`);
      const ad = res.listing;
      const imgs = ad.images || [];
      const catName = I18N.lang === "ar" ? ad.category_name_ar : ad.category_name_en;

      root.innerHTML = `
        <div class="container">
          <div class="detail-grid">
            <div>
              <div class="gallery-main" id="gallery-main">
                ${imgs.length ? `<img src="${UI.esc(imgs[0].url)}" alt="${UI.esc(ad.title)}" />` : UI.icon("grid")}
              </div>
              ${imgs.length > 1 ? `
                <div class="gallery-thumbs">
                  ${imgs.map((im, idx) => `<img src="${UI.esc(im.thumb_url)}" class="${idx === 0 ? "active" : ""}" onclick="document.getElementById('gallery-main').innerHTML='<img src=\\'${UI.esc(im.url)}\\' />'; document.querySelectorAll('.gallery-thumbs img').forEach(x=>x.classList.remove('active')); this.classList.add('active')" />`).join("")}
                </div>` : ""}
              <div class="card" style="margin-top:20px">
                <h2 style="margin:0 0 12px;font-size:18px">${I18N.t("ad_desc")}</h2>
                <p style="white-space:pre-line;color:var(--text-secondary);margin:0">${UI.esc(ad.description)}</p>
              </div>
            </div>

            <div style="display:flex;flex-direction:column;gap:16px">
              <div class="card">
                <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px">
                  <span class="badge">${UI.esc(catName)}</span>
                  <span class="badge">${UI.esc(UI.locName(ad.location, this.state.locations))}</span>
                  ${ad.condition ? `<span class="badge">${UI.esc(ad.condition)}</span>` : ""}
                </div>
                <h1 style="margin:0 0 10px;font-size:24px;line-height:1.25">${UI.esc(ad.title)}</h1>
                <div style="font-size:24px;font-weight:700;color:var(--accent);margin-bottom:14px">
                  ${I18N.formatPrice(ad.price_bhd)}
                  ${ad.price_negotiable ? `<span class="badge" style="margin-inline-start:8px">${I18N.t("negotiable")}</span>` : ""}
                </div>
                <div style="font-size:13px;color:var(--text-muted);margin-bottom:18px">
                  ${UI.formatDate(ad.created_at)} · ${ad.views_count} views
                </div>

                <div style="display:flex;flex-direction:column;gap:10px">
                  ${ad.contact_phone ? `<button class="btn btn-dark" id="btn-show-phone">${I18N.t("show_phone")}</button>` : ""}
                  ${ad.contact_whatsapp ? `<a class="btn btn-primary" target="_blank" rel="noopener" href="https://wa.me/${UI.esc(ad.contact_whatsapp.replace(/[^0-9]/g, ""))}?text=${encodeURIComponent("Hi, I saw your ad on GCC FIND GOODS: " + ad.title)}">${I18N.t("whatsapp_seller")}</a>` : ""}
                  ${ad.contact_email ? `<a class="btn btn-outline" href="mailto:${UI.esc(ad.contact_email)}?subject=${encodeURIComponent("GCC FIND GOODS: " + ad.title)}">${I18N.t("email_seller")}</a>` : ""}
                  ${!this.state.user || this.state.user.id !== ad.user_id ? `<button class="btn btn-outline" id="btn-message-seller">${I18N.t("message_seller")}</button>` : ""}
                </div>

                <div style="display:flex;gap:8px;margin-top:16px;padding-top:16px;border-top:1px solid var(--border)">
                  <button class="btn btn-outline btn-sm" id="btn-fav" aria-pressed="${ad.is_favorited ? "true" : "false"}">${ad.is_favorited ? I18N.t("saved_favorite") : I18N.t("save_favorite")}</button>
                  <button class="btn btn-outline btn-sm" id="btn-share">${I18N.t("share_ad")}</button>
                  <button class="btn btn-ghost btn-sm" id="btn-report" style="margin-inline-start:auto;color:var(--danger)">${I18N.t("report_ad")}</button>
                </div>
              </div>

              <div class="card">
                <h3 style="margin:0 0 10px;font-size:15px">${I18N.t("seller_info")}</h3>
                <div style="font-weight:600"><a href="#seller/${ad.user_id}" style="color:var(--accent)">${UI.esc(ad.seller_name)}</a> ${ad.seller_verified ? `<span class="badge badge-success">${I18N.t("verified")}</span>` : ""}</div>
                <div style="font-size:13px;color:var(--text-muted);margin-top:4px">${ad.seller_account_type === "business" ? I18N.t("business") : I18N.t("individual")}</div>
                <p style="font-size:12px;color:var(--text-muted);margin:14px 0 0;padding-top:12px;border-top:1px solid var(--border)">${I18N.t("safety_note")}</p>
              </div>
            </div>
          </div>

          ${res.other_from_seller && res.other_from_seller.length ? `
            <section class="section" style="padding-top:0">
              <h2 class="section-title" style="margin-bottom:16px">${I18N.t("other_from_seller")}</h2>
              <div class="listings-grid">${res.other_from_seller.map((i) => UI.listingCard(i, this.state.locations)).join("")}</div>
            </section>` : ""}
        </div>`;

      const phoneBtn = document.getElementById("btn-show-phone");
      if (phoneBtn) {
        phoneBtn.onclick = () => {
          phoneBtn.outerHTML = `<a class="btn btn-dark" href="tel:${UI.esc(ad.contact_phone)}">${UI.esc(ad.contact_phone)}</a>`;
        };
      }

      document.getElementById("btn-fav").onclick = () => this.toggleFavorite(document.getElementById("btn-fav"), ad.id);
      const messageBtn = document.getElementById("btn-message-seller");
      if (messageBtn) messageBtn.onclick = () => this.startConversation(ad.id);

      document.getElementById("btn-share").onclick = async () => {
        try {
          await navigator.clipboard.writeText(window.location.href);
          UI.toast("Link copied to clipboard");
        } catch (e) {
          UI.toast(window.location.href);
        }
      };

      document.getElementById("btn-report").onclick = () => {
        UI.openModal(I18N.t("report_ad"), `
          <form id="report-form">
            <div class="form-group">
              <label class="form-label">Reason</label>
              <select class="form-control" id="rep-reason">
                <option value="Prohibited or illegal item">Prohibited or illegal item</option>
                <option value="Suspected scam or fraud">Suspected scam or fraud</option>
                <option value="Duplicate or spam">Duplicate or spam</option>
                <option value="Wrong category or misleading info">Wrong category or misleading info</option>
              </select>
            </div>
            <div class="form-group">
              <label class="form-label">Details</label>
              <textarea class="form-control" id="rep-details" placeholder="Optional details..."></textarea>
            </div>
            <button type="submit" class="btn btn-danger" style="width:100%">Submit Report</button>
          </form>`);
        document.getElementById("report-form").onsubmit = async (e) => {
          e.preventDefault();
          await API.post(`/api/listings/${ad.id}/report`, {
            reason: document.getElementById("rep-reason").value,
            details: document.getElementById("rep-details").value,
          });
          UI.closeModal();
          UI.toast("Report submitted. Thank you.");
        };
      };
    } catch (e) {
      root.innerHTML = `<div class="container section"><div class="empty-state"><h3>Advertisement not found</h3><p>${UI.esc(e.message)}</p><a href="#home" class="btn btn-dark">Back Home</a></div></div>`;
    }
  },

  async viewSellerProfile(root, id) {
    try {
      const res = await API.get(`/api/listings/seller/${id}`);
      const seller = res.seller;
      const phone = seller.phone ? `<a href="tel:${UI.esc(seller.phone)}" class="btn btn-outline">${UI.esc(seller.phone)}</a>` : "";
      root.innerHTML = `
        <div class="container section">
          <div class="card" style="max-width:760px;margin:0 auto 24px">
            <div style="display:flex;align-items:center;gap:16px;flex-wrap:wrap">
              ${seller.avatar_url ? `<img src="${UI.esc(seller.avatar_url)}" alt="" style="width:72px;height:72px;border-radius:50%;object-fit:cover" />` : `<div style="width:72px;height:72px;border-radius:50%;background:var(--bg-muted);display:flex;align-items:center;justify-content:center;font-size:24px;font-weight:700">${UI.esc((seller.full_name || "?").charAt(0))}</div>`}
              <div style="flex:1;min-width:0">
                <h1 style="margin:0;font-size:24px">${UI.esc(seller.full_name)} ${seller.is_verified ? `<span class="badge badge-success">${I18N.t("verified")}</span>` : ""}</h1>
                <div style="font-size:13px;color:var(--text-muted)">${seller.account_type === "business" ? I18N.t("business") : I18N.t("individual")} · ${UI.esc(UI.locName(seller.location, this.state.locations))}</div>
                <div style="font-size:12px;color:var(--text-muted)">${I18N.t("member_since")} ${UI.formatDate(seller.created_at)}</div>
              </div>
              ${phone}
            </div>
            ${seller.bio ? `<p style="margin:16px 0 0;color:var(--text-secondary);white-space:pre-line">${UI.esc(seller.bio)}</p>` : ""}
          </div>
          <div class="section-header">
            <h2 class="section-title">${I18N.t("seller_listings")}</h2>
            <span style="font-size:13px;color:var(--text-muted)">${res.listings.length} ${I18N.t("ads_count")}</span>
          </div>
          ${res.listings.length ? `<div class="listings-grid">${res.listings.map((i) => UI.listingCard(i, this.state.locations)).join("")}</div>` : `<div class="empty-state"><h3>${I18N.t("no_seller_listings")}</h3></div>`}
        </div>`;
    } catch (e) {
      root.innerHTML = `<div class="container section"><div class="empty-state"><h3>${I18N.t("seller_profile")}</h3><p>${UI.esc(e.message)}</p><a href="#home" class="btn btn-dark">${I18N.t("back")}</a></div></div>`;
    }
  },

  viewAuth(root, mode) {
    if (mode === "register") {
      root.innerHTML = `
        <div class="container section">
          <div class="card" style="max-width:460px;margin:0 auto">
            <h1 style="margin:0 0 6px;font-size:24px">${I18N.t("register_title")}</h1>
            <p style="margin:0 0 20px;color:var(--text-muted);font-size:14px">100% free forever for buyers & sellers in Bahrain.</p>
            <form id="reg-form">
              <div class="form-group"><label class="form-label">${I18N.t("full_name")}</label><input class="form-control" id="r-name" required /></div>
              <div class="form-group"><label class="form-label">${I18N.t("email")}</label><input type="email" class="form-control" id="r-email" required /></div>
              <div class="form-group"><label class="form-label">${I18N.t("phone")}</label><input class="form-control" id="r-phone" placeholder="+973 ..." /></div>
              <div class="form-group">
                <label class="form-label">${I18N.t("account_type")}</label>
                <select class="form-control" id="r-type">
                  <option value="individual">${I18N.t("individual")}</option>
                  <option value="business">${I18N.t("business")}</option>
                </select>
              </div>
              <div class="form-group"><label class="form-label">${I18N.t("password")}</label><input type="password" class="form-control" id="r-pw" required minlength="6" /></div>
              <div class="form-group"><label class="form-label">${I18N.t("confirm_password")}</label><input type="password" class="form-control" id="r-pw2" required minlength="6" /></div>
              <button type="submit" class="btn btn-primary" style="width:100%">${I18N.t("nav_register")}</button>
            </form>
            <p style="margin:16px 0 0;font-size:13px;text-align:center;color:var(--text-muted)">
              Already have an account? <a href="#login" style="color:var(--accent)">${I18N.t("nav_login")}</a>
            </p>
          </div>
        </div>`;
      document.getElementById("reg-form").onsubmit = async (e) => {
        e.preventDefault();
        try {
          const res = await API.post("/api/auth/register", {
            full_name: document.getElementById("r-name").value,
            email: document.getElementById("r-email").value,
            phone: document.getElementById("r-phone").value,
            account_type: document.getElementById("r-type").value,
            password: document.getElementById("r-pw").value,
            confirm_password: document.getElementById("r-pw2").value,
          });
          API.setToken(res.access_token);
          this.state.user = res.user;
          this.renderChrome();
          UI.toast("Welcome to GCC FIND GOODS!");
          this.go("#dashboard");
        } catch (err) {
          UI.toast(err.message);
        }
      };
      return;
    }

    const isAdminLogin = mode === "admin";
    root.innerHTML = `
      <div class="container section">
        <div class="card" style="max-width:420px;margin:0 auto">
          <h1 style="margin:0 0 6px;font-size:24px">${isAdminLogin ? "Super Admin Login" : I18N.t("login_title")}</h1>
          <p style="margin:0 0 20px;color:var(--text-muted);font-size:14px">${isAdminLogin ? "Restricted administrator access." : "Sign in to manage your advertisements."}</p>
          <form id="login-form">
            <div class="form-group"><label class="form-label">${I18N.t("email")}</label><input type="email" class="form-control" id="l-email" required /></div>
            <div class="form-group"><label class="form-label">${I18N.t("password")}</label><input type="password" class="form-control" id="l-pw" required /></div>
            <button type="submit" class="btn btn-dark" style="width:100%">${I18N.t("nav_login")}</button>
          </form>
          ${!isAdminLogin ? `
            <p style="margin:16px 0 0;font-size:13px;text-align:center;color:var(--text-muted)">
              <a href="#forgot-password" style="color:var(--accent)">${I18N.t("forgot_password")}</a>
            </p>
            <p style="margin:10px 0 0;font-size:13px;text-align:center;color:var(--text-muted)">New here? <a href="#register" style="color:var(--accent)">${I18N.t("nav_register")}</a></p>` : ""}
        </div>
      </div>`;
    document.getElementById("login-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const endpoint = isAdminLogin ? "/api/auth/admin-login" : "/api/auth/login";
        const res = await API.post(endpoint, {
          email: document.getElementById("l-email").value,
          password: document.getElementById("l-pw").value,
        });
        API.setToken(res.access_token);
        this.state.user = res.user;
        this.renderChrome();
        UI.toast("Signed in successfully.");
        this.go(isAdminLogin ? "#admin" : "#dashboard");
      } catch (err) {
        UI.toast(err.message);
      }
    };
  },

  viewForgotPassword(root) {
    root.innerHTML = `
      <div class="container section">
        <div class="card" style="max-width:420px;margin:0 auto">
          <h1 style="margin:0 0 6px;font-size:24px">${I18N.t("forgot_password")}</h1>
          <p style="margin:0 0 20px;color:var(--text-muted);font-size:14px">${I18N.t("forgot_password_desc")}</p>
          <form id="forgot-password-form">
            <div class="form-group">
              <label class="form-label">${I18N.t("email")}</label>
              <input type="email" class="form-control" id="fp-email" required />
            </div>
            <button type="submit" class="btn btn-dark" style="width:100%">${I18N.t("send_reset_link")}</button>
          </form>
          <p style="margin:16px 0 0;text-align:center;font-size:13px"><a href="#login" style="color:var(--accent)">${I18N.t("nav_login")}</a></p>
        </div>
      </div>`;

    document.getElementById("forgot-password-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        await API.post("/api/auth/password-reset/request", {
          email: document.getElementById("fp-email").value,
        });
        UI.toast(I18N.t("reset_link_sent"));
        document.getElementById("forgot-password-form").reset();
      } catch (err) {
        UI.toast(err.message);
      }
    };
  },

  viewResetPassword(root, token) {
    if (!token) {
      root.innerHTML = `<div class="container section"><div class="empty-state"><h3>${I18N.t("reset_password")}</h3><p>${I18N.t("invalid_reset_link")}</p><a href="#forgot-password" class="btn btn-dark">${I18N.t("forgot_password")}</a></div></div>`;
      return;
    }

    root.innerHTML = `
      <div class="container section">
        <div class="card" style="max-width:420px;margin:0 auto">
          <h1 style="margin:0 0 6px;font-size:24px">${I18N.t("reset_password")}</h1>
          <p style="margin:0 0 20px;color:var(--text-muted);font-size:14px">${I18N.t("reset_password_desc")}</p>
          <form id="reset-password-form">
            <div class="form-group">
              <label class="form-label">${I18N.t("new_password")}</label>
              <input type="password" class="form-control" id="rp-new" required minlength="6" />
            </div>
            <div class="form-group">
              <label class="form-label">${I18N.t("confirm_new_password")}</label>
              <input type="password" class="form-control" id="rp-confirm" required minlength="6" />
            </div>
            <button type="submit" class="btn btn-dark" style="width:100%">${I18N.t("reset_password")}</button>
          </form>
        </div>
      </div>`;

    document.getElementById("reset-password-form").onsubmit = async (e) => {
      e.preventDefault();
      const password = document.getElementById("rp-new").value;
      const confirmation = document.getElementById("rp-confirm").value;
      if (password !== confirmation) {
        UI.toast(I18N.t("password_mismatch"));
        return;
      }
      try {
        await API.post("/api/auth/password-reset/confirm", {
          token,
          new_password: password,
        });
        UI.toast(I18N.t("password_reset_done"));
        this.go("#login");
      } catch (err) {
        UI.toast(err.message);
      }
    };
  },

  async viewEditListing(root, id) {
    if (!this.state.user) return this.go("#login");

    try {
      const res = await API.get(`/api/listings/${id}`);
      const ad = res.listing;
      const selectedCat = this.state.categories.find((c) => c.id === ad.category_id);
      const subcategories = selectedCat ? selectedCat.subcategories || [] : [];

      root.innerHTML = `
        <div class="container section">
          <div class="card" style="max-width:720px;margin:0 auto">
            <div class="section-header">
              <h1 class="section-title">${I18N.t("edit_ad")}</h1>
              <a href="#dashboard?tab=my-ads" class="btn btn-outline btn-sm">${I18N.t("back")}</a>
            </div>
            <form id="edit-listing-form">
              <div class="form-group">
                <label class="form-label">${I18N.t("category")}</label>
                <select class="form-control" id="e-category" onchange="App.updateEditSubcategories()" required>
                  ${this.state.categories.map((c) => `<option value="${c.id}" ${c.id === ad.category_id ? "selected" : ""}>${UI.esc(I18N.lang === "ar" ? c.name_ar : c.name_en)}</option>`).join("")}
                </select>
              </div>
              <div class="form-group">
                <label class="form-label">${I18N.t("subcategory")}</label>
                <select class="form-control" id="e-subcategory">
                  <option value="">${I18N.t("subcategory")}</option>
                  ${subcategories.map((s) => `<option value="${s.id}" ${s.id === ad.subcategory_id ? "selected" : ""}>${UI.esc(I18N.lang === "ar" ? s.name_ar : s.name_en)}</option>`).join("")}
                </select>
              </div>
              <div class="form-group">
                <label class="form-label">${I18N.t("ad_title")}</label>
                <input class="form-control" id="e-title" value="${UI.esc(ad.title)}" required minlength="3" maxlength="160" />
              </div>
              <div class="form-group">
                <label class="form-label">${I18N.t("ad_desc")}</label>
                <textarea class="form-control" id="e-description" required minlength="10" maxlength="5000">${UI.esc(ad.description)}</textarea>
              </div>
              <div class="form-group" style="display:grid;grid-template-columns:1fr 1fr;gap:12px">
                <div>
                  <label class="form-label">${I18N.t("ad_price")}</label>
                  <input type="number" step="0.001" min="0" class="form-control" id="e-price" value="${ad.price_bhd !== null && ad.price_bhd !== undefined ? ad.price_bhd : ""}" />
                </div>
                <div>
                  <label class="form-label">${I18N.t("ad_condition")}</label>
                  <select class="form-control" id="e-condition">
                    <option value="" ${!ad.condition ? "selected" : ""}>${I18N.t("cond_any")}</option>
                    <option value="new" ${ad.condition === "new" ? "selected" : ""}>${I18N.t("cond_new")}</option>
                    <option value="used" ${ad.condition === "used" ? "selected" : ""}>${I18N.t("cond_used")}</option>
                    <option value="refurbished" ${ad.condition === "refurbished" ? "selected" : ""}>${I18N.t("cond_refurbished")}</option>
                  </select>
                </div>
              </div>
              <div class="form-group">
                <label style="display:flex;align-items:center;gap:8px;font-size:14px">
                  <input type="checkbox" id="e-negotiable" ${ad.price_negotiable ? "checked" : ""} /> ${I18N.t("negotiable")}
                </label>
              </div>
              <div class="form-group">
                <label class="form-label">${I18N.t("location")}</label>
                <select class="form-control" id="e-location" required>
                  ${this.state.locations.map((l) => `<option value="${l.slug}" ${l.slug === ad.location ? "selected" : ""}>${UI.esc(I18N.lang === "ar" ? l.ar : l.en)}</option>`).join("")}
                </select>
              </div>
              <div class="form-group">
                <label class="form-label">${I18N.t("phone")}</label>
                <input class="form-control" id="e-phone" value="${UI.esc(ad.contact_phone)}" />
              </div>
              <div class="form-group">
                <label class="form-label">${I18N.t("email")}</label>
                <input type="email" class="form-control" id="e-email" value="${UI.esc(ad.contact_email)}" />
              </div>
              <div class="form-group">
                <label class="form-label">${I18N.t("whatsapp_optional")}</label>
                <input class="form-control" id="e-whatsapp" value="${UI.esc(ad.contact_whatsapp)}" />
              </div>
              <div class="form-group" style="display:flex;flex-direction:column;gap:8px">
                <label style="display:flex;align-items:center;gap:8px"><input type="checkbox" id="e-show-phone" ${ad.show_phone ? "checked" : ""} /> ${I18N.t("show_phone_pub")}</label>
                <label style="display:flex;align-items:center;gap:8px"><input type="checkbox" id="e-show-email" ${ad.show_email ? "checked" : ""} /> ${I18N.t("show_email_pub")}</label>
                <label style="display:flex;align-items:center;gap:8px"><input type="checkbox" id="e-show-whatsapp" ${ad.show_whatsapp ? "checked" : ""} /> ${I18N.t("show_wa_pub")}</label>
              </div>
              <button type="submit" class="btn btn-dark" style="width:100%">${I18N.t("save_changes")}</button>
            </form>
          </div>
        </div>`;

      document.getElementById("edit-listing-form").onsubmit = async (e) => {
        e.preventDefault();
        const price = document.getElementById("e-price").value;
        try {
          await API.put(`/api/listings/${id}`, {
            category_id: Number(document.getElementById("e-category").value),
            subcategory_id: document.getElementById("e-subcategory").value ? Number(document.getElementById("e-subcategory").value) : null,
            title: document.getElementById("e-title").value,
            description: document.getElementById("e-description").value,
            price_bhd: price ? Number(price) : null,
            price_negotiable: document.getElementById("e-negotiable").checked,
            location: document.getElementById("e-location").value,
            condition: document.getElementById("e-condition").value,
            contact_phone: document.getElementById("e-phone").value,
            contact_email: document.getElementById("e-email").value,
            contact_whatsapp: document.getElementById("e-whatsapp").value,
            show_phone: document.getElementById("e-show-phone").checked,
            show_email: document.getElementById("e-show-email").checked,
            show_whatsapp: document.getElementById("e-show-whatsapp").checked,
          });
          UI.toast(I18N.t("ad_updated"));
          this.go("#dashboard?tab=my-ads");
        } catch (err) {
          UI.toast(err.message);
        }
      };
    } catch (e) {
      root.innerHTML = `<div class="container section"><div class="empty-state"><h3>${I18N.t("edit_ad")}</h3><p>${UI.esc(e.message)}</p><a href="#dashboard?tab=my-ads" class="btn btn-dark">${I18N.t("back")}</a></div></div>`;
    }
  },

  updateEditSubcategories() {
    const categoryId = Number(document.getElementById("e-category").value);
    const category = this.state.categories.find((c) => c.id === categoryId);
    const select = document.getElementById("e-subcategory");
    select.innerHTML = `<option value="">${I18N.t("subcategory")}</option>${(category ? category.subcategories || [] : []).map((s) => `<option value="${s.id}">${UI.esc(I18N.lang === "ar" ? s.name_ar : s.name_en)}</option>`).join("")}`;
  },

  viewPostWizard(root) {
    if (!this.state.user) {
      UI.toast("Please sign in to post an advertisement.");
      return this.go("#login");
    }
    const w = this.state.wizard;
    if (!w.data.contact_phone) w.data.contact_phone = this.state.user.phone || "";
    if (!w.data.contact_email) w.data.contact_email = this.state.user.email || "";

    const steps = [I18N.t("step_category"), I18N.t("step_details"), I18N.t("step_photos"), I18N.t("step_contact"), I18N.t("step_preview")];
    const selectedCat = this.state.categories.find((c) => c.id == w.data.category_id);

    let stepHtml = "";
    if (w.step === 1) {
      stepHtml = `
        <div class="form-group">
          <label class="form-label">${I18N.t("category")}</label>
          <select class="form-control" id="w-cat">
            <option value="">Select category...</option>
            ${this.state.categories.map((c) => `<option value="${c.id}" ${w.data.category_id == c.id ? "selected" : ""}>${UI.esc(I18N.lang === "ar" ? c.name_ar : c.name_en)}</option>`).join("")}
          </select>
        </div>
        ${selectedCat && selectedCat.subcategories.length ? `
          <div class="form-group">
            <label class="form-label">${I18N.t("subcategory")}</label>
            <select class="form-control" id="w-subcat">
              <option value="">Optional...</option>
              ${selectedCat.subcategories.map((s) => `<option value="${s.id}" ${w.data.subcategory_id == s.id ? "selected" : ""}>${UI.esc(I18N.lang === "ar" ? s.name_ar : s.name_en)}</option>`).join("")}
            </select>
          </div>` : ""}`;
    } else if (w.step === 2) {
      stepHtml = `
        <div class="form-group"><label class="form-label">${I18N.t("ad_title")}</label><input class="form-control" id="w-title" value="${UI.esc(w.data.title || "")}" placeholder="e.g. iPhone 15 Pro Max 256GB" /></div>
        <div class="form-group"><label class="form-label">${I18N.t("ad_desc")}</label><textarea class="form-control" id="w-desc" placeholder="Describe condition, specifications, or details...">${UI.esc(w.data.description || "")}</textarea></div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px">
          <div class="form-group"><label class="form-label">${I18N.t("ad_price")}</label><input type="number" step="0.001" class="form-control" id="w-price" value="${w.data.price_bhd !== null && w.data.price_bhd !== undefined ? w.data.price_bhd : ""}" /></div>
          <div class="form-group">
            <label class="form-label">${I18N.t("ad_condition")}</label>
            <select class="form-control" id="w-cond">
              <option value="">${I18N.t("cond_any")}</option>
              <option value="new" ${w.data.condition === "new" ? "selected" : ""}>${I18N.t("cond_new")}</option>
              <option value="used" ${w.data.condition === "used" ? "selected" : ""}>${I18N.t("cond_used")}</option>
              <option value="refurbished" ${w.data.condition === "refurbished" ? "selected" : ""}>${I18N.t("cond_refurbished")}</option>
            </select>
          </div>
        </div>
        <label style="display:flex;align-items:center;gap:8px;font-size:14px"><input type="checkbox" id="w-neg" ${w.data.price_negotiable ? "checked" : ""} /> ${I18N.t("negotiable")}</label>`;
    } else if (w.step === 3) {
      stepHtml = `
        <div class="form-group">
          <label class="form-label">${I18N.t("upload_photos")}</label>
          <input type="file" id="w-files" accept="image/*" multiple class="form-control" />
        </div>
        <div class="upload-thumbs">
          ${w.images.map((im, idx) => `
            <div class="upload-thumb-item">
              <img src="${UI.esc(im.thumb_url)}" />
              <div class="upload-thumb-actions">
                <button type="button" class="btn btn-ghost btn-sm" onclick="App.moveImg(${idx}, -1)">←</button>
                <button type="button" class="btn btn-ghost btn-sm" onclick="App.moveImg(${idx}, 1)">→</button>
                <button type="button" class="btn btn-ghost btn-sm" style="color:var(--danger)" onclick="App.removeImg(${idx})">✕</button>
              </div>
            </div>`).join("")}
        </div>`;
    } else if (w.step === 4) {
      stepHtml = `
        <div class="form-group">
          <label class="form-label">${I18N.t("location")}</label>
          <select class="form-control" id="w-loc">
            ${this.state.locations.map((l) => `<option value="${l.slug}" ${w.data.location === l.slug ? "selected" : ""}>${UI.esc(I18N.lang === "ar" ? l.ar : l.en)}</option>`).join("")}
          </select>
        </div>
        <div class="form-group"><label class="form-label">${I18N.t("phone")}</label><input class="form-control" id="w-phone" value="${UI.esc(w.data.contact_phone || "")}" /></div>
        <div class="form-group"><label class="form-label">${I18N.t("email")}</label><input class="form-control" id="w-email" value="${UI.esc(w.data.contact_email || "")}" /></div>
        <div class="form-group"><label class="form-label">${I18N.t("whatsapp_optional")}</label><input class="form-control" id="w-wa" value="${UI.esc(w.data.contact_whatsapp || "")}" placeholder="+973 ..." /></div>
        <div style="display:flex;flex-direction:column;gap:8px;font-size:14px">
          <label><input type="checkbox" id="w-sp" ${w.data.show_phone ? "checked" : ""} /> ${I18N.t("show_phone_pub")}</label>
          <label><input type="checkbox" id="w-se" ${w.data.show_email ? "checked" : ""} /> ${I18N.t("show_email_pub")}</label>
          <label><input type="checkbox" id="w-sw" ${w.data.show_whatsapp ? "checked" : ""} /> ${I18N.t("show_wa_pub")}</label>
        </div>`;
    } else if (w.step === 5) {
      stepHtml = `
        <div style="border:1px solid var(--border);border-radius:12px;padding:16px;background:var(--bg-subtle)">
          <div style="font-size:18px;font-weight:700;margin-bottom:6px">${UI.esc(w.data.title)}</div>
          <div style="font-size:16px;font-weight:700;color:var(--accent);margin-bottom:10px">${I18N.formatPrice(w.data.price_bhd)}</div>
          <p style="font-size:14px;color:var(--text-secondary);white-space:pre-line">${UI.esc(w.data.description)}</p>
          <div style="font-size:12px;color:var(--text-muted)">${UI.esc(UI.locName(w.data.location, this.state.locations))} · ${w.images.length} photo(s)</div>
        </div>`;
    }

    root.innerHTML = `
      <div class="container section">
        <div class="card" style="max-width:720px;margin:0 auto">
          <h1 style="margin:0 0 16px;font-size:24px">${I18N.t("post_ad_title")}</h1>
          <div class="stepper">
            ${steps.map((label, i) => `<span class="step-pill ${w.step === i + 1 ? "active" : w.step > i + 1 ? "done" : ""}">${label}</span>`).join("")}
          </div>
          <div>${stepHtml}</div>
          <div style="display:flex;justify-content:space-between;margin-top:24px;gap:10px">
            ${w.step > 1 ? `<button class="btn btn-outline" id="w-back">${I18N.t("back")}</button>` : "<span></span>"}
            <div style="display:flex;gap:10px">
              ${w.step === 5 ? `<button class="btn btn-outline" id="w-draft">${I18N.t("save_draft")}</button><button class="btn btn-primary" id="w-pub">${I18N.t("publish_now")}</button>` : `<button class="btn btn-dark" id="w-next">${I18N.t("next")}</button>`}
            </div>
          </div>
        </div>
      </div>`;

    const saveStepData = () => {
      if (w.step === 1) {
        w.data.category_id = Number(document.getElementById("w-cat").value) || null;
        const sc = document.getElementById("w-subcat");
        w.data.subcategory_id = sc && sc.value ? Number(sc.value) : null;
      } else if (w.step === 2) {
        w.data.title = document.getElementById("w-title").value.trim();
        w.data.description = document.getElementById("w-desc").value.trim();
        const p = document.getElementById("w-price").value;
        w.data.price_bhd = p !== "" ? Number(p) : null;
        w.data.condition = document.getElementById("w-cond").value;
        w.data.price_negotiable = document.getElementById("w-neg").checked;
      } else if (w.step === 4) {
        w.data.location = document.getElementById("w-loc").value;
        w.data.contact_phone = document.getElementById("w-phone").value.trim();
        w.data.contact_email = document.getElementById("w-email").value.trim();
        w.data.contact_whatsapp = document.getElementById("w-wa").value.trim();
        w.data.show_phone = document.getElementById("w-sp").checked;
        w.data.show_email = document.getElementById("w-se").checked;
        w.data.show_whatsapp = document.getElementById("w-sw").checked;
      }
    };

    if (w.step === 1) {
      document.getElementById("w-cat").onchange = () => { saveStepData(); this.viewPostWizard(root); };
    }
    if (w.step === 3) {
      document.getElementById("w-files").onchange = async (e) => {
        for (const file of e.target.files) {
          if (w.images.length >= 8) break;
          const fd = new FormData();
          fd.append("file", file);
          try {
            const up = await API.post("/api/listings/upload-image", fd);
            w.images.push(up);
          } catch (err) {
            UI.toast(err.message);
          }
        }
        this.viewPostWizard(root);
      };
    }

    const backBtn = document.getElementById("w-back");
    if (backBtn) backBtn.onclick = () => { saveStepData(); w.step -= 1; this.viewPostWizard(root); };

    const nextBtn = document.getElementById("w-next");
    if (nextBtn) {
      nextBtn.onclick = () => {
        saveStepData();
        if (w.step === 1 && !w.data.category_id) return UI.toast("Please select a category.");
        if (w.step === 2 && (!w.data.title || w.data.title.length < 3 || !w.data.description || w.data.description.length < 10)) {
          return UI.toast("Please enter a valid title and description (min 10 chars).");
        }
        w.step += 1;
        this.viewPostWizard(root);
      };
    }

    const submitAd = async (isDraft) => {
      try {
        const res = await API.post("/api/listings", { ...w.data, images: w.images, save_as_draft: isDraft });
        this.state.wizard = { step: 1, images: [], data: { show_phone: true, show_email: false, show_whatsapp: true, location: "manama" } };
        root.innerHTML = `
          <div class="container section">
            <div class="card" style="max-width:520px;margin:0 auto;text-align:center">
              <h2 style="margin:0 0 8px">${isDraft ? "Draft Saved" : "Advertisement Published"}</h2>
              <p style="color:var(--text-muted);margin:0 0 20px">Status: <strong>${UI.esc(res.status)}</strong></p>
              <div style="display:flex;gap:10px;justify-content:center">
                <a href="#listing/${res.id}" class="btn btn-primary">View Advertisement</a>
                <a href="#dashboard?tab=my-ads" class="btn btn-outline">Manage in Dashboard</a>
              </div>
            </div>
          </div>`;
      } catch (err) {
        UI.toast(err.message);
      }
    };
    const draftBtn = document.getElementById("w-draft");
    if (draftBtn) draftBtn.onclick = () => submitAd(true);
    const pubBtn = document.getElementById("w-pub");
    if (pubBtn) pubBtn.onclick = () => submitAd(false);
  },

  moveImg(idx, delta) {
    const imgs = this.state.wizard.images;
    const target = idx + delta;
    if (target < 0 || target >= imgs.length) return;
    [imgs[idx], imgs[target]] = [imgs[target], imgs[idx]];
    this.viewPostWizard(document.getElementById("app-root"));
  },
  removeImg(idx) {
    this.state.wizard.images.splice(idx, 1);
    this.viewPostWizard(document.getElementById("app-root"));
  },

  async viewDashboard(root, tab) {
    if (!this.state.user) return this.go("#login");
    const tabs = [
      ["overview", I18N.t("dash_overview")],
      ["my-ads", I18N.t("dash_my_ads")],
      ["favorites", I18N.t("dash_favorites")],
      ["saved-searches", I18N.t("saved_searches")],
      ["messages", I18N.t("messages")],
      ["notifications", I18N.t("dash_notifications")],
      ["profile", I18N.t("dash_profile")],
      ["security", I18N.t("dash_security")],
    ];
    root.innerHTML = `
      <div class="container">
        <div class="panel-layout">
          <aside class="card" style="padding:14px;align-self:start">
            <div style="padding:8px 10px 14px;border-bottom:1px solid var(--border);margin-bottom:8px">
              <div style="font-weight:600">${UI.esc(this.state.user.full_name)}</div>
              <div style="font-size:12px;color:var(--text-muted)">${UI.esc(this.state.user.email)}</div>
            </div>
            <div class="panel-nav">
              ${tabs.map(([k, lbl]) => `<button class="${tab === k ? "active" : ""}" onclick="App.go('#dashboard?tab=${k}')">${lbl}</button>`).join("")}
              <button onclick="App.go('#post')" style="color:var(--accent)">+ ${I18N.t("dash_post_ad")}</button>
            </div>
          </aside>
          <div id="dash-content"></div>
        </div>
      </div>`;

    const box = document.getElementById("dash-content");
    if (tab === "overview") {
      const d = await API.get("/api/auth/dashboard");
      const s = d.stats;
      box.innerHTML = `
        <h1 style="margin:0 0 18px;font-size:24px">${I18N.t("dash_overview")}</h1>
        <div class="kpi-grid">
          <div class="kpi-card"><div class="kpi-label">${I18N.t("active_ads")}</div><div class="kpi-value">${s.active_ads}</div></div>
          <div class="kpi-card"><div class="kpi-label">${I18N.t("total_views")}</div><div class="kpi-value">${s.total_views}</div></div>
          <div class="kpi-card"><div class="kpi-label">${I18N.t("favorites_received")}</div><div class="kpi-value">${s.total_favorites_received}</div></div>
          <div class="kpi-card"><div class="kpi-label">Saved Favorites</div><div class="kpi-value">${s.saved_favorites}</div></div>
        </div>
        <div class="card">
          <h3 style="margin:0 0 12px;font-size:16px">Recent Account Activity</h3>
          ${d.recent_activity.length ? `<div class="table-wrap"><table><thead><tr><th>Action</th><th>Details</th><th>Date</th></tr></thead><tbody>${d.recent_activity.map((a) => `<tr><td>${UI.esc(a.action)}</td><td>${UI.esc(a.details)}</td><td>${UI.formatDate(a.created_at)}</td></tr>`).join("")}</tbody></table></div>` : `<p style="color:var(--text-muted);margin:0">No recent activity.</p>`}
        </div>`;
    } else if (tab === "my-ads") {
      const res = await API.get("/api/listings/my/all");
      box.innerHTML = `
        <div class="section-header"><h1 style="margin:0;font-size:24px">${I18N.t("dash_my_ads")}</h1><a href="#post" class="btn btn-primary btn-sm">+ ${I18N.t("nav_post")}</a></div>
        ${res.listings.length ? `<div class="table-wrap"><table><thead><tr><th>Title</th><th>Price</th><th>Status</th><th>Views</th><th>Actions</th></tr></thead><tbody>
          ${res.listings.map((a) => `
            <tr>
              <td><a href="#listing/${a.id}" style="font-weight:600">${UI.esc(a.title)}</a></td>
              <td>${I18N.formatPrice(a.price_bhd)}</td>
              <td><span class="badge">${UI.esc(a.status)}</span></td>
              <td>${a.views_count}</td>
              <td style="display:flex;gap:6px;flex-wrap:wrap">
                <button class="btn btn-outline btn-sm" onclick="App.go('#edit/${a.id}')">${I18N.t("edit_ad")}</button>
                ${a.status === "approved" ? `<button class="btn btn-outline btn-sm" onclick="App.adAction(${a.id},'pause')">Pause</button><button class="btn btn-outline btn-sm" onclick="App.adAction(${a.id},'sold')">Mark Sold</button>` : ""}
                ${a.status === "paused" || a.status === "draft" ? `<button class="btn btn-outline btn-sm" onclick="App.adAction(${a.id},'resume')">Publish</button>` : ""}
                <button class="btn btn-outline btn-sm" onclick="App.adAction(${a.id},'renew')">Renew</button>
                <button class="btn btn-ghost btn-sm" style="color:var(--danger)" onclick="App.deleteAd(${a.id})">Delete</button>
              </td>
            </tr>`).join("")}
        </tbody></table></div>` : `<div class="empty-state"><h3>No advertisements yet</h3><p>Publish your first free advertisement in 1 minute.</p><a href="#post" class="btn btn-primary">${I18N.t("post_free_ad")}</a></div>`}`;
    } else if (tab === "favorites") {
      const res = await API.get("/api/listings/my/favorites");
      box.innerHTML = `<h1 style="margin:0 0 18px;font-size:24px">${I18N.t("dash_favorites")}</h1>
        ${res.listings.length ? `<div class="listings-grid">${res.listings.map((i) => UI.listingCard(i, this.state.locations)).join("")}</div>` : `<div class="empty-state"><h3>${UI.esc(I18N.t("no_favorites"))}</h3></div>`}`;
    } else if (tab === "saved-searches") {
      const res = await API.get("/api/searches");
      box.innerHTML = `<h1 style="margin:0 0 18px;font-size:24px">${I18N.t("saved_searches")}</h1>
        ${res.searches.length ? `<div style="display:flex;flex-direction:column;gap:12px">${res.searches.map((s) => `
          <div class="card">
            <div style="display:flex;justify-content:space-between;gap:12px;align-items:flex-start;flex-wrap:wrap">
              <div>
                <h3 style="margin:0 0 6px">${UI.esc(s.name)}</h3>
                <div style="font-size:13px;color:var(--text-muted)">
                  ${UI.esc([s.query, s.category, s.location, s.condition].filter(Boolean).join(" · ") || I18N.t("all_listings"))}
                </div>
              </div>
              <span class="badge ${s.alert_enabled ? "badge-success" : ""}">${s.alert_enabled ? I18N.t("alerts_on") : I18N.t("alerts_off")}</span>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:14px">
              <button class="btn btn-dark btn-sm" onclick="App.runSavedSearch(${s.id})">${I18N.t("run_search")}</button>
              <button class="btn btn-outline btn-sm" onclick="App.toggleSavedSearchAlert(${s.id}, ${s.alert_enabled ? "false" : "true"})">${s.alert_enabled ? I18N.t("disable_alerts") : I18N.t("enable_alerts")}</button>
              <button class="btn btn-ghost btn-sm" style="color:var(--danger)" onclick="App.deleteSavedSearch(${s.id})">${I18N.t("delete")}</button>
            </div>
          </div>`).join("")}</div>` : `<div class="empty-state"><h3>${I18N.t("no_saved_searches")}</h3></div>`}`;
    } else if (tab === "messages") {
      return this.viewMessages(box);
    } else if (tab === "notifications") {
      const res = await API.get("/api/auth/notifications");
      await API.post("/api/auth/notifications/read");
      box.innerHTML = `<h1 style="margin:0 0 18px;font-size:24px">${I18N.t("dash_notifications")}</h1>
        <div class="card">${res.notifications.length ? res.notifications.map((n) => `<div style="padding:12px 0;border-bottom:1px solid var(--border)"><div style="font-weight:600">${UI.esc(I18N.lang === "ar" ? n.title_ar : n.title_en)}</div><div style="font-size:13px;color:var(--text-secondary)">${UI.esc(I18N.lang === "ar" ? n.body_ar : n.body_en)}</div></div>`).join("") : "<p style='color:var(--text-muted)'>No notifications.</p>"}</div>`;
    } else if (tab === "profile") {
      const u = this.state.user;
      box.innerHTML = `<div class="card"><h2 style="margin:0 0 16px">${I18N.t("dash_profile")}</h2>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;padding:12px;margin-bottom:16px;border:1px solid var(--border);border-radius:var(--radius-sm)">
          <div>
            <div style="font-weight:600">${I18N.t("email_verification")}</div>
            <div style="font-size:13px;color:var(--text-muted)">${u.email_verified ? I18N.t("email_verified") : I18N.t("email_not_verified")}</div>
          </div>
          ${u.email_verified ? `<span class="badge badge-success">${I18N.t("verified")}</span>` : `<button class="btn btn-outline btn-sm" id="btn-resend-verification">${I18N.t("resend_verification")}</button>`}
        </div>
        <form id="prof-form">
          <div class="form-group">
            <label class="form-label">${I18N.t("avatar")}</label>
            ${u.avatar_url ? `<img src="${UI.esc(u.avatar_url)}" alt="" style="width:72px;height:72px;object-fit:cover;border-radius:50%;display:block;margin-bottom:10px" />` : ""}
            <input type="file" class="form-control" id="p-avatar" accept="image/*" />
          </div>
          <div class="form-group"><label class="form-label">${I18N.t("full_name")}</label><input class="form-control" id="p-name" value="${UI.esc(u.full_name)}" /></div>
          <div class="form-group"><label class="form-label">${I18N.t("phone")}</label><input class="form-control" id="p-phone" value="${UI.esc(u.phone)}" /></div>
          <div class="form-group"><label class="form-label">${I18N.t("bio")}</label><textarea class="form-control" id="p-bio">${UI.esc(u.bio)}</textarea></div>
          <div class="form-group">
            <label class="form-label">${I18N.t("account_type")}</label>
            <select class="form-control" id="p-account-type">
              <option value="individual" ${u.account_type !== "business" ? "selected" : ""}>${I18N.t("individual")}</option>
              <option value="business" ${u.account_type === "business" ? "selected" : ""}>${I18N.t("business")}</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">${I18N.t("location")}</label>
            <select class="form-control" id="p-location">
              ${this.state.locations.map((l) => `<option value="${l.slug}" ${l.slug === u.location ? "selected" : ""}>${UI.esc(I18N.lang === "ar" ? l.ar : l.en)}</option>`).join("")}
            </select>
          </div>
          <div class="form-group" style="display:flex;flex-direction:column;gap:8px">
            <label style="display:flex;align-items:center;gap:8px"><input type="checkbox" id="p-profile-visible" ${u.profile_visible !== 0 ? "checked" : ""} /> ${I18N.t("show_profile_public")}</label>
            <label style="display:flex;align-items:center;gap:8px"><input type="checkbox" id="p-show-phone" ${u.show_phone_public !== 0 ? "checked" : ""} /> ${I18N.t("show_phone_public_profile")}</label>
          </div>
          <button type="submit" class="btn btn-dark">${I18N.t("save_changes")}</button>
        </form></div>`;
      const resendBtn = document.getElementById("btn-resend-verification");
      if (resendBtn) {
        resendBtn.onclick = async () => {
          resendBtn.disabled = true;
          try {
            const r = await API.post("/api/auth/resend-verification");
            UI.toast(r.verified ? I18N.t("verification_already") : I18N.t("verification_sent"));
            if (r.verified) {
              u.email_verified = true;
              this.viewDashboard(document.getElementById("app-root"), "profile");
            }
          } catch (err) {
            UI.toast(err.message);
          } finally {
            resendBtn.disabled = false;
          }
        };
      }
      document.getElementById("prof-form").onsubmit = async (e) => {
        e.preventDefault();
        try {
          let avatarUrl = this.state.user.avatar_url || "";
          const avatarFile = document.getElementById("p-avatar").files[0];
          if (avatarFile) {
            const formData = new FormData();
            formData.append("file", avatarFile);
            const avatarRes = await API.post("/api/auth/avatar", formData);
            avatarUrl = avatarRes.avatar_url;
          }
          const r = await API.put("/api/auth/profile", {
            full_name: document.getElementById("p-name").value,
            phone: document.getElementById("p-phone").value,
            bio: document.getElementById("p-bio").value,
            location: document.getElementById("p-location").value,
            account_type: document.getElementById("p-account-type").value,
            profile_visible: document.getElementById("p-profile-visible").checked,
            show_phone_public: document.getElementById("p-show-phone").checked,
          });
          this.state.user = { ...r.user, avatar_url: avatarUrl };
          this.renderChrome();
          UI.toast(I18N.t("profile_updated"));
        } catch (err) {
          UI.toast(err.message);
        }
      };
    } else if (tab === "security") {
      box.innerHTML = `<div class="card"><h2 style="margin:0 0 16px">${I18N.t("dash_security")}</h2>
        <form id="sec-form">
          <div class="form-group"><label class="form-label">Current Password</label><input type="password" class="form-control" id="s-cur" required /></div>
          <div class="form-group"><label class="form-label">New Password</label><input type="password" class="form-control" id="s-new" required minlength="6" /></div>
          <button type="submit" class="btn btn-dark">Update Password</button>
        </form></div>
        <div class="card" style="margin-top:16px;border-color:var(--danger)">
          <h2 style="margin:0 0 8px;color:var(--danger)">${I18N.t("delete_account")}</h2>
          <p style="margin:0 0 16px;color:var(--text-muted);font-size:14px">${I18N.t("delete_account_desc")}</p>
          <form id="delete-account-form">
            <div class="form-group"><label class="form-label">${I18N.t("password")}</label><input type="password" class="form-control" id="d-password" required /></div>
            <div class="form-group"><label class="form-label">${I18N.t("type_delete")}</label><input class="form-control" id="d-confirm" placeholder="DELETE" required /></div>
            <button type="submit" class="btn btn-danger">${I18N.t("delete_account")}</button>
          </form>
        </div>`;
      document.getElementById("sec-form").onsubmit = async (e) => {
        e.preventDefault();
        try {
          await API.post("/api/auth/change-password", {
            current_password: document.getElementById("s-cur").value,
            new_password: document.getElementById("s-new").value,
          });
          UI.toast("Password updated.");
          e.target.reset();
        } catch (err) { UI.toast(err.message); }
      };
      document.getElementById("delete-account-form").onsubmit = async (e) => {
        e.preventDefault();
        const confirmation = document.getElementById("d-confirm").value;
        if (confirmation.trim().toUpperCase() !== "DELETE") {
          UI.toast(I18N.t("delete_confirmation_required"));
          return;
        }
        try {
          await API.post("/api/auth/delete-account", {
            current_password: document.getElementById("d-password").value,
            confirmation,
          });
          API.setToken("");
          this.state.user = null;
          this.renderChrome();
          UI.toast(I18N.t("account_deleted"));
          this.go("#home");
        } catch (err) {
          UI.toast(err.message);
        }
      };
    }
  },

  async adAction(id, action) {
    await API.post(`/api/listings/${id}/status?action=${action}`);
    UI.toast(`Listing updated (${action}).`);
    this.viewDashboard(document.getElementById("app-root"), "my-ads");
  },
  async deleteAd(id) {
    await API.del(`/api/listings/${id}`);
    UI.toast("Listing deleted.");
    this.viewDashboard(document.getElementById("app-root"), "my-ads");
  },

  async viewAdmin(root, tab) {
    const u = this.state.user;
    if (!u || !["admin", "super_admin"].includes(u.role)) {
      return this.go("#admin-login");
    }
    const tabs = [
      ["overview", "Overview"],
      ["users", "User Management"],
      ["listings", "Advertisements"],
      ["categories", "Categories & CMS"],
      ["reports", "Reports"],
      ["analytics", "Analytics"],
      ["settings", "Super Admin Settings"],
      ["audit", "Audit Log"],
    ];
    root.innerHTML = `
      <div class="container">
        <div class="panel-layout">
          <aside class="card" style="padding:14px;align-self:start">
            <div style="padding:8px 10px 14px;border-bottom:1px solid var(--border);margin-bottom:8px">
              <div style="font-weight:700">SUPER ADMIN</div>
              <div style="font-size:12px;color:var(--text-muted)">${UI.esc(u.email)}</div>
            </div>
            <div class="panel-nav">
              ${tabs.map(([k, lbl]) => `<button class="${tab === k ? "active" : ""}" onclick="App.go('#admin?tab=${k}')">${lbl}</button>`).join("")}
            </div>
          </aside>
          <div id="admin-content"></div>
        </div>
      </div>`;

    const box = document.getElementById("admin-content");
    if (tab === "overview") {
      const ov = await API.get("/api/admin/overview");
      const k = ov.kpis;
      box.innerHTML = `
        <h1 style="margin:0 0 18px;font-size:24px">Platform Overview</h1>
        <div class="kpi-grid">
          <div class="kpi-card"><div class="kpi-label">Registered Users</div><div class="kpi-value">${k.total_users}</div></div>
          <div class="kpi-card"><div class="kpi-label">New Today</div><div class="kpi-value">${k.new_registrations_today}</div></div>
          <div class="kpi-card"><div class="kpi-label">Total Ads</div><div class="kpi-value">${k.total_ads}</div></div>
          <div class="kpi-card"><div class="kpi-label">Pending Review</div><div class="kpi-value">${k.pending_ads}</div></div>
          <div class="kpi-card"><div class="kpi-label">Approved Ads</div><div class="kpi-value">${k.approved_ads}</div></div>
          <div class="kpi-card"><div class="kpi-label">Open Reports</div><div class="kpi-value">${k.reported_ads}</div></div>
          <div class="kpi-card"><div class="kpi-label">Daily Visitors</div><div class="kpi-value">${k.daily_visitors}</div></div>
          <div class="kpi-card"><div class="kpi-label">Total Ad Views</div><div class="kpi-value">${k.total_ad_views}</div></div>
        </div>
        <div class="card">
          <h3 style="margin:0 0 12px;font-size:16px">Recent Platform Activity</h3>
          <div class="table-wrap"><table><thead><tr><th>Actor</th><th>Action</th><th>Target</th><th>Details</th><th>Time</th></tr></thead><tbody>
            ${ov.recent_activity.map((a) => `<tr><td>${UI.esc(a.actor_email)}</td><td>${UI.esc(a.action)}</td><td>${UI.esc(a.target_type)} #${UI.esc(a.target_id)}</td><td>${UI.esc(a.details)}</td><td>${UI.formatDate(a.created_at)}</td></tr>`).join("")}
          </tbody></table></div>
        </div>`;
    } else if (tab === "users") {
      const res = await API.get("/api/admin/users");
      box.innerHTML = `<h1 style="margin:0 0 18px;font-size:24px">User Management</h1>
        <div class="table-wrap"><table><thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Ads</th><th>Actions</th></tr></thead><tbody>
          ${res.users.map((usr) => `
            <tr>
              <td>${UI.esc(usr.full_name)} ${usr.is_verified ? `<span class="badge badge-success">Verified</span>` : ""}</td>
              <td>${UI.esc(usr.email)}</td>
              <td>${UI.esc(usr.role)}</td>
              <td><span class="badge">${UI.esc(usr.status)}</span></td>
              <td>${usr.ads_count}</td>
              <td style="display:flex;gap:6px;flex-wrap:wrap">
                <button class="btn btn-outline btn-sm" onclick="App.adminUserVerify(${usr.id}, ${!usr.is_verified})">${usr.is_verified ? "Unverify" : "Verify"}</button>
                ${usr.status === "active" ? `<button class="btn btn-outline btn-sm" onclick="App.adminUserStatus(${usr.id},'suspended')">Suspend</button>` : `<button class="btn btn-outline btn-sm" onclick="App.adminUserStatus(${usr.id},'active')">Activate</button>`}
                <button class="btn btn-ghost btn-sm" style="color:var(--danger)" onclick="App.adminUserStatus(${usr.id},'banned')">Ban</button>
              </td>
            </tr>`).join("")}
        </tbody></table></div>`;
    } else if (tab === "listings") {
      const res = await API.get("/api/admin/listings");
      box.innerHTML = `<h1 style="margin:0 0 18px;font-size:24px">Advertisement Management</h1>
        <div class="table-wrap"><table><thead><tr><th>Title</th><th>Category</th><th>Seller</th><th>Status</th><th>Actions</th></tr></thead><tbody>
          ${res.listings.map((ad) => `
            <tr>
              <td><a href="#listing/${ad.id}" style="font-weight:600">${UI.esc(ad.title)}</a> ${ad.is_featured ? `<span class="badge badge-featured">Featured</span>` : ""}</td>
              <td>${UI.esc(ad.category_name_en)}</td>
              <td>${UI.esc(ad.seller_name)}</td>
              <td><span class="badge">${UI.esc(ad.status)}</span></td>
              <td style="display:flex;gap:6px;flex-wrap:wrap">
                <button class="btn btn-outline btn-sm" onclick="App.adminModAd(${ad.id},'approve')">Approve</button>
                <button class="btn btn-outline btn-sm" onclick="App.adminModAd(${ad.id},'reject')">Reject</button>
                <button class="btn btn-outline btn-sm" onclick="App.adminModAd(${ad.id},'${ad.is_featured ? "unfeature" : "feature"}')">${ad.is_featured ? "Unfeature" : "Feature"}</button>
                <button class="btn btn-ghost btn-sm" style="color:var(--danger)" onclick="App.adminModAd(${ad.id},'remove')">Remove</button>
              </td>
            </tr>`).join("")}
        </tbody></table></div>`;
    } else if (tab === "categories") {
      const cats = await API.get("/api/categories?include_inactive=true");
      box.innerHTML = `<h1 style="margin:0 0 18px;font-size:24px">Categories & Announcements</h1>
        <div class="card" style="margin-bottom:20px">
          <h3 style="margin:0 0 12px">Add Category</h3>
          <form id="add-cat-form" style="display:grid;grid-template-columns:1fr 1fr auto;gap:10px">
            <input class="form-control" id="nc-en" placeholder="English Name" required />
            <input class="form-control" id="nc-ar" placeholder="Arabic Name" required />
            <button class="btn btn-dark" type="submit">Add</button>
          </form>
        </div>
        <div class="card" style="margin-bottom:20px">
          <h3 style="margin:0 0 12px">Publish Website Announcement</h3>
          <form id="add-ann-form" style="display:grid;gap:10px">
            <input class="form-control" id="na-ten" placeholder="Title (EN)" required />
            <input class="form-control" id="na-tar" placeholder="Title (AR)" required />
            <input class="form-control" id="na-ben" placeholder="Message (EN)" required />
            <input class="form-control" id="na-bar" placeholder="Message (AR)" required />
            <button class="btn btn-primary" type="submit">Publish Announcement</button>
          </form>
        </div>
        <div class="table-wrap"><table><thead><tr><th>Name (EN)</th><th>Name (AR)</th><th>Ads</th><th>Status</th></tr></thead><tbody>
          ${cats.categories.map((c) => `<tr><td>${UI.esc(c.name_en)}</td><td>${UI.esc(c.name_ar)}</td><td>${c.listings_count}</td><td>${c.is_active ? "Active" : "Inactive"}</td></tr>`).join("")}
        </tbody></table></div>`;
      document.getElementById("add-cat-form").onsubmit = async (e) => {
        e.preventDefault();
        await API.post("/api/admin/categories", { name_en: document.getElementById("nc-en").value, name_ar: document.getElementById("nc-ar").value });
        this.state.categories = (await API.get("/api/categories")).categories;
        UI.toast("Category added.");
        this.viewAdmin(root, "categories");
      };
      document.getElementById("add-ann-form").onsubmit = async (e) => {
        e.preventDefault();
        await API.post("/api/admin/announcements", {
          title_en: document.getElementById("na-ten").value,
          title_ar: document.getElementById("na-tar").value,
          body_en: document.getElementById("na-ben").value,
          body_ar: document.getElementById("na-bar").value,
        });
        UI.toast("Announcement published.");
        this.init();
      };
    } else if (tab === "reports") {
      const res = await API.get("/api/admin/reports");
      box.innerHTML = `<h1 style="margin:0 0 18px;font-size:24px">Report Management</h1>
        <div class="table-wrap"><table><thead><tr><th>Listing</th><th>Reason</th><th>Status</th><th>Action</th></tr></thead><tbody>
          ${res.reports.map((r) => `
            <tr>
              <td><a href="#listing/${r.listing_id}">${UI.esc(r.listing_title || ("#" + r.listing_id))}</a></td>
              <td>${UI.esc(r.reason)}</td>
              <td><span class="badge">${UI.esc(r.status)}</span></td>
              <td><button class="btn btn-outline btn-sm" onclick="App.resolveReport(${r.id},'resolved')">Resolve</button> <button class="btn btn-ghost btn-sm" onclick="App.resolveReport(${r.id},'dismissed')">Dismiss</button></td>
            </tr>`).join("")}
        </tbody></table></div>`;
    } else if (tab === "analytics") {
      const an = await API.get("/api/admin/analytics");
      box.innerHTML = `<h1 style="margin:0 0 18px;font-size:24px">Platform Analytics</h1>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px">
          <div class="card"><h3 style="margin:0 0 12px">Popular Locations</h3>${an.popular_locations.map((l) => `<div style="display:flex;justify-content:space-between;padding:6px 0;border-bottom:1px solid var(--border)"><span>${UI.esc(l.location)}</span><strong>${l.ads_count}</strong></div>`).join("") || "<p>No data yet.</p>"}</div>
          <div class="card"><h3 style="margin:0 0 12px">Device Statistics</h3>${an.device_stats.map((d) => `<div style="display:flex;justify-content:space-between;padding:6px 0;border-bottom:1px solid var(--border)"><span>${UI.esc(d.device_type)}</span><strong>${d.hits}</strong></div>`).join("") || "<p>No data yet.</p>"}</div>
        </div>`;
    } else if (tab === "settings") {
      const res = await API.get("/api/admin/settings");
      const s = res.settings;
      box.innerHTML = `<div class="card"><h1 style="margin:0 0 18px;font-size:24px">Super Admin Settings</h1>
        <form id="adm-set-form">
          <div class="form-group"><label class="form-label">Website Name (EN)</label><input class="form-control" id="st-name" value="${UI.esc(s.site_name || "")}" /></div>
          <div class="form-group"><label class="form-label">Accent Color</label><input class="form-control" id="st-color" value="${UI.esc(s.accent_color || "#C8102E")}" /></div>
          <div class="form-group"><label class="form-label">Ad Expiry (Days)</label><input type="number" class="form-control" id="st-exp" value="${UI.esc(s.ad_expiry_days || "30")}" /></div>
          <div class="form-group">
            <label class="form-label">Moderation Mode</label>
            <select class="form-control" id="st-mod">
              <option value="auto_approve" ${s.moderation_mode === "auto_approve" ? "selected" : ""}>Auto-approve (with safety filter)</option>
              <option value="manual_review" ${s.moderation_mode === "manual_review" ? "selected" : ""}>Manual Admin Review Required</option>
            </select>
          </div>
          <button type="submit" class="btn btn-dark">Save Settings</button>
        </form></div>`;
      document.getElementById("adm-set-form").onsubmit = async (e) => {
        e.preventDefault();
        await API.put("/api/admin/settings", {
          site_name: document.getElementById("st-name").value,
          accent_color: document.getElementById("st-color").value,
          ad_expiry_days: document.getElementById("st-exp").value,
          moderation_mode: document.getElementById("st-mod").value,
        });
        UI.toast("Platform settings saved.");
        this.init();
      };
    } else if (tab === "audit") {
      const res = await API.get("/api/admin/audit-logs");
      box.innerHTML = `<h1 style="margin:0 0 18px;font-size:24px">Security Audit Log</h1>
        <div class="table-wrap"><table><thead><tr><th>Actor</th><th>Action</th><th>Target</th><th>Details</th><th>Date</th></tr></thead><tbody>
          ${res.audit_logs.map((l) => `<tr><td>${UI.esc(l.actor_email)}</td><td>${UI.esc(l.action)}</td><td>${UI.esc(l.target_type)} #${UI.esc(l.target_id)}</td><td>${UI.esc(l.details)}</td><td>${UI.formatDate(l.created_at)}</td></tr>`).join("")}
        </tbody></table></div>`;
    }
  },

  async adminUserStatus(id, status) {
    await API.post(`/api/admin/users/${id}/status`, { status });
    UI.toast(`User ${status}.`);
    this.viewAdmin(document.getElementById("app-root"), "users");
  },
  async adminUserVerify(id, verified) {
    await API.post(`/api/admin/users/${id}/verify?verified=${verified}`);
    UI.toast("User verification updated.");
    this.viewAdmin(document.getElementById("app-root"), "users");
  },
  async adminModAd(id, action) {
    await API.post(`/api/admin/listings/${id}/moderate`, { action, reason: action === "reject" ? "Does not meet guidelines" : "" });
    UI.toast(`Listing ${action}.`);
    this.viewAdmin(document.getElementById("app-root"), "listings");
  },
  async resolveReport(id, status) {
    await API.post(`/api/admin/reports/${id}/resolve`, { status, admin_note: "Reviewed by admin" });
    UI.toast(`Report ${status}.`);
    this.viewAdmin(document.getElementById("app-root"), "reports");
  },

  viewStaticPage(root, slug) {
    const p = this.state.pages[slug];
    if (!p) return this.viewHome(root);
    root.innerHTML = `
      <div class="container section">
        <div class="card" style="max-width:760px;margin:0 auto">
          <h1 style="margin:0 0 16px">${UI.esc(I18N.lang === "ar" ? p.title_ar : p.title_en)}</h1>
          <p style="white-space:pre-line;color:var(--text-secondary);line-height:1.7">${UI.esc(I18N.lang === "ar" ? p.content_ar : p.content_en)}</p>
        </div>
      </div>`;
  },
};

document.addEventListener("DOMContentLoaded", () => App.init());
