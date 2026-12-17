/* App PWA BQ87 — 40 Anos (Offline-First + /api/sync + Comentários) */

const STORAGE_KEYS = {
  TOKEN: "bq87_token_v1",
  SNAPSHOT: "bq87_snapshot_v1",
  QUEUE: "bq87_sync_queue_v1",
  FAVORITES: "bq87_favorites_v1",
  CLIENT_ID: "bq87_client_id_v1",
  AUTHOR_NAME: "bq87_author_name_v1"
};

const state = {
  snapshot: null,
  favorites: new Set(),
  queue: [],
  deferredPrompt: null,
  activeCommentMemberNum: null,
  cardEraMode: new Map()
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

function formatBrDate(isoStr) {
  if (!isoStr) return "";
  const clean = String(isoStr).trim();
  if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(clean)) {
    const [datePart, timePart] = clean.split("T");
    const [y, m, d] = datePart.split("-");
    return `${d}/${m}/${y} ${timePart.slice(0, 5)} BRT`;
  }
  return clean;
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

function getCommentCountMap() {
  const map = new Map();
  const comments = (state.snapshot && state.snapshot.comments) || [];
  comments.forEach((c) => {
    const num = c.member_num;
    if (!num) return;
    map.set(num, (map.get(num) || 0) + 1);
  });
  return map;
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
  } catch {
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
  renderCommentsTab();
  if (state.activeCommentMemberNum && !document.getElementById("commentModal").classList.contains("hidden")) {
    renderMemberCommentsList(state.activeCommentMemberNum);
  }
  updateDriveLinks(state.snapshot.drive_links || {});
}

function updateDriveLinks(links) {
  const mapping = {
    driveVideoLink: links.video_30_anos,
    driveFolderLink: links.pasta_drive,
    linkEsquadrilhaPdf: links.esquadrilha_1993_pdf,
    linkRevistaOriginal: links.revista_original_folder,
    linkIncaerPdf: links.opusculo_incaer_epcar_pdf,
    linkMsdPdf: links.almanaque_msd_2018_pdf,
    linkRevistaAeroPdf: links.revista_aeronautica_302_pdf,
    linkSumarioDoc: links.sumario_esquadrilha_1993_doc
  };
  Object.entries(mapping).forEach(([elId, href]) => {
    const el = document.getElementById(elId);
    if (el && href) el.href = href;
  });
}

function renderStats(stats) {
  const navCount = document.getElementById("navAlmanaqueCount");
  if (navCount) navCount.textContent = String(stats.total || 0);
  const tagEl = document.getElementById("almanaqueTag");
  if (tagEl) {
    tagEl.textContent = `${stats.total || 0} INTEGRANTES • ${stats.identificados || 0} IDENTIFICADOS`;
  }

  const grid = document.getElementById("kpiGrid");
  if (!grid) return;
  const cards = [
    { val: stats.total || 0, label: "Irmãos Catalogados" },
    { val: `${stats.bq || 0} / ${stats.pqd || 0}`, label: "Barbacena / PQD" },
    { val: stats.militar || 0, label: "Oficiais / FFAA" },
    { val: stats.civil || 0, label: "Lideranças Civis" },
    { val: stats.estrangeiro || 0, label: "Nações Amigas" },
    { val: stats.com_foto_1989 || 0, label: "Retratos 1989" },
    { val: stats.com_foto || 0, label: "Retratos Atuais" },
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
    const orig = (m.cidade_origem_1989 || "").trim();
    if (orig) set.add(orig);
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
    "lisboa", "moscou", "bolivia", "exterior", "internacional"
  ];
  const txt = normalizeText(`${m.local || ""} ${m.localidade || ""} ${m.cidade_origem_1989 || ""}`);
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
    if (status === "estrangeiro" && (st.includes("falecido") || !st.includes("estrangeiro"))) return false;
    if (status === "civil" && (st.includes("falecido") || st.includes("militar") || st.includes("estrangeiro"))) return false;
    if (status === "falecido" && !st.includes("falecido")) return false;
    if (status === "exterior" && !isExterior(m)) return false;
    if (status === "favoritos" && !state.favorites.has(m.num)) return false;

    if (meta === "antes_depois" && !(m.foto_url && m.foto_1989_url)) return false;
    if (meta === "foto_1989" && !(m.foto_1989_url || "").trim()) return false;
    if (meta === "foto" && !((m.foto_url || "").trim() || (m.foto_1989_url || "").trim())) return false;
    if (meta === "apelido" && !(m.apelido || "").trim()) return false;
    if (meta === "identificados" && !(m.nome || "").trim()) return false;

    if (localQuery) {
      const locHay = normalizeText(`${m.local || ""} ${m.localidade || ""} ${m.cidade_origem_1989 || ""}`);
      if (!locHay.includes(localQuery)) return false;
    }

    if (query) {
      const haystack = normalizeText(
        [
          m.num, m.guerra, m.apelido, m.nome, m.posto_atual,
          m.posto, m.local, m.localidade, m.cidade_origem_1989,
          m.destaque, m.resumo_profissional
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
  const commentCounts = getCommentCountMap();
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
      const hasAtual = Boolean((m.foto_url || "").trim());
      const has1989 = Boolean((m.foto_1989_url || "").trim());
      const hasBoth = hasAtual && has1989;
      const mode = hasBoth ? (state.cardEraMode.get(m.num) || "atual") : (hasAtual ? "atual" : "1989");
      const chosenUrl = mode === "1989" ? m.foto_1989_url : (m.foto_url || m.foto_1989_url);

      let avatar = `<div class="member-initials">${initials}</div>`;
      if (chosenUrl) {
        const is1989 = mode === "1989" || (!hasAtual && has1989);
        avatar = `
          <div class="avatar-wrap">
            <img src="${escapeHtml(chosenUrl)}" alt="${escapeHtml(m.guerra)}" class="member-avatar" loading="lazy">
            <span class="avatar-era-pill ${is1989 ? "era-1989" : "era-atual"}">${is1989 ? "1989" : "Atual"}</span>
          </div>`;
      }

      const apelidoHtml = m.apelido
        ? `<span class="member-apelido">“${escapeHtml(m.apelido)}”</span>`
        : "";
      const st = normalizeText(m.status);
      let statusBadge = `<span class="badge-pill badge-civil">Civil</span>`;
      if (st.includes("falecido")) statusBadge = `<span class="badge-pill badge-falecido">In Memoriam</span>`;
      else if (st.includes("estrangeiro")) statusBadge = `<span class="badge-pill badge-estrangeiro">Nação Amiga</span>`;
      else if (st.includes("militar")) statusBadge = `<span class="badge-pill badge-militar">Militar</span>`;

      const origBadge = (m.origem || "").toUpperCase() === "PQD"
        ? `<span class="badge-pill badge-pqd">PQD</span>`
        : `<span class="badge-pill badge-bq">BQ</span>`;

      const toggleEraBtn = hasBoth
        ? `<button type="button" class="photo-toggle-btn" data-toggle-era="${escapeHtml(m.num)}" title="Alternar foto 1989 / Atual">1989 ↔ Atual</button>`
        : "";

      const isFav = state.favorites.has(m.num);
      const localTxt = m.localidade || m.local || (m.cidade_origem_1989 ? `1989: ${m.cidade_origem_1989}` : "");
      const cCount = commentCounts.get(m.num) || 0;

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
        <div class="member-badges">${origBadge}${statusBadge}${toggleEraBtn}</div>
        <div class="member-posto">${escapeHtml(m.posto_atual || m.posto || "Cadastro em atualização")}</div>
        <div class="member-card-footer">
          <span class="member-local">${localTxt ? `📍 ${escapeHtml(localTxt)}` : ""}</span>
          <button type="button" class="comment-card-btn ${cCount > 0 ? "has-comments" : ""}" data-comment-num="${escapeHtml(m.num)}">
            💬 Comentar (${cCount})
          </button>
        </div>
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

  const cCount = getCommentCountMap().get(num) || 0;
  const hasAtual = Boolean((m.foto_url || "").trim());
  const has1989 = Boolean((m.foto_1989_url || "").trim());

  let portraitBlock = "";
  let headerAvatar = "";
  if (hasAtual && has1989) {
    portraitBlock = `
      <div class="compare-portraits">
        <div class="compare-portrait-box">
          <img src="${escapeHtml(m.foto_1989_url)}" alt="${escapeHtml(m.guerra)} (1989)" data-lightbox="${escapeHtml(m.foto_1989_url)}" data-caption="${escapeHtml(m.num + ' ' + m.guerra + ' — Retrato EPCAR 1989')}">
          <span>EPCAR 1989</span>
        </div>
        <div class="compare-portrait-box">
          <img src="${escapeHtml(m.foto_url)}" alt="${escapeHtml(m.guerra)} (Atual)" data-lightbox="${escapeHtml(m.foto_url)}" data-caption="${escapeHtml(m.num + ' ' + m.guerra + ' — Registro Atual')}">
          <span>Registro Atual</span>
        </div>
      </div>`;
  } else {
    const singleUrl = m.foto_url || m.foto_1989_url;
    const singleLabel = m.foto_url ? "Registro Atual" : "Retrato EPCAR 1989";
    headerAvatar = singleUrl
      ? `<img src="${escapeHtml(singleUrl)}" alt="${escapeHtml(m.guerra)}" data-lightbox="${escapeHtml(singleUrl)}" data-caption="${escapeHtml(m.num + ' ' + m.guerra + ' — ' + singleLabel)}" style="width:92px;height:92px;border-radius:50%;object-fit:cover;border:3px solid var(--fab-gold);cursor:zoom-in;">`
      : `<div class="member-initials" style="width:92px;height:92px;font-size:1.5rem;">${escapeHtml((m.guerra || "??").slice(0, 2).toUpperCase())}</div>`;
  }

  const socialBtn = m.linkedin
    ? `<a href="${escapeHtml(m.linkedin)}" target="_blank" rel="noopener" class="btn-secondary">Abrir Perfil Externo</a>`
    : "";

  const falecInfo = [m.data_falecimento, m.local_falecimento].filter(Boolean).join(" • ");

  document.getElementById("memberModalBody").innerHTML = `
    <div style="display:flex; gap:16px; align-items:center; flex-wrap:wrap; margin-bottom:14px;">
      ${headerAvatar}
      <div>
        <div style="color:var(--fab-gold); font-weight:700; font-size:0.9rem;">${escapeHtml(m.num)} • ${escapeHtml(m.origem)}</div>
        <h2 id="modalTitle" style="font-family:'Cinzel',serif; color:#fff;">${escapeHtml(m.guerra)} ${m.apelido ? `<span style="color:var(--fab-gold-light); font-style:italic; font-size:1rem;">(“${escapeHtml(m.apelido)}”)</span>` : ""}</h2>
        <div style="color:var(--fab-gold-light); font-weight:600;">${escapeHtml(m.nome || "Nome completo em apuração")}</div>
      </div>
    </div>
    ${portraitBlock}
    <p style="margin-bottom:10px;"><strong>Situação / Carreira:</strong> ${escapeHtml(m.posto_atual || m.posto || m.status)}</p>
    ${m.posto && m.posto !== m.posto_atual ? `<p style="margin-bottom:10px;"><strong>Função / Cargo:</strong> ${escapeHtml(m.posto)}</p>` : ""}
    ${(m.localidade || m.local) ? `<p style="margin-bottom:10px;"><strong>Localidade atual:</strong> ${escapeHtml(m.localidade || m.local)}</p>` : ""}
    ${m.cidade_origem_1989 ? `<p style="margin-bottom:10px;"><strong>Origem (1989):</strong> ${escapeHtml(m.cidade_origem_1989)}</p>` : ""}
    ${falecInfo ? `<p style="margin-bottom:10px; color:#fca5a5;"><strong>Falecimento:</strong> ${escapeHtml(falecInfo)}</p>` : ""}
    ${m.destaque ? `<p style="margin-bottom:10px; color:#cbd5e1;"><strong>Destaque:</strong> ${escapeHtml(m.destaque)}</p>` : ""}
    ${m.resumo_profissional ? `<p style="color:#cbd5e1; background:rgba(8,15,29,0.7); padding:12px; border-radius:8px; border:1px solid var(--border-subtle); margin-bottom:14px;">${escapeHtml(m.resumo_profissional)}</p>` : ""}
    <div style="display:flex; gap:10px; flex-wrap:wrap; margin-top:12px;">
      <button type="button" class="btn-primary" id="modalOpenCommentBtn" data-comment-num="${escapeHtml(m.num)}">
        💬 Comentar / Ver Comentários (${cCount})
      </button>
      ${socialBtn}
    </div>
  `;
  document.getElementById("memberModal").classList.remove("hidden");
}

function renderCommentItemHtml(c, showMemberHeader = true) {
  const isAplicado = normalizeText(c.status) === "aplicado";
  const isOfflinePending = Boolean(c.offline_pending);
  const statusBadge = isOfflinePending
    ? `<span class="badge-pill comment-status-pendente">Na fila offline</span>`
    : `<span class="badge-pill ${isAplicado ? "comment-status-aplicado" : "comment-status-pendente"}">${isAplicado ? "Aplicado" : "Pendente"}</span>`;

  const toggleBtn = !isOfflinePending && c.id
    ? `<button type="button" class="btn-secondary" data-toggle-comment="${escapeHtml(c.id)}" data-next-status="${isAplicado ? "pendente" : "aplicado"}">${isAplicado ? "Reabrir" : "Marcar como Aplicado"}</button>`
    : "";

  const issueLink = c.github_issue_url
    ? `<a href="${escapeHtml(c.github_issue_url)}" target="_blank" rel="noopener" class="btn-secondary">Ver no GitHub #${escapeHtml(c.github_issue_number || c.id)}</a>`
    : "";

  return `
    <article class="comment-item">
      <div class="comment-item-top">
        <div>
          ${showMemberHeader ? `<button type="button" class="comment-member-link" data-comment-num="${escapeHtml(c.member_num)}">${escapeHtml(c.member_num)} • ${escapeHtml(c.member_guerra)}</button>` : ""}
          <div class="comment-item-meta">
            <span><strong>Autor:</strong> ${escapeHtml(c.author_name)}</span>
            <span><strong>Categoria:</strong> ${escapeHtml(c.category)}</span>
            <span>${escapeHtml(formatBrDate(c.created_at))}</span>
          </div>
        </div>
        ${statusBadge}
      </div>
      <div class="comment-item-msg">${escapeHtml(c.message)}</div>
      ${(toggleBtn || issueLink) ? `<div class="comment-item-actions">${toggleBtn}${issueLink}</div>` : ""}
    </article>`;
}

function renderMemberCommentsList(num) {
  const comments = ((state.snapshot && state.snapshot.comments) || []).filter((c) => c.member_num === num);
  document.getElementById("memberCommentsCount").textContent = String(comments.length);
  const listEl = document.getElementById("memberCommentsList");
  if (comments.length === 0) {
    listEl.innerHTML = `<div style="color:var(--text-muted); font-size:0.84rem;">Nenhum comentário nesta ficha ainda. Seja o primeiro a contribuir!</div>`;
    return;
  }
  listEl.innerHTML = comments.map((c) => renderCommentItemHtml(c, false)).join("");
}

function openCommentModal(num) {
  const members = (state.snapshot && state.snapshot.members) || [];
  const m = members.find((item) => item.num === num);
  if (!m) return;

  state.activeCommentMemberNum = num;
  document.getElementById("memberModal").classList.add("hidden");
  document.getElementById("commentModalSub").textContent = `${m.num} • ${m.origem || "BQ"}`;
  document.getElementById("commentModalTitle").textContent = `${m.guerra}${m.nome ? ` — ${m.nome}` : ""}`;
  document.getElementById("commentAuthor").value = localStorage.getItem(STORAGE_KEYS.AUTHOR_NAME) || "";
  document.getElementById("commentMessage").value = "";
  const fb = document.getElementById("commentFeedback");
  fb.textContent = "";
  fb.classList.remove("error");

  renderMemberCommentsList(num);
  document.getElementById("commentModal").classList.remove("hidden");
}

function renderCommentsTab() {
  const comments = (state.snapshot && state.snapshot.comments) || [];
  document.getElementById("navCommentsCount").textContent = String(comments.length);

  const storageBadge = document.getElementById("commentsStorageBadge");
  if (storageBadge) {
    const mode = state.snapshot && state.snapshot.comments_storage;
    if (mode === "github") {
      storageBadge.textContent = "✅ Persistência permanente ativa (GitHub)";
    } else if (mode === "sqlite") {
      storageBadge.textContent = "Banco SQLite local (configure GITHUB_TOKEN no Render)";
    } else {
      storageBadge.textContent = "Cache Local";
    }
  }

  const statusFilter = document.getElementById("filterCommentStatus").value;
  const catFilter = document.getElementById("filterCommentCategory").value;
  const qFilter = normalizeText(document.getElementById("searchComments").value);

  const filtered = comments.filter((c) => {
    if (statusFilter !== "all" && normalizeText(c.status) !== statusFilter) return false;
    if (catFilter !== "all" && normalizeText(c.category) !== normalizeText(catFilter)) return false;
    if (qFilter) {
      const hay = normalizeText(`${c.member_num} ${c.member_guerra} ${c.author_name} ${c.category} ${c.message}`);
      if (!hay.includes(qFilter)) return false;
    }
    return true;
  });

  document.getElementById("commentsSummaryCount").textContent =
    `Exibindo ${filtered.length} de ${comments.length} comentário(s) registrado(s)`;

  const feed = document.getElementById("commentsFeed");
  if (filtered.length === 0) {
    feed.innerHTML = `<div style="text-align:center; padding:28px; color:var(--text-muted);">Nenhum comentário encontrado. Use o botão 💬 Comentar em qualquer card do Almanaque ou Memorial!</div>`;
    return;
  }
  feed.innerHTML = filtered.map((c) => renderCommentItemHtml(c, true)).join("");
}

async function submitNewComment(event) {
  event.preventDefault();
  const num = state.activeCommentMemberNum;
  if (!num) return;

  const author = document.getElementById("commentAuthor").value.trim();
  const category = document.getElementById("commentCategory").value;
  const message = document.getElementById("commentMessage").value.trim();
  const fb = document.getElementById("commentFeedback");
  const btn = document.getElementById("submitCommentBtn");

  fb.classList.remove("error");
  if (!author || !message) {
    fb.textContent = "Informe seu nome e o comentário antes de enviar.";
    fb.classList.add("error");
    return;
  }

  localStorage.setItem(STORAGE_KEYS.AUTHOR_NAME, author);
  const members = (state.snapshot && state.snapshot.members) || [];
  const member = members.find((item) => item.num === num);
  const guerra = member ? member.guerra : num;

  if (!navigator.onLine) {
    const optimistic = {
      id: Date.now(),
      member_num: num,
      member_guerra: guerra,
      author_name: author,
      category,
      message,
      status: "pendente",
      created_at: new Date().toISOString(),
      offline_pending: true
    };
    state.queue.push({
      type: "add_comment",
      payload: { member_num: num, author_name: author, category, message }
    });
    saveQueue();
    state.snapshot.comments = [optimistic, ...((state.snapshot && state.snapshot.comments) || [])];
    saveSnapshot(state.snapshot);
    document.getElementById("commentMessage").value = "";
    fb.textContent = "Salvo na fila offline! Será enviado ao reconectar.";
    renderAll();
    return;
  }

  btn.disabled = true;
  fb.textContent = "Enviando comentário...";
  try {
    const res = await fetch("/api/comments", {
      method: "POST",
      credentials: "same-origin",
      headers: buildAuthHeaders(),
      body: JSON.stringify({
        member_num: num,
        author_name: author,
        category,
        message
      })
    });
    if (res.status === 401) {
      localStorage.removeItem(STORAGE_KEYS.TOKEN);
      showGate("Sessão expirada. Informe o PIN novamente.");
      return;
    }
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || `Erro HTTP ${res.status}`);
    }
    const data = await res.json();
    state.snapshot.comments = [data.comment, ...((state.snapshot && state.snapshot.comments) || [])];
    if (data.storage) state.snapshot.comments_storage = data.storage;
    saveSnapshot(state.snapshot);
    document.getElementById("commentMessage").value = "";
    fb.textContent = "Comentário registrado com sucesso! Obrigado pela colaboração.";
    renderAll();
  } catch (err) {
    fb.textContent = err.message || "Falha ao enviar comentário.";
    fb.classList.add("error");
  } finally {
    btn.disabled = false;
  }
}

async function toggleCommentStatus(commentId, nextStatus) {
  if (!navigator.onLine) {
    alert("Conecte-se à internet para atualizar o status do comentário.");
    return;
  }
  try {
    const res = await fetch(`/api/comments/${commentId}`, {
      method: "PATCH",
      credentials: "same-origin",
      headers: buildAuthHeaders(),
      body: JSON.stringify({ status: nextStatus })
    });
    if (res.status === 401) {
      localStorage.removeItem(STORAGE_KEYS.TOKEN);
      showGate("Sessão expirada. Informe o PIN novamente.");
      return;
    }
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    const data = await res.json();
    const list = (state.snapshot && state.snapshot.comments) || [];
    state.snapshot.comments = list.map((c) => (String(c.id) === String(commentId) ? data.comment : c));
    saveSnapshot(state.snapshot);
    renderAll();
  } catch (err) {
    alert("Não foi possível atualizar o status do comentário: " + (err.message || "erro de rede"));
  }
}

function buildCsvClientSide(comments) {
  const header = ["ID", "Data_BRT", "Numero", "Nome_Guerra", "Autor", "Categoria", "Status", "Comentario", "Link_GitHub"];
  const esc = (v) => `"${String(v || "").replace(/"/g, '""')}"`;
  const lines = [header.join(",")];
  comments.forEach((c) => {
    lines.push(
      [c.id, c.created_at, c.member_num, c.member_guerra, c.author_name, c.category, c.status, c.message, c.github_issue_url]
        .map(esc)
        .join(",")
    );
  });
  return "\ufeff" + lines.join("\r\n");
}

async function exportCommentsCsv() {
  const triggerDownload = (blob) => {
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "bq87_comentarios_turma.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  if (navigator.onLine) {
    try {
      const res = await fetch("/api/comments/export.csv", {
        credentials: "same-origin",
        headers: buildAuthHeaders()
      });
      if (res.ok) {
        triggerDownload(await res.blob());
        return;
      }
    } catch {
      // Cai no fallback local abaixo
    }
  }

  const comments = (state.snapshot && state.snapshot.comments) || [];
  const csvText = buildCsvClientSide(comments);
  triggerDownload(new Blob([csvText], { type: "text/csv;charset=utf-8;" }));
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
  const commentCounts = getCommentCountMap();
  document.getElementById("memorialCount").textContent = String(list.length);
  document.getElementById("memorialList").innerHTML = list
    .map((m) => {
      const cCount = commentCounts.get(m.num) || 0;
      const photoUrl = m.foto_url || m.foto_1989_url;
      const avatar = photoUrl
        ? `<img src="${escapeHtml(photoUrl)}" alt="${escapeHtml(m.guerra)}" class="member-avatar" loading="lazy">`
        : `<div class="member-initials">${escapeHtml((m.guerra || "??").slice(0, 2).toUpperCase())}</div>`;
      const falecTxt = [m.data_falecimento, m.local_falecimento].filter(Boolean).join(" • ") || "In Memoriam";
      return `
      <article class="member-card" data-num="${escapeHtml(m.num)}">
        <div class="member-head">
          ${avatar}
          <div>
            <div class="member-num">${escapeHtml(m.num)} • ${escapeHtml(m.origem)}</div>
            <div class="member-guerra">${escapeHtml(m.guerra)}</div>
            <div class="member-nome">${escapeHtml(m.nome || "Registro em consolidação")}</div>
          </div>
        </div>
        <div class="member-posto">${escapeHtml(m.destaque || m.posto_atual || "Memória eternizada na Turma BQ87 / Pégasus 90")}</div>
        <div class="member-card-footer">
          <span style="font-size:0.74rem; color:#fca5a5;">${escapeHtml(falecTxt)}</span>
          <button type="button" class="comment-card-btn ${cCount > 0 ? "has-comments" : ""}" data-comment-num="${escapeHtml(m.num)}">
            💬 Comentar (${cCount})
          </button>
        </div>
      </article>`;
    })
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

  ["filterCommentStatus", "filterCommentCategory", "searchComments"].forEach((id) => {
    const el = document.getElementById(id);
    const evt = el.tagName === "SELECT" ? "change" : "input";
    el.addEventListener(evt, renderCommentsTab);
  });

  document.getElementById("clearCommentFiltersBtn").addEventListener("click", () => {
    document.getElementById("filterCommentStatus").value = "all";
    document.getElementById("filterCommentCategory").value = "all";
    document.getElementById("searchComments").value = "";
    renderCommentsTab();
  });

  document.getElementById("refreshCommentsBtn").addEventListener("click", runSync);
  document.getElementById("exportCommentsBtn").addEventListener("click", exportCommentsCsv);
  document.getElementById("commentForm").addEventListener("submit", submitNewComment);

  document.getElementById("syncBtn").addEventListener("click", runSync);
  document.getElementById("printBtn").addEventListener("click", () => window.print());

  document.getElementById("logoutBtn").addEventListener("click", async () => {
    localStorage.removeItem(STORAGE_KEYS.TOKEN);
    await fetch("/api/auth/logout", { method: "POST", credentials: "same-origin" }).catch(() => {});
    showGate();
  });

  document.addEventListener("click", (e) => {
    const eraBtn = e.target.closest("[data-toggle-era]");
    if (eraBtn) {
      e.stopPropagation();
      const num = eraBtn.dataset.toggleEra;
      const cur = state.cardEraMode.get(num) || "atual";
      state.cardEraMode.set(num, cur === "1989" ? "atual" : "1989");
      applyMemberFilters();
      return;
    }

    const favBtn = e.target.closest("[data-fav]");
    if (favBtn) {
      e.stopPropagation();
      toggleFavorite(favBtn.dataset.fav);
      return;
    }

    const commentBtn = e.target.closest("[data-comment-num]");
    if (commentBtn) {
      e.stopPropagation();
      openCommentModal(commentBtn.dataset.commentNum);
      return;
    }

    const toggleBtn = e.target.closest("[data-toggle-comment]");
    if (toggleBtn) {
      e.stopPropagation();
      toggleCommentStatus(toggleBtn.dataset.toggleComment, toggleBtn.dataset.nextStatus);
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

  document.getElementById("closeCommentModal").addEventListener("click", () => {
    document.getElementById("commentModal").classList.add("hidden");
  });
  document.getElementById("commentModal").addEventListener("click", (e) => {
    if (e.target.id === "commentModal") e.target.classList.add("hidden");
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
    const hadController = Boolean(navigator.serviceWorker.controller);
    let reloaded = false;
    navigator.serviceWorker.addEventListener("controllerchange", () => {
      if (hadController && !reloaded) {
        reloaded = true;
        window.location.reload();
      }
    });
    navigator.serviceWorker.register("/sw.js", { updateViaCache: "none" })
      .then((reg) => reg.update().catch(() => {}))
      .catch(() => {});
  }

  const token = localStorage.getItem(STORAGE_KEYS.TOKEN);

  if (!navigator.onLine && token && state.snapshot) {
    showApp();
    renderAll();
    document.getElementById("syncInfo").textContent = "Modo Offline (Cache Local)";
    return;
  }

  if (token && state.snapshot) {
    showApp();
    renderAll();
    await runSync();
    return;
  }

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
