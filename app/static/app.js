const state = {
  rows: [],
  categories: [],
  loaded: false,
};

const $ = (selector) => document.querySelector(selector);

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

async function api(url, options) {
  const response = await fetch(url, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.error || `请求失败（${response.status}）`);
  }
  return data;
}

let toastTimer = null;
function toast(message) {
  const element = $("#toast");
  element.textContent = message;
  element.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => element.classList.remove("show"), 1800);
}

async function copyText(text, button) {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
    } else {
      const area = document.createElement("textarea");
      area.value = text;
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      document.execCommand("copy");
      area.remove();
    }
    toast("已复制到剪贴板");
    if (button) {
      const original = button.textContent;
      button.textContent = "已复制";
      setTimeout(() => { button.textContent = original; }, 1200);
    }
  } catch (error) {
    toast("复制失败，请手动选择文本");
  }
}

function renderStats(stats) {
  $("#badgeTotal").textContent = stats.total;
  $("#badgeConvertible").textContent = stats.convertible;
  $("#badgeNon").textContent = stats.non_convertible;
  $("#statTotal").textContent = stats.total;
  $("#statConvertible").textContent = stats.convertible;
  $("#statNon").textContent = stats.non_convertible;
  const categoryNames = Object.keys(stats.categories || {});
  $("#statCats").textContent = categoryNames.length;

  const select = $("#filterCategory");
  categoryNames.sort((a, b) => a.localeCompare(b, "zh-Hans-CN"));
  select.innerHTML = '<option value="">全部分类</option>' +
    categoryNames.map((name) => `<option value="${escapeHtml(name)}">${escapeHtml(name)}（${stats.categories[name]}）</option>`).join("");
}

function filteredRows() {
  const query = $("#searchInput").value.trim().toLowerCase();
  const convertible = $("#filterConvertible").value;
  const category = $("#filterCategory").value;
  return state.rows.filter((row) => {
    if (convertible === "true" && !row["可转换"]) return false;
    if (convertible === "false" && row["可转换"]) return false;
    if (category && row["分类"] !== category) return false;
    if (query) {
      const haystack = `${row["题号"]} ${row["题目"]} ${row["查询语句"]}`.toLowerCase();
      if (!haystack.includes(query)) return false;
    }
    return true;
  });
}

function renderTable() {
  const body = $("#answerBody");
  const rows = filteredRows();
  $("#resultCount").textContent = `显示 ${rows.length} / ${state.rows.length} 题`;
  $("#tableFoot").textContent = `共 ${state.rows.length} 题 · 当前筛选 ${rows.length} 题`;

  if (!rows.length) {
    body.innerHTML = '<tr><td colspan="5" class="empty-cell">没有匹配的题目，试试调整关键词或筛选条件。</td></tr>';
    return;
  }

  body.innerHTML = rows.map((row) => {
    const index = state.rows.indexOf(row) + 1;
    const fixed = !row["可转换"];
    const queryHtml = fixed
      ? `<span class="tag-unconvertible">不可转换</span><span>${escapeHtml(row["查询语句"])}</span>`
      : escapeHtml(row["查询语句"]);
    return `
      <tr>
        <td class="cell-index"><span class="index-num">${String(index).padStart(3, "0")}</span></td>
        <td><span class="qid">${escapeHtml(row["题号"])}</span></td>
        <td><div class="question-text">${escapeHtml(row["题目"])}</div></td>
        <td><pre class="query-code${fixed ? " fixed" : ""}">${queryHtml}</pre></td>
        <td class="cell-copy">
          <button type="button" class="row-copy" data-index="${state.rows.indexOf(row)}" title="复制查询语句">复制</button>
        </td>
      </tr>`;
  }).join("");
}

function renderResult(result) {
  const box = $("#result");
  box.hidden = false;
  const ok = Boolean(result.convertible);
  const status = $("#resultStatus");
  status.textContent = ok ? "可转换" : "不可转换";
  status.classList.toggle("bad", !ok);
  $("#resultMeta").textContent = `规则 ${result.rule_id} · 置信度 ${Math.round((result.confidence || 0) * 100)}%`;
  $("#resultQuery").textContent = result.query;
  $("#resultExplain").textContent = result.explanation || "";
  const fields = result.fields || [];
  $("#resultFields").innerHTML = fields
    .map((field) => `<span class="field-chip">${escapeHtml(field)}</span>`)
    .join("");
}

async function runConvert(text) {
  const button = $("#convertBtn");
  button.disabled = true;
  try {
    const result = await api("/api/convert", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    renderResult(result);
  } catch (error) {
    toast(error.message || "转换请求失败");
  } finally {
    button.disabled = false;
  }
}

function bindEvents() {
  $("#convertForm").addEventListener("submit", (event) => {
    event.preventDefault();
    const text = $("#nlInput").value.trim();
    if (!text) {
      toast("请先输入自然语言需求");
      $("#nlInput").focus();
      return;
    }
    runConvert(text);
  });

  $("#nlInput").addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
      event.preventDefault();
      $("#convertForm").requestSubmit();
    }
  });

  document.querySelectorAll(".example").forEach((button) => {
    button.addEventListener("click", () => {
      $("#nlInput").value = button.dataset.text || "";
      runConvert($("#nlInput").value);
    });
  });

  $("#copyResult").addEventListener("click", (event) => {
    copyText($("#resultQuery").textContent, event.currentTarget);
  });

  $("#answerBody").addEventListener("click", (event) => {
    const button = event.target.closest(".row-copy");
    if (!button) return;
    const row = state.rows[Number(button.dataset.index)];
    if (row) copyText(row["查询语句"], button);
  });

  const rerender = () => renderTable();
  $("#searchInput").addEventListener("input", rerender);
  $("#filterConvertible").addEventListener("change", rerender);
  $("#filterCategory").addEventListener("change", rerender);
  $("#resetFilters").addEventListener("click", () => {
    $("#searchInput").value = "";
    $("#filterConvertible").value = "";
    $("#filterCategory").value = "";
    renderTable();
  });
}

async function init() {
  bindEvents();
  try {
    const [stats, questions] = await Promise.all([
      api("/api/stats"),
      api("/api/questions?limit=200"),
    ]);
    state.rows = questions.items || [];
    state.loaded = true;
    renderStats(stats);
    renderTable();
  } catch (error) {
    $("#resultCount").textContent = "加载失败";
    $("#answerBody").innerHTML = `<tr><td colspan="5" class="empty-cell">题库加载失败：${escapeHtml(error.message)}</td></tr>`;
  }
}

init();
