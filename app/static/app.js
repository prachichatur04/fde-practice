// All user-supplied values are rendered with textContent to avoid HTML injection.

const form = document.getElementById("upload-form");
const fileInput = document.getElementById("file-input");
const uploadBtn = document.getElementById("upload-btn");
const message = document.getElementById("message");
const historyBody = document.getElementById("history-body");
const detailCard = document.getElementById("detail-card");
const detailTitle = document.getElementById("detail-title");
const detailBody = document.getElementById("detail-body");

function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === "text") node.textContent = value;
    else if (key === "class") node.className = value;
    else node.setAttribute(key, value);
  }
  for (const child of [].concat(children)) {
    if (child != null) node.append(child);
  }
  return node;
}

function showMessage(text, kind) {
  message.textContent = text;
  message.className = `message ${kind}`;
  message.hidden = false;
}

async function api(path, options) {
  const res = await fetch(path, options);
  let body = null;
  try {
    body = await res.json();
  } catch {
    /* non-JSON response */
  }
  if (!res.ok) {
    let detail = body && body.detail;
    if (Array.isArray(detail)) detail = detail.map((d) => d.msg).join("; ");
    throw new Error(detail || `Request failed (${res.status})`);
  }
  return body;
}

async function loadStats() {
  const stats = await api("/api/stats");
  document.querySelectorAll("#stats .value").forEach((node) => {
    node.textContent = stats[node.dataset.key] ?? 0;
  });
}

let selectedUploadId = null;

async function loadHistory() {
  const uploads = await api("/api/uploads");
  historyBody.replaceChildren();
  if (uploads.length === 0) {
    historyBody.append(el("tr", {}, el("td", { colspan: "7", class: "empty", text: "No uploads yet." })));
    return;
  }
  for (const u of uploads) {
    const row = el("tr", { class: "row" + (u.id === selectedUploadId ? " selected" : "") }, [
      el("td", { class: "num", text: u.id }),
      el("td", { text: u.created_at.replace("T", " ").replace("Z", "") }),
      el("td", { text: u.filename }),
      el("td", { text: u.file_type.toUpperCase() }),
      el("td", { class: "num", text: u.total_orders }),
      el("td", { class: "num", text: u.success_count }),
      el("td", { class: "num", text: u.failure_count }),
    ]);
    row.addEventListener("click", () => showUpload(u.id));
    historyBody.append(row);
  }
}

function renderResults(upload) {
  selectedUploadId = upload.upload_id ?? upload.id;
  detailTitle.textContent = `Upload #${selectedUploadId}: ${upload.filename}`;
  detailBody.replaceChildren();
  for (const r of upload.results) {
    const details = [];
    if (r.errors && r.errors.length) {
      details.push(el("ul", { class: "errors" }, r.errors.map((e) => el("li", { text: e }))));
    }
    if (r.erp_payload) {
      details.push(
        el("details", {}, [
          el("summary", { text: "ERP payload" }),
          el("pre", { text: JSON.stringify(r.erp_payload, null, 2) }),
        ])
      );
    }
    detailBody.append(
      el("tr", {}, [
        el("td", { text: r.order_id ?? "(missing)" }),
        el("td", {}, el("span", { class: `badge ${r.status}`, text: r.status })),
        el("td", { text: r.erp_reference ?? "" }),
        el("td", {}, details),
      ])
    );
  }
  detailCard.hidden = false;
}

async function showUpload(id) {
  try {
    renderResults(await api(`/api/uploads/${id}`));
    await loadHistory();
    detailCard.scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (err) {
    showMessage(err.message, "bad");
  }
}

async function refresh() {
  try {
    await Promise.all([loadStats(), loadHistory()]);
  } catch (err) {
    showMessage(`Could not load dashboard: ${err.message}`, "bad");
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = fileInput.files[0];
  if (!file) return;

  if (file.size > 1024 * 1024) {
    showMessage("File too large. Maximum size is 1024 KB.", "bad");
    return;
  }

  const data = new FormData();
  data.append("file", file);
  uploadBtn.disabled = true;
  showMessage(`Processing ${file.name}…`, "warn");

  try {
    const result = await api("/api/uploads", { method: "POST", body: data });
    const kind = result.failed === 0 ? "ok" : result.success === 0 ? "bad" : "warn";
    showMessage(
      `${result.filename}: ${result.total} order(s) processed: ${result.success} sent to ERP, ${result.failed} failed.`,
      kind
    );
    renderResults(result);
    form.reset();
    await refresh();
  } catch (err) {
    showMessage(`Upload rejected: ${err.message}`, "bad");
  } finally {
    uploadBtn.disabled = false;
  }
});

document.getElementById("refresh-btn").addEventListener("click", refresh);
refresh();
