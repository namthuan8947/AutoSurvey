const STREAM_BATCH_SIZE = 10;
const PREF_MODE_KEY = "vlu_survey_rating_mode";
const PREF_COMMENT_KEY = "vlu_survey_custom_comment";

const state = {
  username: "",
  password: "",
  studentName: "",
  surveys: [],
  expandedCourses: new Set(),
  busy: false,
  abortController: null,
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
  btnStop: document.getElementById("btnStop"),
  btnCheckStatuses: document.getElementById("btnCheckStatuses"),
  btnRescan: document.getElementById("btnRescan"),
  progressWrap: document.getElementById("progressWrap"),
  progressText: document.getElementById("progressText"),
  progressFill: document.getElementById("progressFill"),
  emptyState: document.getElementById("emptyState"),
  tableCard: document.getElementById("tableCard"),
  logCard: document.getElementById("logCard"),
  logList: document.getElementById("logList"),
  btnClearLog: document.getElementById("btnClearLog"),
  appVersion: document.getElementById("appVersion"),
  pingBadge: document.getElementById("pingBadge"),
  pingDot: document.getElementById("pingDot"),
  pingText: document.getElementById("pingText"),
  vluBlockBanner: document.getElementById("vluBlockBanner"),
  btnRetryPing: document.getElementById("btnRetryPing"),
  btnToggleExtGuide: document.getElementById("btnToggleExtGuide"),
  extGuideBox: document.getElementById("extGuideBox"),
  btnCopyExtUrl: document.getElementById("btnCopyExtUrl"),
  btnShowExtFallback: document.getElementById("btnShowExtFallback"),
  btnFeedback: document.getElementById("btnFeedback"),
  feedbackModal: document.getElementById("feedbackModal"),
  btnCloseFeedback: document.getElementById("btnCloseFeedback"),
  btnCopyFeedbackEmail: document.getElementById("btnCopyFeedbackEmail"),
};

// Restore non-sensitive rating preferences from localStorage
try {
  const savedMode = localStorage.getItem(PREF_MODE_KEY);
  if (savedMode && ["max", "high", "random_4_5"].includes(savedMode)) {
    els.ratingMode.value = savedMode;
  }
  const savedComment = localStorage.getItem(PREF_COMMENT_KEY);
  if (savedComment !== null) {
    els.customComment.value = savedComment;
  }
} catch (_) {}

els.ratingMode.addEventListener("change", () => {
  try {
    localStorage.setItem(PREF_MODE_KEY, els.ratingMode.value);
  } catch (_) {}
});

els.customComment.addEventListener("input", () => {
  try {
    localStorage.setItem(PREF_COMMENT_KEY, els.customComment.value);
  } catch (_) {}
});

let manualBannerOpen = false;

async function measurePing() {
  lastPingAt = Date.now();
  els.pingText.textContent = "Ping: đang đo...";
  els.pingDot.className = "ping-dot";
  try {
    const t0 = performance.now();
    const rHealth = await fetch("/api/health", { cache: "no-store" });
    const webMs = Math.round(performance.now() - t0);
    if (!rHealth.ok) throw new Error("health failed");

    const rPing = await fetch("/api/ping", { cache: "no-store" });
    const dPing = await rPing.json();
    const vluMs = dPing.vlu_ms;

    if (vluMs == null) {
      els.pingText.textContent = `Web ${webMs}ms · VLU lỗi`;
      els.pingDot.className = "ping-dot bad";
      els.vluBlockBanner.classList.remove("hidden");
      return;
    }

    if (!manualBannerOpen) {
      els.vluBlockBanner.classList.add("hidden");
    }
    els.pingText.textContent = `Web ${webMs}ms · VLU ${vluMs}ms`;
    const worst = Math.max(webMs, vluMs);
    els.pingDot.className = `ping-dot ${worst < 150 ? "good" : worst < 350 ? "warn" : "bad"}`;
  } catch (_) {
    els.pingText.textContent = "Ping: mất kết nối";
    els.pingDot.className = "ping-dot bad";
  }
}

els.pingBadge.addEventListener("click", measurePing);
els.btnRetryPing.addEventListener("click", () => {
  manualBannerOpen = false;
  measurePing();
});

els.btnToggleExtGuide.addEventListener("click", () => {
  const isHidden = els.extGuideBox.classList.toggle("hidden");
  els.btnToggleExtGuide.textContent = isHidden ? "Xem hướng dẫn cài" : "Ẩn hướng dẫn";
});

els.btnShowExtFallback.addEventListener("click", () => {
  manualBannerOpen = !manualBannerOpen;
  if (manualBannerOpen) {
    els.vluBlockBanner.classList.remove("hidden");
    els.extGuideBox.classList.remove("hidden");
    els.btnToggleExtGuide.textContent = "Ẩn hướng dẫn";
    els.vluBlockBanner.scrollIntoView({ behavior: "smooth", block: "nearest" });
  } else {
    els.vluBlockBanner.classList.add("hidden");
  }
});

els.btnCopyExtUrl.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText("chrome://extensions");
    els.btnCopyExtUrl.textContent = "Đã copy!";
    setTimeout(() => {
      els.btnCopyExtUrl.textContent = "Copy";
    }, 1800);
  } catch (_) {}
});

els.btnFeedback.addEventListener("click", () => {
  els.feedbackModal.classList.remove("hidden");
});

els.btnCloseFeedback.addEventListener("click", () => {
  els.feedbackModal.classList.add("hidden");
});

els.feedbackModal.addEventListener("click", (e) => {
  if (e.target === els.feedbackModal) {
    els.feedbackModal.classList.add("hidden");
  }
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !els.feedbackModal.classList.contains("hidden")) {
    els.feedbackModal.classList.add("hidden");
  }
});

els.btnCopyFeedbackEmail.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText("teonkrasie@gmail.com");
    els.btnCopyFeedbackEmail.textContent = "Đã copy!";
    setTimeout(() => {
      els.btnCopyFeedbackEmail.textContent = "Copy";
    }, 1800);
  } catch (_) {}
});

async function loadAppVersion() {
  try {
    const resp = await fetch("/api/version", { cache: "no-store" });
    if (!resp.ok) return;
    const data = await resp.json();
    if (data.version) {
      const parts = [`v${data.version}`];
      if (data.commit) parts.push(data.commit);
      if (data.region) parts.push(data.region);
      els.appVersion.textContent = parts.join(" · ");
    }
  } catch (_) {}
}

let lastPingAt = 0;
loadAppVersion();
measurePing();
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible" && Date.now() - lastPingAt > 60000) {
    measurePing();
  }
});

els.togglePwd.addEventListener("click", () => {
  const isPwd = els.password.type === "password";
  els.password.type = isPwd ? "text" : "password";
  els.togglePwd.textContent = isPwd ? "Ẩn" : "Hiện";
});

els.btnClearLog.addEventListener("click", () => {
  els.logList.innerHTML = "";
  els.logCard.classList.add("hidden");
});

els.btnStop.addEventListener("click", () => {
  if (state.abortController) {
    state.abortController.abort();
  }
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

function isRunnableStatus(status) {
  return status === "pending" || status === "error";
}

function statusBadgeHtml(survey) {
  const map = {
    pending: ["badge-pending", survey.status_label || "Chưa đánh giá"],
    running: ["badge-running", "Đang xử lý..."],
    voted: ["badge-voted", survey.status_label || "Đã đánh giá"],
    expired: ["badge-expired", survey.status_label || "Hết hạn"],
    not_in_course: ["badge-error", survey.status_label || "Không có đợt"],
    error: ["badge-error", survey.status_label || "Lỗi (bấm thử lại)"],
  };
  const [cls, label] = map[survey.status] || ["badge-pending", survey.status_label || survey.status];
  return `<span class="badge ${cls}">${escapeHtml(label)}</span>`;
}

function groupSurveysByCourse(surveys) {
  const groups = new Map();
  surveys.forEach((s, idx) => {
    const cleanTitle = (s.course_title || s.sid || "Môn học")
      .replace(/\s*\((Lý thuyết|Thực hành)\)\s*$/i, "")
      .trim();
    const key = `${cleanTitle}||${s.year_study || ""}||${s.term_id || ""}`;
    if (!groups.has(key)) {
      groups.set(key, {
        key,
        title: cleanTitle,
        year_study: s.year_study,
        term_id: s.term_id,
        items: [],
      });
    }
    groups.get(key).items.push({ survey: s, idx });
  });
  return Array.from(groups.values());
}

function renderSurveys() {
  const total = state.surveys.length;
  const runnable = state.surveys.filter((s) => isRunnableStatus(s.status)).length;
  const done = state.surveys.filter((s) => s.status === "voted").length;

  els.statTotal.textContent = total;
  els.statPending.textContent = runnable;
  els.statDone.textContent = done;
  els.pendingBtnCount.textContent = runnable;
  els.btnAutoAll.disabled = state.busy || runnable === 0;
  els.btnCheckStatuses.disabled = state.busy || total === 0;
  els.btnRescan.disabled = state.busy;
  els.btnStop.classList.toggle("hidden", !state.abortController);

  if (total === 0) {
    els.emptyState.classList.remove("hidden");
    els.tableCard.classList.add("hidden");
    return;
  }

  els.emptyState.classList.add("hidden");
  els.tableCard.classList.remove("hidden");

  const groups = groupSurveysByCourse(state.surveys);

  els.tableCard.innerHTML = groups
    .map((group) => {
      const isOpen = state.expandedCourses.has(group.key);
      const groupRunnable = group.items.filter((x) => isRunnableStatus(x.survey.status)).length;
      const groupDone = group.items.filter((x) => x.survey.status === "voted").length;
      const summaryBadge =
        groupRunnable > 0
          ? `<span class="badge badge-pending">${groupRunnable} / ${group.items.length} chưa đánh giá</span>`
          : `<span class="badge badge-voted">Đã hoàn thành (${groupDone}/${group.items.length})</span>`;

      const groupEvalBtn =
        groupRunnable > 0
          ? `<button
              type="button"
              class="btn btn-danger btn-sm"
              data-eval-course="${escapeHtml(group.key)}"
              ${state.busy ? "disabled" : ""}
            >Đánh giá môn này (${groupRunnable})</button>`
          : "";

      const rowsHtml = group.items
        .map(({ survey: s, idx }, rowNum) => {
          const canRun = isRunnableStatus(s.status) && !state.busy;
          const btnText = s.status === "error" ? "Thử lại" : "Đánh giá";
          return `
            <tr>
              <td>${rowNum + 1}</td>
              <td>
                <div class="course-name">${escapeHtml(s.professor_name)}</div>
                <div class="sub-meta">MGV: ${escapeHtml(s.professor_id)}</div>
              </td>
              <td>
                <div>${escapeHtml(s.course_type || "—")}</div>
                <div class="sub-meta">${escapeHtml(s.sid)}</div>
              </td>
              <td>${statusBadgeHtml(s)}</td>
              <td class="col-actions">
                <div class="row-actions">
                  <a class="link-ext" href="${escapeHtml(s.url)}" target="_blank" rel="noopener noreferrer">Mở phiếu</a>
                  <button
                    type="button"
                    class="btn btn-primary btn-sm"
                    data-eval-idx="${idx}"
                    ${canRun ? "" : "disabled"}
                  >${btnText}</button>
                </div>
              </td>
            </tr>
          `;
        })
        .join("");

      return `
        <div class="course-group ${isOpen ? "open" : ""}" data-course-key="${escapeHtml(group.key)}">
          <div class="course-header">
            <button type="button" class="course-toggle-btn" data-toggle-course="${escapeHtml(group.key)}">
              <span class="chevron">▶</span>
              <div>
                <div class="course-title">${escapeHtml(group.title)}</div>
                <div class="sub-meta">${escapeHtml(group.year_study || "")}${group.term_id ? " · " + escapeHtml(group.term_id) : ""} · ${group.items.length} giảng viên</div>
              </div>
            </button>
            <div class="course-header-right">
              ${summaryBadge}
              ${groupEvalBtn}
            </div>
          </div>
          <div class="course-body">
            <div class="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Giảng viên</th>
                    <th>Loại HP / Mã LHP</th>
                    <th>Trạng thái</th>
                    <th class="col-actions">Thao tác</th>
                  </tr>
                </thead>
                <tbody>${rowsHtml}</tbody>
              </table>
            </div>
          </div>
        </div>
      `;
    })
    .join("");

  els.tableCard.querySelectorAll("[data-toggle-course]").forEach((headerBtn) => {
    headerBtn.addEventListener("click", () => {
      const key = headerBtn.getAttribute("data-toggle-course");
      if (state.expandedCourses.has(key)) {
        state.expandedCourses.delete(key);
      } else {
        state.expandedCourses.add(key);
      }
      renderSurveys();
    });
  });

  els.tableCard.querySelectorAll("[data-eval-course]").forEach((courseBtn) => {
    courseBtn.addEventListener("click", async () => {
      const key = courseBtn.getAttribute("data-eval-course");
      const group = groupSurveysByCourse(state.surveys).find((g) => g.key === key);
      if (!group) return;
      const indices = group.items
        .filter((x) => isRunnableStatus(x.survey.status))
        .map((x) => x.idx);
      await evaluateBatch(indices, group.title);
    });
  });

  els.tableCard.querySelectorAll("[data-eval-idx]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const idx = Number(btn.getAttribute("data-eval-idx"));
      await evaluateOne(idx);
    });
  });
}

async function readNdjsonStream(resp, onEvent) {
  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() || "";
    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed) continue;
      onEvent(JSON.parse(trimmed));
    }
  }

  if (buffer.trim()) {
    onEvent(JSON.parse(buffer.trim()));
  }
}

async function scanAccount(isRescan = false) {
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
        is_rescan: isRescan,
      }),
    });
    const data = await resp.json();
    if (!resp.ok || !data.ok) {
      throw new Error(data.error || "Không thể quét khảo sát.");
    }

    state.studentName = data.student_name;
    state.surveys = data.surveys || [];

    const groups = groupSurveysByCourse(state.surveys);
    if (groups.length === 1) {
      state.expandedCourses.add(groups[0].key);
    }

    els.studentBadge.textContent = `${data.student_id} | ${data.student_name}`;
    els.studentBadge.classList.remove("hidden");
    els.resultsSection.classList.remove("hidden");

    const pending = state.surveys.filter((s) => isRunnableStatus(s.status)).length;
    addLog(
      `Đăng nhập thành công (${data.student_name}). Tìm thấy ${state.surveys.length} phiếu khảo sát (${pending} cần xử lý).`,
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

async function evaluateOne(idx) {
  const s = state.surveys[idx];
  if (!s || !isRunnableStatus(s.status) || state.busy) return false;

  state.busy = true;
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
    state.busy = false;
    renderSurveys();
  }
}

async function evaluateBatch(indices, label = "tất cả") {
  if (state.busy || indices.length === 0) return;

  const controller = new AbortController();
  state.abortController = controller;
  state.busy = true;
  els.progressWrap.classList.remove("hidden");

  let completed = 0;
  let success = 0;
  let aborted = false;

  const updateProgress = () => {
    const pct = Math.round((completed / indices.length) * 100);
    els.progressText.textContent = `Đang đánh giá ${completed} / ${indices.length} (Thành công: ${success})...`;
    els.progressFill.style.width = `${pct}%`;
  };

  updateProgress();
  renderSurveys();

  try {
    for (let start = 0; start < indices.length; start += STREAM_BATCH_SIZE) {
      if (controller.signal.aborted) {
        aborted = true;
        break;
      }
      const chunk = indices.slice(start, start + STREAM_BATCH_SIZE).map((idx) => ({
        idx,
        url: state.surveys[idx].url,
      }));

      const resp = await fetch("/api/evaluate-batch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          items: chunk,
          mode: els.ratingMode.value,
          custom_comment: els.customComment.value.trim(),
        }),
        signal: controller.signal,
      });

      if (!resp.ok) {
        throw new Error(`HTTP ${resp.status}`);
      }

      await readNdjsonStream(resp, (ev) => {
        const s = state.surveys[ev.idx];
        if (!s) return;
        if (ev.event === "start") {
          s.status = "running";
          renderSurveys();
        } else if (ev.event === "result") {
          completed += 1;
          if (ev.ok) {
            success += 1;
            s.status = "voted";
            s.status_label = "Đã đánh giá";
            addLog(`✓ ${s.professor_name} (${s.course_type || s.sid}): ${ev.message}`, "ok");
          } else {
            s.status = ev.status || "error";
            s.status_label = ev.message || "Thất bại";
            addLog(`✗ ${s.professor_name}: ${s.status_label}`, "err");
          }
          updateProgress();
          renderSurveys();
        }
      });
    }
  } catch (err) {
    if (err.name === "AbortError") {
      aborted = true;
    } else {
      addLog(`Lỗi luồng đánh giá: ${err.message}`, "err");
    }
  } finally {
    // Reset any still-running item back to pending if aborted mid-flight
    state.surveys.forEach((s) => {
      if (s.status === "running") {
        s.status = "pending";
        s.status_label = "Chưa đánh giá";
      }
    });
    state.abortController = null;
    state.busy = false;
    renderSurveys();
  }

  if (aborted) {
    els.progressText.textContent = `Đã dừng tại ${completed} / ${indices.length} phiếu (Thành công: ${success}).`;
    addLog(`Đã dừng theo yêu cầu (${success}/${indices.length} phiếu đã lưu).`, "err");
    return;
  }

  els.progressText.textContent = `Hoàn tất (${label}): ${success} / ${indices.length} phiếu thành công! Đang kiểm tra lại từ VLU...`;
  addLog(
    `Hoàn tất đánh giá (${label}): ${success}/${indices.length} phiếu thành công. Đang xác nhận lại trên VLU...`,
    success === indices.length ? "ok" : "err"
  );

  if (state.username && state.password) {
    await scanAccount(true);
    if (state.surveys.length === 0) {
      els.progressText.textContent = "Đã hoàn thành 100% — tất cả môn học đã mở khóa điểm!";
    }
  }
}

async function checkAllStatusesSequentially() {
  if (state.busy || state.surveys.length === 0) return;

  const controller = new AbortController();
  state.abortController = controller;
  state.busy = true;
  els.progressWrap.classList.remove("hidden");

  const total = state.surveys.length;
  let doneCount = 0;
  let aborted = false;

  els.progressText.textContent = `Đang kiểm tra trạng thái 0 / ${total}...`;
  els.progressFill.style.width = "0%";
  renderSurveys();

  try {
    const allIndices = state.surveys.map((_, idx) => idx);
    for (let start = 0; start < allIndices.length; start += STREAM_BATCH_SIZE) {
      if (controller.signal.aborted) {
        aborted = true;
        break;
      }
      const chunk = allIndices.slice(start, start + STREAM_BATCH_SIZE).map((idx) => ({
        idx,
        url: state.surveys[idx].url,
      }));

      const resp = await fetch("/api/status-batch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ items: chunk }),
        signal: controller.signal,
      });

      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);

      await readNdjsonStream(resp, (ev) => {
        const s = state.surveys[ev.idx];
        if (!s) return;
        if (ev.event === "start") {
          s.status = "running";
          renderSurveys();
        } else if (ev.event === "result") {
          doneCount += 1;
          s.status = ev.status || "error";
          s.status_label = ev.status_label || "Lỗi";
          els.progressText.textContent = `Đang kiểm tra trạng thái ${doneCount} / ${total}...`;
          els.progressFill.style.width = `${Math.round((doneCount / total) * 100)}%`;
          renderSurveys();
        }
      });
    }
  } catch (err) {
    if (err.name === "AbortError") {
      aborted = true;
    } else {
      addLog(`Lỗi kiểm tra trạng thái: ${err.message}`, "err");
    }
  } finally {
    state.surveys.forEach((s) => {
      if (s.status === "running") {
        s.status = "pending";
        s.status_label = "Chưa đánh giá";
      }
    });
    state.abortController = null;
    state.busy = false;
    renderSurveys();
  }

  const voted = state.surveys.filter((x) => x.status === "voted").length;
  const pending = state.surveys.filter((x) => isRunnableStatus(x.status)).length;
  if (aborted) {
    els.progressText.textContent = `Đã dừng kiểm tra (${doneCount}/${total}).`;
    addLog(`Đã dừng kiểm tra trạng thái tại ${doneCount}/${total}.`, "err");
  } else {
    els.progressText.textContent = `Đã kiểm tra xong: ${voted} đã đánh giá, ${pending} chưa đánh giá.`;
    addLog(`Kiểm tra chi tiết: ${voted}/${total} đã đánh giá, ${pending} chưa đánh giá.`, "ok");
  }
}

els.loginForm.addEventListener("submit", (e) => {
  e.preventDefault();
  state.username = els.username.value.trim();
  state.password = els.password.value;
  scanAccount();
});

els.btnCheckStatuses.addEventListener("click", () => {
  checkAllStatusesSequentially();
});

els.btnRescan.addEventListener("click", () => {
  if (state.username && state.password) {
    scanAccount(true);
  }
});

els.btnAutoAll.addEventListener("click", () => {
  const indices = state.surveys
    .map((s, idx) => (isRunnableStatus(s.status) ? idx : -1))
    .filter((idx) => idx >= 0);
  evaluateBatch(indices, "tất cả");
});
