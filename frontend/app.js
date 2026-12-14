/* App PWA BQ87 — 40 Anos (Offline-First + /api/sync) */

const STORAGE_KEYS = {
  TOKEN: "bq87_token_v1",
  SNAPSHOT: "bq87_snapshot_v1",
  QUEUE: "bq87_sync_queue_v1",
  FAVORITES: "bq87_favorites_v1",
  CLIENT_ID: "bq87_client_id_v1"
};

const state = {
  snapshot: null,
  favorites: new Set(),
  queue: [],
  deferredPrompt: null
};

function getClientId() {
  let cid = localStorage.getItem(STORAGE_KEYS.CLIENT_ID);
  if (!cid) {
    cid = "web-" + Math.random().toString(36).slice(2, 10);
    localStorage.setItem(STORAGE_KEYS.CLIENT_ID, cid);
  }
  return cid;
}

function normalizeText(value) {
  return String(value || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();
}

function escapeHtml(value) {
  return String(value || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function loadLocalState() {
  try {
    const rawFavs = localStorage.getItem(STORAGE_KEYS.FAVORITES);
    state.favorites = new Set(rawFavs ? JSON.parse(rawFavs) : []);
  } catch {
    state.favorites = new Set();
  }

  try {
    const rawQueue = localStorage.getItem(STORAGE_KEYS.QUEUE);
    state.queue = rawQueue ? JSON.parse(rawQueue) : [];
  } catch {
    state.queue = [];
  }

  try {
    const rawSnap = localStorage.getItem(STORAGE_KEYS.SNAPSHOT);
    state.snapshot = rawSnap ? JSON.parse(rawSnap) : null;
  } catch {
    state.snapshot = null;
  }
}

function saveFavorites() {
  localStorage.setItem(STORAGE_KEYS.FAVORITES, JSON.stringify([...state.favorites]));
}

function saveQueue() {
  localStorage.setItem(STORAGE_KEYS.QUEUE, JSON.stringify(state.queue));
}

function saveSnapshot(data) {
  state.snapshot = data;
  localStorage.setItem(STORAGE_KEYS.SNAPSHOT, JSON.stringify(data));
}

function updateNetworkBadge() {
  const badge = document.getElementById("netStatus");
  if (!badge) return;
  if (navigator.onLine) {
    badge.textContent = "Online";
    badge.classList.remove("offline");
  } else {
    badge.textContent = "Offline (Cache)";
    badge.classList.add("offline");
  }
}

function showGate(msg = "") {
  document.getElementById("pinGate").classList.remove("hidden");
  document.getElementById("appShell").classList.add("hidden");
  document.getElementById("pinError").textContent = msg;
}

function showApp() {
  document.getElementById("pinGate").classList.add("hidden");
  document.getElementById("appShell").classList.remove("hidden");
}

function buildAuthHeaders() {
  const headers = { "Content-Type": "application/json" };
  const token = localStorage.getItem(STORAGE_KEYS.TOKEN);
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  return headers;
}

async function runSync() {
  const syncInfo = document.getElementById("syncInfo");
  if (!navigator.onLine) {
    syncInfo.textContent = `Offline • ${state.queue.length} pendência(s) na fila`;
    return;
  }

  syncInfo.textContent = "Sincronizando...";
  const pendingActions = [...state.queue];
  const lastSync = state.snapshot ? state.snapshot.server_time_br : null;

  try {
    const res = await fetch("/api/sync", {
      method: "POST",
      credentials: "same-origin",
      headers: buildAuthHeaders(),
      body: JSON.stringify({
        client_id: getClientId(),
        last_sync: lastSync,
        actions: pendingActions
      })
    });

    if (res.status === 401) {
      localStorage.removeItem(STORAGE_KEYS.TOKEN);
      showGate("Sessão expirada. Informe o PIN da turma novamente.");
      return;
    }

    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }

    const data = await res.json();
    if (pendingActions.length > 0) {
      state.queue = state.queue.slice(pendingActions.length);
      saveQueue();
    }
    saveSnapshot(data);
    renderAll();
    const hora = (data.server_time_br || "").slice(11, 16);
    syncInfo.textContent = `Atualizado ${hora} BRT`;
  } catch (err) {
    if (state.snapshot) {
      syncInfo.textContent = "Usando cache local";
    } else {
      syncInfo.textContent = "Falha de conexão";
    }
  }
}

function renderAll() {
  if (!state.snapshot) return;
  renderStats(state.snapshot.stats || {});
  populateLocalidades(state.snapshot.members || []);
  applyMemberFilters();
  renderTimeline(state.snapshot.milestones || []);
  renderStories(state.snapshot.stories || []);
  renderMemorial(state.snapshot.members || []);
  updateDriveLinks(state.snapshot.drive_links || {});
}

function updateDriveLinks(links) {
  const v = document.getElementById("driveVideoLink");
  const f = document.getElementById("driveFolderLink");
  if (v && links.video_30_anos) v.href = links.video_30_anos;
  if (f && links.pasta_drive) f.href = links.pasta_drive;
}

function renderStats(stats) {
  const grid = document.getElementById("kpiGrid");
  if (!grid) return;
  const cards = [
    { val: stats.total || 0, label: "Irmãos Catalogados" },
    { val: `${stats.bq || 0} / ${stats.pqd || 0}`, label: "Barbacena / PQD" },
    { val: stats.militar || 0, label: "Oficiais / FFAA" },
    { val: stats.civil || 0, label: "Lideranças Civis" },
    { val: stats.identificados || 0, label: "Cadastros Completos" },
    { val: stats.com_foto || 0, label: "Retratos Oficiais" },
    { val: stats.com_apelido || 0, label: "Apelidos de Caserna" },
    { val: stats.falecido || 0, label: "In Memoriam" }
  ];
  grid.innerHTML = cards
    .map(
      (c) => `
      <div class="kpi-card">
        <div class="kpi-value">${escapeHtml(c.val)}</div>
        <div class="kpi-label">${escapeHtml(c.label)}</div>
      </div>`
    )
    .join("");
}

function populateLocalidades(members) {
  const list = document.getElementById("localidadesList");
  if (!list) return;
  const set = new Set();
  members.forEach((m) => {
    const loc = (m.local || m.localidade || "").trim();
    if (loc) set.add(loc);
  });
  list.innerHTML = [...set]
    .sort((a, b) => a.localeCompare(b, "pt-BR"))
    .map((loc) => `<option value="${escapeHtml(loc)}">`)
    .join("");
}

function isExterior(m) {
  const markers = [
    "londres", "washington", "pretoria", "milao", "munique", "barcelona",
    "pequim", "franca", "canada", "eua", "estados unidos", "alemanha",
    "espanha", "italia", "reino unido", "china", "vale do loire", "roma",
    "lisboa", "moscou", "exterior", "internacional"
  ];
  const txt = normalizeText(`${m.local || ""} ${m.localidade || ""}`);
  return markers.some((mk) => txt.includes(mk));
}

function getFilteredMembers() {
  const members = (state.snapshot && state.snapshot.members) || [];
  const origem = document.getElementById("filterOrigem").value;
  const status = document.getElementById("filterStatus").value;
  const meta = document.getElementById("filterMeta").value;
  const localQuery = normalizeText(document.getElementById("filterLocal").value);
  const query = normalizeText(document.getElementById("searchInput").value);

  return members.filter((m) => {
    if (origem !== "all" && (m.origem || "").toUpperCase() !== origem) return false;

    const st = normalizeText(m.status);
    if (status === "militar" && (st.includes("falecido") || !st.includes("militar"))) return false;
    if (status === "civil" && (st.includes("falecido") || st.includes("militar"))) return false;
    if (status === "falecido" && !st.includes("falecido")) return false;
    if (status === "exterior" && !isExterior(m)) return false;
    if (status === "favoritos" && !state.favorites.has(m.num)) return false;

    if (meta === "apelido" && !(m.apelido || "").trim()) return false;
    if (meta === "foto" && !(m.foto_url || "").trim()) return false;
    if (meta === "identificados" && !(m.nome || "").trim()) return false;
    if (meta === "pendentes" && (m.nome || "").trim()) return false;

    if (localQuery) {
      const locHay = normalizeText(`${m.local || ""} ${m.localidade || ""}`);
      if (!locHay.includes(localQuery)) return false;
    }

    if (query) {
      const haystack = normalizeText(
        [
          m.num, m.guerra, m.apelido, m.nome, m.posto_atual,
          m.posto, m.local, m.localidade, m.destaque, m.resumo_profissional
        ].join(" ")
      );
      if (!haystack.includes(query)) return false;
    }

    return true;
  });
}

function applyMemberFilters() {
  if (!state.snapshot) return;
  const total = (state.snapshot.members || []).length;
  const filtered = getFilteredMembers();
  document.getElementById("rosterCount").textContent = `Exibindo ${filtered.length} de ${total} integrantes`;
  document.getElementById("favoritesCount").textContent = `${state.favorites.size} favorito(s) salvo(s)`;

  const grid = document.getElementById("membersGrid");
  if (filtered.length === 0) {
    grid.innerHTML = `<div style="grid-column:1/-1; text-align:center; padding:30px; color:var(--text-muted);">Nenhum integrante encontrado com os filtros atuais.</div>`;
    return;
  }

  grid.innerHTML = filtered
    .map((m) => {
      const initials = escapeHtml((m.guerra || "??").slice(0, 2).toUpperCase());
      const avatar = m.foto_url
        ? `<img src="${escapeHtml(m.foto_url)}" alt="${escapeHtml(m.guerra)}" class="member-avatar" loading="lazy">`
        : `<div class="member-initials">${initials}</div>`;
      const apelidoHtml = m.apelido
        ? `<span class="member-apelido">“${escapeHtml(m.apelido)}”</span>`
        : "";
      const st = normalizeText(m.status);
      let statusBadge = `<span class="badge-pill badge-civil">Civil</span>`;
      if (st.includes("falecido")) statusBadge = `<span class="badge-pill badge-falecido">In Memoriam</span>`;
      else if (st.includes("militar")) statusBadge = `<span class="badge-pill badge-militar">Militar</span>`;

      const origBadge = (m.origem || "").toUpperCase() === "PQD"
        ? `<span class="badge-pill badge-pqd">PQD</span>`
        : `<span class="badge-pill badge-bq">BQ</span>`;

      const isFav = state.favorites.has(m.num);
      const localTxt = m.localidade || m.local || "";

      return `
      <article class="member-card" data-num="${escapeHtml(m.num)}">
        <div class="member-head">
          ${avatar}
          <div style="min-width:0; flex:1;">
            <div class="member-num-row">
              <span class="member-num">${escapeHtml(m.num)}</span>
              <button type="button" class="fav-btn ${isFav ? "active" : ""}" data-fav="${escapeHtml(m.num)}" title="Favoritar integrante">${isFav ? "★" : "☆"}</button>
            </div>
            <div class="member-guerra">${escapeHtml(m.guerra)} ${apelidoHtml}</div>
            <div class="member-nome">${m.nome ? escapeHtml(m.nome) : '<span style="color:#64748b;font-style:italic;">A complementar</span>'}</div>
          </div>
        </div>
        <div class="member-badges">${origBadge}${statusBadge}</div>
        <div class="member-posto">${escapeHtml(m.posto_atual || m.posto || "Cadastro em atualização")}</div>
        ${localTxt ? `<div class="member-local">📍 ${escapeHtml(localTxt)}</div>` : ""}
      </article>`;
    })
    .join("");
}

function toggleFavorite(num) {
  const added = !state.favorites.has(num);
  if (added) state.favorites.add(num);
  else state.favorites.delete(num);
  saveFavorites();

  state.queue.push({
    type: "toggle_favorite",
    payload: { num, favorite: added }
  });
  saveQueue();
  applyMemberFilters();
  runSync();
}

function openMemberModal(num) {
  const members = (state.snapshot && state.snapshot.members) || [];
  const m = members.find((item) => item.num === num);
  if (!m) return;

  const avatar = m.foto_url
    ? `<img src="${escapeHtml(m.foto_url)}" alt="${escapeHtml(m.guerra)}" style="width:92px;height:92px;border-radius:50%;object-fit:cover;border:3px solid var(--fab-gold);">`
    : `<div class="member-initials" style="width:92px;height:92px;font-size:1.5rem;">${escapeHtml((m.guerra || "??").slice(0, 2).toUpperCase())}</div>`;

  const socialBtn = m.linkedin
    ? `<a href="${escapeHtml(m.linkedin)}" target="_blank" rel="noopener" class="btn-secondary" style="margin-top:12px;">Abrir Perfil Externo</a>`
    : "";

  document.getElementById("memberModalBody").innerHTML = `
    <div style="display:flex; gap:16px; align-items:center; flex-wrap:wrap; margin-bottom:16px;">
      ${avatar}
      <div>
        <div style="color:var(--fab-gold); font-weight:700; font-size:0.9rem;">${escapeHtml(m.num)} • ${escapeHtml(m.origem)}</div>
        <h2 id="modalTitle" style="font-family:'Cinzel',serif; color:#fff;">${escapeHtml(m.guerra)} ${m.apelido ? `<span style="color:var(--fab-gold-light); font-style:italic; font-size:1rem;">(“${escapeHtml(m.apelido)}”)</span>` : ""}</h2>
        <div style="color:var(--fab-gold-light); font-weight:600;">${escapeHtml(m.nome || "Nome completo em apuração")}</div>
      </div>
    </div>
    <p style="margin-bottom:10px;"><strong>Situação / Carreira:</strong> ${escapeHtml(m.posto_atual || m.posto || m.status)}</p>
    ${m.posto && m.posto !== m.posto_atual ? `<p style="margin-bottom:10px;"><strong>Função / Cargo:</strong> ${escapeHtml(m.posto)}</p>` : ""}
    ${(m.localidade || m.local) ? `<p style="margin-bottom:10px;"><strong>Localidade:</strong> ${escapeHtml(m.localidade || m.local)}</p>` : ""}
    ${m.destaque ? `<p style="margin-bottom:10px; color:#cbd5e1;"><strong>Destaque:</strong> ${escapeHtml(m.destaque)}</p>` : ""}
    ${m.resumo_profissional ? `<p style="color:#cbd5e1; background:rgba(8,15,29,0.7); padding:12px; border-radius:8px; border:1px solid var(--border-subtle);">${escapeHtml(m.resumo_profissional)}</p>` : ""}
    ${socialBtn}
  `;
  document.getElementById("memberModal").classList.remove("hidden");
}

function renderTimeline(milestones) {
  const container = document.getElementById("timelineList");
  if (!container) return;
  container.innerHTML = milestones
    .map(
      (ms) => `
      <div class="timeline-item">
        <div>
          <span class="bio-badge">${escapeHtml(ms.badge)}</span>
          <div class="timeline-year">${escapeHtml(ms.ano)} • ${escapeHtml(ms.titulo)}</div>
          <p style="font-size:0.86rem; color:#cbd5e1; margin-top:6px;">${escapeHtml(ms.descricao)}</p>
        </div>
        ${ms.foto_url ? `<img src="${escapeHtml(ms.foto_url)}" alt="${escapeHtml(ms.titulo)}" class="timeline-thumb" data-lightbox="${escapeHtml(ms.foto_url)}" data-caption="${escapeHtml(ms.ano + ' — ' + ms.titulo)}" loading="lazy">` : ""}
      </div>`
    )
    .join("");
}

function renderStories(stories) {
  const container = document.getElementById("storiesGrid");
  if (!container) return;
  container.innerHTML = stories
    .map(
      (st) => `
      <article class="story-card">
        <div>
          <span class="bio-badge">${escapeHtml(st.badge)}</span>
          <h3>${escapeHtml(st.titulo)}</h3>
          <div class="story-meta">Por ${escapeHtml(st.autor)} • ${escapeHtml(st.periodo)}</div>
        </div>
        <p style="font-size:0.85rem; color:#cbd5e1;">${escapeHtml(st.conteudo)}</p>
        ${st.citacao ? `<div class="quote-banner" style="margin:4px 0;">“${escapeHtml(st.citacao)}”</div>` : ""}
        <div style="font-size:0.76rem; color:var(--fab-cyan); margin-top:auto;">${escapeHtml(st.tag)}</div>
      </article>`
    )
    .join("");
}

function renderMemorial(members) {
  const list = members.filter((m) => normalizeText(m.status).includes("falecido"));
  document.getElementById("memorialCount").textContent = String(list.length);
  document.getElementById("memorialList").innerHTML = list
    .map(
      (m) => `
      <article class="member-card" data-num="${escapeHtml(m.num)}">
        <div class="member-head">
          <div class="member-initials">${escapeHtml((m.guerra || "??").slice(0, 2).toUpperCase())}</div>
          <div>
            <div class="member-num">${escapeHtml(m.num)} • ${escapeHtml(m.origem)}</div>
            <div class="member-guerra">${escapeHtml(m.guerra)}</div>
            <div class="member-nome">${escapeHtml(m.nome || "Registro em consolidação")}</div>
          </div>
        </div>
        <div class="member-posto">${escapeHtml(m.destaque || m.posto_atual || "Memória eternizada na Turma BQ87 / Pégasus 90")}</div>
      </article>`
    )
    .join("");
}

function openLightbox(src, caption) {
  document.getElementById("lightboxImg").src = src;
  document.getElementById("lightboxCaption").textContent = caption || "";
  document.getElementById("lightboxModal").classList.remove("hidden");
}

function setupEventListeners() {
  document.getElementById("pinForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const pin = document.getElementById("pinInput").value.trim();
    const errEl = document.getElementById("pinError");
    errEl.textContent = "";

    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pin })
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        errEl.textContent = data.detail || "PIN incorreto.";
        return;
      }
      const data = await res.json();
      localStorage.setItem(STORAGE_KEYS.TOKEN, data.token);
      document.getElementById("pinInput").value = "";
      showApp();
      if (state.snapshot) renderAll();
      await runSync();
    } catch {
      errEl.textContent = "Sem conexão com o servidor para validar o PIN.";
    }
  });

  document.querySelectorAll(".nav-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".nav-tab").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(btn.dataset.tab).classList.add("active");
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  });

  ["filterOrigem", "filterStatus", "filterMeta", "filterLocal", "searchInput"].forEach((id) => {
    const el = document.getElementById(id);
    const evt = el.tagName === "SELECT" ? "change" : "input";
    el.addEventListener(evt, applyMemberFilters);
  });

  document.getElementById("clearFiltersBtn").addEventListener("click", () => {
    document.getElementById("filterOrigem").value = "all";
    document.getElementById("filterStatus").value = "all";
    document.getElementById("filterMeta").value = "all";
    document.getElementById("filterLocal").value = "";
    document.getElementById("searchInput").value = "";
    applyMemberFilters();
  });

  document.getElementById("syncBtn").addEventListener("click", runSync);
  document.getElementById("printBtn").addEventListener("click", () => window.print());

  document.getElementById("logoutBtn").addEventListener("click", async () => {
    localStorage.removeItem(STORAGE_KEYS.TOKEN);
    await fetch("/api/auth/logout", { method: "POST", credentials: "same-origin" }).catch(() => {});
    showGate();
  });

  document.addEventListener("click", (e) => {
    const favBtn = e.target.closest("[data-fav]");
    if (favBtn) {
      e.stopPropagation();
      toggleFavorite(favBtn.dataset.fav);
      return;
    }

    const memberCard = e.target.closest(".member-card[data-num]");
    if (memberCard) {
      openMemberModal(memberCard.dataset.num);
      return;
    }

    const lbImg = e.target.closest("[data-lightbox]");
    if (lbImg) {
      openLightbox(lbImg.dataset.lightbox, lbImg.dataset.caption);
    }
  });

  document.getElementById("closeMemberModal").addEventListener("click", () => {
    document.getElementById("memberModal").classList.add("hidden");
  });
  document.getElementById("memberModal").addEventListener("click", (e) => {
    if (e.target.id === "memberModal") e.target.classList.add("hidden");
  });

  document.getElementById("closeLightbox").addEventListener("click", () => {
    document.getElementById("lightboxModal").classList.add("hidden");
  });
  document.getElementById("lightboxModal").addEventListener("click", (e) => {
    if (e.target.id === "lightboxModal") e.target.classList.add("hidden");
  });

  window.addEventListener("online", () => {
    updateNetworkBadge();
    if (!document.getElementById("appShell").classList.contains("hidden")) {
      runSync();
    }
  });
  window.addEventListener("offline", updateNetworkBadge);

  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    state.deferredPrompt = e;
    document.getElementById("installBtn").classList.remove("hidden");
  });

  document.getElementById("installBtn").addEventListener("click", async () => {
    if (!state.deferredPrompt) return;
    state.deferredPrompt.prompt();
    await state.deferredPrompt.userChoice;
    state.deferredPrompt = null;
    document.getElementById("installBtn").classList.add("hidden");
  });
}

async function bootstrap() {
  loadLocalState();
  updateNetworkBadge();
  setupEventListeners();

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }

  const token = localStorage.getItem(STORAGE_KEYS.TOKEN);

  // Offline com snapshot salvo e token local -> abre em 0ms
  if (!navigator.onLine && token && state.snapshot) {
    showApp();
    renderAll();
    document.getElementById("syncInfo").textContent = "Modo Offline (Cache Local)";
    return;
  }

  // Online ou com cookie ativo -> se houver cache, mostra na hora e sincroniza atrás
  if (token && state.snapshot) {
    showApp();
    renderAll();
    await runSync();
    return;
  }

  // Verifica se há cookie HttpOnly válido no servidor
  try {
    const res = await fetch("/api/auth/session", {
      credentials: "same-origin",
      headers: buildAuthHeaders()
    });
    const session = await res.json();
    if (session.authenticated) {
      showApp();
      if (state.snapshot) renderAll();
      await runSync();
      return;
    }
  } catch {
    if (token && state.snapshot) {
      showApp();
      renderAll();
      return;
    }
  }

  showGate();
}

document.addEventListener("DOMContentLoaded", bootstrap);
