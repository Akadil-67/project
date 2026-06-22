const state = {
  summary: null,
  analytics: null,
  profile: null,
  profileSearch: null,
  applicationSearch: null,
  audit: null,
};

const money = new Intl.NumberFormat("kk-KZ", { style: "currency", currency: "KZT", maximumFractionDigits: 0 });

const statusLabels = {
  New: "Жаңа",
  Validated: "Тексерілді",
  Approved: "Мақұлданды",
  Rejected: "Бас тартылды",
};

const riskLabels = {
  low: "төмен",
  medium: "орташа",
  high: "жоғары",
};

const categoryLabels = {
  Consumer: "Тұтынушылық",
  Business: "Бизнес",
  Education: "Білім",
  Auto: "Авто",
};

async function api(path, options) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!response.ok) {
    const err = await response.json().catch(() => ({}));
    throw new Error(err.error || response.statusText);
  }
  return response.json();
}

async function loadAll() {
  const [summary, analytics, profile, audit] = await Promise.all([
    api("/api/summary"),
    api("/api/analytics"),
    api("/api/profile"),
    api("/api/audit"),
  ]);
  state.summary = summary;
  state.analytics = analytics;
  state.profile = profile;
  state.audit = audit;
  render();
}

function render() {
  renderMetrics();
  renderProducts();
  renderApplications();
  renderApplicationSearch();
  renderAnalytics();
  renderAudit();
  renderProfile();
}

function renderMetrics() {
  const totals = state.summary.totals;
  document.getElementById("metrics").innerHTML = [
    ["Өтінімдер саны", totals.applications],
    ["Берілген жалпы сома", money.format(totals.issued_total || 0)],
    ["Орташа скоринг", Math.round(totals.avg_score || 0)],
    ["Жоғары IP тәуекелі", totals.high_risk_count],
  ].map(([label, value]) => `<article class="metric"><span>${label}</span><strong>${value}</strong></article>`).join("");
}

function renderProducts() {
  const select = document.getElementById("productSelect");
  select.innerHTML = state.summary.products.map((product) => `
    <option value="${product.product_id}">${translateCategory(product.category)} - ${product.product_name}</option>
  `).join("");
}

function renderApplications() {
  const tbody = document.getElementById("applicationsTable");
  tbody.innerHTML = state.summary.recent_applications.map((app) => `
    <tr>
      <td>${app.application_id}</td>
      <td>${app.full_name}<br><small>${app.region}</small></td>
      <td>${translateCategory(app.category)}</td>
      <td>${money.format(app.requested_amount)}</td>
      <td>${app.credit_score}<br><small>${translateRisk(app.ip_risk_level)}</small></td>
      <td><span class="status ${app.status}">${translateStatus(app.status)}</span></td>
      <td>${app.status !== "Approved" ? `<button data-approve="${app.application_id}">Мақұлдау</button>` : money.format(app.approved_limit)}</td>
    </tr>
  `).join("");
}

function renderApplicationSearch() {
  const container = document.getElementById("applicationSearchResult");
  if (!state.applicationSearch) {
    container.innerHTML = "";
    return;
  }
  const result = state.applicationSearch;
  const planText = result.plan.map((row) => row.detail).join("\n");
  if (!result.application) {
    container.innerHTML = `
      <article class="search-result profile-card">
        <h3>Іздеу нәтижесі</h3>
        <p>${escapeHtml(result.application_id)} ID бойынша өтінім табылмады.</p>
        <code>${escapeHtml(planText)}</code>
      </article>
    `;
    return;
  }
  const app = result.application;
  container.innerHTML = `
    <article class="application-result">
      <div class="result-header">
        <div>
          <span class="result-kicker">ID бойынша табылды</span>
          <h3>${app.application_id}</h3>
        </div>
        <span class="status ${app.status}">${translateStatus(app.status)}</span>
      </div>

      <div class="result-grid">
        <div><span>Клиент</span><strong>${escapeHtml(app.full_name)}</strong><small>${escapeHtml(app.region)} · ${escapeHtml(app.phone)}</small></div>
        <div><span>Өнім</span><strong>${translateCategory(app.category)}</strong><small>${escapeHtml(app.product_name)}</small></div>
        <div><span>Сұралған сома</span><strong>${money.format(app.requested_amount)}</strong></div>
        <div><span>Бекітілген лимит</span><strong>${money.format(app.approved_limit || 0)}</strong></div>
        <div><span>Скоринг</span><strong>${app.credit_score}</strong></div>
        <div><span>IP тәуекелі</span><strong>${translateRisk(app.ip_risk_level)}</strong></div>
      </div>

      <div class="details-grid">
        <details>
          <summary>Explain Plan көрсету</summary>
          <code>${escapeHtml(planText)}</code>
        </details>
        <details>
          <summary>TransactionLogs көрсету (${result.logs.length})</summary>
          <code>${escapeHtml(result.logs.length ? JSON.stringify(result.logs, null, 2) : "Бұл өтінім бойынша лог жоқ.")}</code>
        </details>
        <details>
          <summary>Audit JSON көрсету</summary>
          <code>${escapeHtml(JSON.stringify(result.audit, null, 2))}</code>
        </details>
      </div>
    </article>
  `;
}

function renderAnalytics() {
  drawBars(document.getElementById("barChart"), state.analytics.hourly_applications, "hour", "count", "#0f766e");
  drawLine(document.getElementById("lineChart"), state.analytics.rejection_rate, "day", "rejection_rate", "#b42318");
  const anomalies = document.getElementById("anomalies");
  anomalies.innerHTML = state.analytics.anomalies.length ? state.analytics.anomalies.map((item) => `
    <article class="list-item">
      <strong>${item.application_id} - ${money.format(item.requested_amount)}</strong>
      <span>${item.region}: орташа ${money.format(item.region_average)}, стандартты ауытқу ${money.format(item.std_deviation)}, z-score ${item.z_score}</span>
    </article>
  `).join("") : "<p>Аномалды өтінімдер табылмады.</p>";
}

function renderAudit() {
  document.getElementById("auditPayloads").textContent = JSON.stringify(state.audit, null, 2);
}

function renderProfile() {
  const profile = state.profile;
  const planText = (rows) => rows.map((row) => row.detail).join("\n");
  document.getElementById("profile").innerHTML = `
    <article class="profile-card">
      <h3>Индекстелген скоринг іздеуі</h3>
      <code>${escapeHtml(planText(profile.indexed_plan))}</code>
    </article>
    <article class="profile-card">
      <h3>Индекстелмеген IP тәуекел іздеуі</h3>
      <code>${escapeHtml(planText(profile.non_indexed_plan))}</code>
    </article>
    <article class="profile-card">
      <h3>Диапазон бойынша іздеу алгоритмі</h3>
      <code>${escapeHtml(translateAlgorithm(profile.range_algorithm))}</code>
    </article>
    <article class="profile-card">
      <h3>Орташадан жоғары санаттар</h3>
      <code>${escapeHtml(JSON.stringify(localizeCategories(profile.above_average_categories), null, 2))}</code>
    </article>
  `;
  renderProfileSearch();
}

function renderProfileSearch() {
  const container = document.getElementById("profileSearchResult");
  if (!state.profileSearch) {
    container.innerHTML = "";
    return;
  }
  const result = state.profileSearch;
  const planText = (rows) => rows.map((row) => row.detail).join("\n");
  container.innerHTML = `
    <section class="search-result">
      <h3>Іздеу нәтижесі</h3>
      <div class="profile-grid">
        <article class="profile-card">
          <h3>Индекстелген credit_score іздеуі</h3>
          <code>${escapeHtml(planText(result.score_plan))}</code>
          ${renderSearchTable(result.score_results)}
        </article>
        <article class="profile-card">
          <h3>Индекстелмеген ip_risk_level іздеуі</h3>
          <code>${escapeHtml(planText(result.risk_plan))}</code>
          ${renderSearchTable(result.risk_results)}
        </article>
      </div>
      <p class="algorithm-note">${escapeHtml(result.algorithm)}</p>
    </section>
  `;
}

function renderProfileSearchError(error) {
  document.getElementById("profileSearchResult").innerHTML = `
    <article class="search-result profile-card error-card">
      <h3>Іздеу қатесі</h3>
      <p>${escapeHtml(error.message)}</p>
      <p>Егер endpoint табылмаса, серверді тоқтатып қайта қосыңыз: python app.py</p>
    </article>
  `;
}

function renderSearchTable(rows) {
  if (!rows.length) return "<p>Нәтиже табылмады.</p>";
  return `
    <div class="table-wrap mini-table">
      <table>
        <thead>
          <tr><th>ID</th><th>Клиент</th><th>Скоринг</th><th>IP</th><th>Мәртебе</th></tr>
        </thead>
        <tbody>
          ${rows.map((app) => `
            <tr>
              <td>${app.application_id}</td>
              <td>${escapeHtml(app.full_name)}<br><small>${escapeHtml(app.region)}</small></td>
              <td>${app.credit_score}</td>
              <td>${translateRisk(app.ip_risk_level)}</td>
              <td><span class="status ${app.status}">${translateStatus(app.status)}</span></td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    </div>
  `;
}

function drawBars(canvas, data, labelKey, valueKey, color) {
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, w, h);
  const max = Math.max(...data.map((d) => d[valueKey]), 1);
  const gap = 8;
  const left = 38;
  const bottom = 32;
  const barW = (w - left - 20 - gap * data.length) / data.length;
  ctx.strokeStyle = "#d9e0e8";
  ctx.beginPath();
  ctx.moveTo(left, 12);
  ctx.lineTo(left, h - bottom);
  ctx.lineTo(w - 12, h - bottom);
  ctx.stroke();
  data.forEach((d, i) => {
    const barH = ((h - bottom - 24) * d[valueKey]) / max;
    const x = left + gap + i * (barW + gap);
    const y = h - bottom - barH;
    ctx.fillStyle = color;
    ctx.fillRect(x, y, Math.max(barW, 4), barH);
    ctx.fillStyle = "#667085";
    ctx.font = "10px Arial";
    ctx.fillText(d[labelKey], x - 2, h - 10);
  });
}

function drawLine(canvas, data, labelKey, valueKey, color) {
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, w, h);
  const left = 42;
  const bottom = 34;
  const max = Math.max(...data.map((d) => d[valueKey]), 100);
  ctx.strokeStyle = "#d9e0e8";
  ctx.beginPath();
  ctx.moveTo(left, 14);
  ctx.lineTo(left, h - bottom);
  ctx.lineTo(w - 12, h - bottom);
  ctx.stroke();
  ctx.strokeStyle = color;
  ctx.lineWidth = 3;
  ctx.beginPath();
  data.forEach((d, i) => {
    const x = left + i * ((w - left - 24) / Math.max(data.length - 1, 1));
    const y = h - bottom - ((h - bottom - 24) * d[valueKey]) / max;
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.stroke();
  data.forEach((d, i) => {
    const x = left + i * ((w - left - 24) / Math.max(data.length - 1, 1));
    const y = h - bottom - ((h - bottom - 24) * d[valueKey]) / max;
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(x, y, 4, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#667085";
    ctx.font = "10px Arial";
    ctx.fillText(String(d[labelKey]).slice(5), x - 14, h - 10);
  });
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#039;",
  }[char]));
}

document.getElementById("refreshBtn").addEventListener("click", loadAll);

document.getElementById("applicationsTable").addEventListener("click", async (event) => {
  const applicationId = event.target.dataset.approve;
  if (!applicationId) return;
  event.target.disabled = true;
  event.target.textContent = "Мақұлдануда...";
  await api(`/api/applications/${applicationId}/approve`, { method: "POST" });
  await loadAll();
});

document.getElementById("applicationForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  const data = Object.fromEntries(form.entries());
  data.device_match = data.device_match === "true";
  const result = await api("/api/applications", { method: "POST", body: JSON.stringify(data) });
  document.getElementById("formResult").textContent = `${result.application_id} өтінімі жасалды. Мәртебе: ${translateStatus(result.status)}`;
  await loadAll();
});

document.getElementById("applicationSearchForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  const params = new URLSearchParams(form);
  state.applicationSearch = await api(`/api/applications/search?${params.toString()}`);
  renderApplicationSearch();
});

document.getElementById("profileSearchForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const container = document.getElementById("profileSearchResult");
  container.innerHTML = `<article class="search-result profile-card"><h3>Ізделіп жатыр...</h3></article>`;
  try {
    const form = new FormData(event.currentTarget);
    const params = new URLSearchParams(form);
    state.profileSearch = await api(`/api/profile/search?${params.toString()}`);
    renderProfileSearch();
  } catch (error) {
    renderProfileSearchError(error);
  }
});

loadAll().catch((error) => {
  document.body.insertAdjacentHTML("afterbegin", `<p class="error">${escapeHtml(error.message)}</p>`);
});

function translateStatus(status) {
  return statusLabels[status] || status;
}

function translateRisk(risk) {
  return riskLabels[risk] || risk;
}

function translateCategory(category) {
  return categoryLabels[category] || category;
}

function localizeCategories(rows) {
  return rows.map((row) => ({
    ...row,
    category: translateCategory(row.category),
  }));
}

function translateAlgorithm(text) {
  if (!text) return "";
  return "credit_score BETWEEN 700 AND 850 сұранысы idx_app_credit_score индексін B-tree диапазондық іздеуі ретінде қолданады: O(log n + k). ip_risk_level өрісінде индекс жоқ, сондықтан SQLite толық кестелік сканерлеу орындайды: O(n).";
}
