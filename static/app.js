const state = {
  username: "",
  password: "",
  studentName: "",
  surveys: [],
  busy: false,
};

const els = {
  loginForm: document.getElementById("loginForm"),
  username: document.getElementById("username"),
  password: document.getElementById("password"),
  togglePwd: document.getElementById("togglePwd"),
  btnScan: document.getElementById("btnScan"),
  loginError: document.getElementById("loginError"),
  studentBadge: document.getElementById("studentBadge"),
  resultsSection: document.getElementById("resultsSection"),
  statTotal: document.getElementById("statTotal"),
  statPending: document.getElementById("statPending"),
  statDone: document.getElementById("statDone"),
  ratingMode: document.getElementById("ratingMode"),
  customComment: document.getElementById("customComment"),
  btnAutoAll: document.getElementById("btnAutoAll"),
  pendingBtnCount: document.getElementById("pendingBtnCount"),
  btnRescan: document.getElementById("btnRescan"),
  progressWrap: document.getElementById("progressWrap"),
  progressText: document.getElementById("progressText"),
  progressFill: document.getElementById("progressFill"),
  emptyState: document.getElementById("emptyState"),
  tableCard: document.getElementById("tableCard"),
  surveyTableBody: document.getElementById("surveyTableBody"),
  logCard: document.getElementById("logCard"),
  logList: document.getElementById("logList"),
  btnClearLog: document.getElementById("btnClearLog"),
};

els.togglePwd.addEventListener("click", () => {
  const isPwd = els.password.type === "password";
  els.password.type = isPwd ? "text" : "password";
  els.togglePwd.textContent = isPwd ? "Ẩn" : "Hiện";
});

els.btnClearLog.addEventListener("click", () => {
  els.logList.innerHTML = "";
  els.logCard.classList.add("hidden");
});

function addLog(message, type = "info") {
  els.logCard.classList.remove("hidden");
  const li = document.createElement("li");
  const time = new Date().toLocaleTimeString("vi-VN");
  li.className = `log-item ${type === "ok" ? "log-ok" : type === "err" ? "log-err" : ""}`;
  li.textContent = `[${time}] ${message}`;
  els.logList.prepend(li);
}

function showError(msg) {
  if (!msg) {
    els.loginError.classList.add("hidden");
    els.loginError.textContent = "";
  } else {
    els.loginError.classList.remove("hidden");
    els.loginError.textContent = msg;
  }
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function statusBadgeHtml(survey) {
  const map = {
    pending: ["badge-pending", survey.status_label || "Chưa đánh giá"],
    running: ["badge-running", "Đang đánh giá..."],
    voted: ["badge-voted", survey.status_label || "Đã đánh giá"],
    expired: ["badge-expired", survey.status_label || "Hết hạn"],
    not_in_course: ["badge-error", survey.status_label || "Không có đợt"],
    error: ["badge-error", survey.status_label || "Lỗi"],
  };
  const [cls, label] = map[survey.status] || ["badge-pending", survey.status_label || survey.status];
  return `<span class="badge ${cls}">${escapeHtml(label)}</span>`;
}

function renderSurveys() {
  const total = state.surveys.length;
  const pending = state.surveys.filter((s) => s.status === "pending").length;
  const done = state.surveys.filter((s) => s.status === "voted").length;

  els.statTotal.textContent = total;
  els.statPending.textContent = pending;
  els.statDone.textContent = done;
  els.pendingBtnCount.textContent = pending;
  els.btnAutoAll.disabled = state.busy || pending === 0;
  els.btnRescan.disabled = state.busy;

  if (total === 0) {
    els.emptyState.classList.remove("hidden");
    els.tableCard.classList.add("hidden");
    return;
  }

  els.emptyState.classList.add("hidden");
  els.tableCard.classList.remove("hidden");

  els.surveyTableBody.innerHTML = state.surveys
    .map((s, idx) => {
      const canRun = s.status === "pending" && !state.busy;
      return `
        <tr>
          <td>${idx + 1}</td>
          <td>
            <div class="course-name">${escapeHtml(s.course_title)}</div>
            <div class="sub-meta">${escapeHtml(s.sid)} · ${escapeHtml(s.year_study)} (${escapeHtml(s.term_id)})</div>
          </td>
          <td>
            <div class="course-name">${escapeHtml(s.professor_name)}</div>
            <div class="sub-meta">MGV: ${escapeHtml(s.professor_id)}</div>
          </td>
          <td>${escapeHtml(s.course_type || "—")}</td>
          <td>${statusBadgeHtml(s)}</td>
          <td class="col-actions">
            <div class="row-actions">
              <a class="link-ext" href="${escapeHtml(s.url)}" target="_blank" rel="noopener">Mở phiếu</a>
              <button
                type="button"
                class="btn btn-primary btn-sm"
                data-eval-idx="${idx}"
                ${canRun ? "" : "disabled"}
              >Đánh giá</button>
            </div>
          </td>
        </tr>
      `;
    })
    .join("");

  els.surveyTableBody.querySelectorAll("[data-eval-idx]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const idx = Number(btn.getAttribute("data-eval-idx"));
      await evaluateOne(idx);
    });
  });
}

async function scanAccount() {
  if (state.busy) return;
  showError("");
  state.busy = true;
  els.btnScan.disabled = true;
  els.btnScan.querySelector(".btn-label").textContent = "Đang đăng nhập & quét...";
  els.btnRescan.disabled = true;

  try {
    const resp = await fetch("/api/scan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: state.username,
        password: state.password,
      }),
    });
    const data = await resp.json();
    if (!resp.ok || !data.ok) {
      throw new Error(data.error || "Không thể quét khảo sát.");
    }

    state.studentName = data.student_name;
    state.surveys = data.surveys || [];

    els.studentBadge.textContent = `${data.student_id} | ${data.student_name}`;
    els.studentBadge.classList.remove("hidden");
    els.resultsSection.classList.remove("hidden");

    const pending = state.surveys.filter((s) => s.status === "pending").length;
    addLog(
      `Đăng nhập thành công (${data.student_name}). Tìm thấy ${state.surveys.length} phiếu khảo sát (${pending} chưa đánh giá).`,
      "ok"
    );
  } catch (err) {
    showError(err.message);
    addLog(`Lỗi quét: ${err.message}`, "err");
  } finally {
    state.busy = false;
    els.btnScan.disabled = false;
    els.btnScan.querySelector(".btn-label").textContent = "Kiểm tra khảo sát";
    renderSurveys();
  }
}

async function evaluateOne(idx, skipBusyToggle = false) {
  const s = state.surveys[idx];
  if (!s || s.status !== "pending") return false;

  if (!skipBusyToggle) state.busy = true;
  s.status = "running";
  renderSurveys();

  try {
    const resp = await fetch("/api/evaluate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        url: s.url,
        mode: els.ratingMode.value,
        custom_comment: els.customComment.value.trim(),
      }),
    });
    const data = await resp.json();
    if (data.ok) {
      s.status = "voted";
      s.status_label = "Đã đánh giá";
      addLog(`✓ ${s.professor_name} (${s.course_type || s.sid}): ${data.message}`, "ok");
      return true;
    } else {
      s.status = data.status || "error";
      s.status_label = data.message || data.error || "Thất bại";
      addLog(`✗ ${s.professor_name}: ${s.status_label}`, "err");
      return false;
    }
  } catch (err) {
    s.status = "error";
    s.status_label = err.message;
    addLog(`✗ ${s.professor_name}: ${err.message}`, "err");
    return false;
  } finally {
    if (!skipBusyToggle) state.busy = false;
    renderSurveys();
  }
}

async function evaluateAllPending() {
  if (state.busy) return;
  const indices = state.surveys
    .map((s, idx) => (s.status === "pending" ? idx : -1))
    .filter((idx) => idx >= 0);

  if (indices.length === 0) return;

  state.busy = true;
  els.progressWrap.classList.remove("hidden");
  let completed = 0;
  let success = 0;

  els.progressText.textContent = `Đang đánh giá 0 / ${indices.length}...`;
  els.progressFill.style.width = "0%";
  renderSurveys();

  for (const idx of indices) {
    const ok = await evaluateOne(idx, true);
    completed += 1;
    if (ok) success += 1;
    const pct = Math.round((completed / indices.length) * 100);
    els.progressText.textContent = `Đang đánh giá ${completed} / ${indices.length} (Thành công: ${success})...`;
    els.progressFill.style.width = `${pct}%`;
  }

  state.busy = false;
  els.progressText.textContent = `Hoàn tất: ${success} / ${indices.length} phiếu thành công!`;
  addLog(`Hoàn tất tự động đánh giá: ${success}/${indices.length} phiếu thành công.`, success === indices.length ? "ok" : "err");
  renderSurveys();
}

els.loginForm.addEventListener("submit", (e) => {
  e.preventDefault();
  state.username = els.username.value.trim();
  state.password = els.password.value;
  scanAccount();
});

els.btnRescan.addEventListener("click", () => {
  if (state.username && state.password) {
    scanAccount();
  }
});

els.btnAutoAll.addEventListener("click", () => {
  evaluateAllPending();
});
