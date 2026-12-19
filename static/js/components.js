/* Reusable Minimalist UI Components */
window.UI = {
  esc(str) {
    if (str === null || str === undefined) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  },
  toast(msg) {
    const root = document.getElementById("toast-root");
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = msg;
    root.appendChild(el);
    setTimeout(() => el.remove(), 3500);
  },
  openModal(title, bodyHtml) {
    const root = document.getElementById("modal-root");
    root.innerHTML = `
      <div class="modal-backdrop" onclick="if(event.target===this) UI.closeModal()">
        <div class="modal-box">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px">
            <h3 style="margin:0;font-size:18px">${UI.esc(title)}</h3>
            <button class="btn-icon" onclick="UI.closeModal()" aria-label="Close">✕</button>
          </div>
          <div>${bodyHtml}</div>
        </div>
      </div>`;
  },
  closeModal() {
    document.getElementById("modal-root").innerHTML = "";
  },
  icon(name) {
    const icons = {
      car: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M5 17h14v-5l-2-5H7L5 12v5z"/><circle cx="7.5" cy="17" r="1.5"/><circle cx="16.5" cy="17" r="1.5"/></svg>',
      building: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="4" y="3" width="16" height="18" rx="2"/><path d="M9 7h1m4 0h1M9 11h1m4 0h1M9 15h1m4 0h1"/></svg>',
      home: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 10.5L12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1v-9.5z"/></svg>',
      smartphone: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="6" y="2" width="12" height="20" rx="2"/><line x1="12" y1="18" x2="12.01" y2="18"/></svg>',
      sofa: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 11V7a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v4"/><path d="M2 11h20v6H2z"/></svg>',
      briefcase: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>',
      wrench: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M14.7 6.3a4 4 0 0 0-5.4 5.4l-6 6a1.5 1.5 0 0 0 2.1 2.1l6-6a4 4 0 0 0 5.4-5.4l-2.1 2.1-2.1-2.1 2.1-2.1z"/></svg>',
      store: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 9l1-5h16l1 5"/><path d="M4 9v11h16V9"/></svg>',
      shirt: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M16 3l4 3-2 4-2-1v11H8V9l-2 1-2-4 4-3a4 4 0 0 0 8 0z"/></svg>',
      refrigerator: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="5" y="2" width="14" height="20" rx="2"/><line x1="5" y1="10" x2="19" y2="10"/></svg>',
      paw: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="7" cy="8" r="1.5"/><circle cx="12" cy="6" r="1.5"/><circle cx="17" cy="8" r="1.5"/><path d="M7 16c0-2.5 2.2-4 5-4s5 1.5 5 4-2 3-5 3-5-.5-5-3z"/></svg>',
      users: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="9" cy="8" r="3"/><path d="M3 20c0-3 2.5-5 6-5s6 2 6 5"/><circle cx="17" cy="9" r="2.5"/><path d="M16 15c2.5 0 5 1.5 5 4"/></svg>',
      book: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>',
      grid: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></svg>',
      search: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>',
      heart: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1.1-1.1a5.5 5.5 0 0 0-7.8 7.8l1.1 1.1L12 21l7.8-7.5 1.1-1.1a5.5 5.5 0 0 0-.1-7.8z"/></svg>',
    };
    return icons[name] || icons.grid;
  },
  locName(slug, locations) {
    const found = (locations || []).find((l) => l.slug === slug);
    if (!found) return slug || "Bahrain";
    return I18N.lang === "ar" ? found.ar : found.en;
  },
  formatDate(iso) {
    if (!iso) return "";
    return new Date(iso).toLocaleDateString(I18N.lang === "ar" ? "ar-BH" : "en-BH", {
      month: "short",
      day: "numeric",
    });
  },
  listingCard(item, locations) {
    const thumb = item.images && item.images.length ? item.images[0].thumb_url : "";
    const catName = I18N.lang === "ar" ? item.category_name_ar : item.category_name_en;
    const sellerLabel = item.seller_account_type === "business" ? I18N.t("business") : item.seller_name;
    const favoriteLabel = item.is_favorited ? I18N.t("saved_favorite") : I18N.t("save_favorite");
    return `
      <article class="listing-card" onclick="App.go('#listing/${item.id}')">
        <div class="listing-thumb">
          ${thumb ? `<img src="${UI.esc(thumb)}" alt="${UI.esc(item.title)}" loading="lazy" />` : UI.icon("grid")}
          ${item.is_featured ? `<span class="badge badge-featured badge-overlay">Featured</span>` : ""}
          <button type="button"
            class="favorite-toggle ${item.is_favorited ? "is-favorited" : ""}"
            onclick="event.stopPropagation(); App.toggleFavorite(this, ${item.id})"
            aria-label="${UI.esc(favoriteLabel)}"
            aria-pressed="${item.is_favorited ? "true" : "false"}"
            title="${UI.esc(favoriteLabel)}">
            ${UI.icon("heart")}
          </button>
        </div>
        <div class="listing-body">
          <div class="listing-price">${I18N.formatPrice(item.price_bhd)}</div>
          <div class="listing-title">${UI.esc(item.title)}</div>
          <div style="font-size:12px;color:var(--text-muted)">${UI.esc(catName)}</div>
          <div class="listing-meta">
            <span>${UI.esc(UI.locName(item.location, locations))}</span>
            <span>${UI.esc(sellerLabel)} · ${UI.formatDate(item.created_at)}</span>
          </div>
        </div>
      </article>`;
  },
};
