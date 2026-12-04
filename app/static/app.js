/* PyOverleaf Frontend Controller */

const state = {
  projects: [],
  currentProject: null,
  currentFile: null,
  dirty: false,
  aceEditor: null,
  isSettingEditorValue: false,
  darkMode: false,
  compilers: [],
  autoSaveTimer: null,
  isCompiling: false,
  view: "dashboard", // "dashboard" | "editor"
};

const els = {
  brandHomeBtn: document.getElementById("brandHomeBtn"),
  btnBackDashboard: document.getElementById("btnBackDashboard"),
  editorProjectPicker: document.getElementById("editorProjectPicker"),
  editorTopbarCenter: document.getElementById("editorTopbarCenter"),
  editorTopbarRight: document.getElementById("editorTopbarRight"),
  dashboardView: document.getElementById("dashboardView"),
  workspace: document.getElementById("workspace"),
  btnDashNewProject: document.getElementById("btnDashNewProject"),
  btnDashImportZip: document.getElementById("btnDashImportZip"),
  btnImportZipTop: document.getElementById("btnImportZipTop"),
  zipDropBanner: document.getElementById("zipDropBanner"),
  projectSearchInput: document.getElementById("projectSearchInput"),
  projectCountLabel: document.getElementById("projectCountLabel"),
  projectsTableBody: document.getElementById("projectsTableBody"),
  modalImportZip: document.getElementById("modalImportZip"),
  formImportZip: document.getElementById("formImportZip"),
  btnCancelImportZip: document.getElementById("btnCancelImportZip"),

  projectSelect: document.getElementById("projectSelect"),
  compilerSelect: document.getElementById("compilerSelect"),
  fastModeToggle: document.getElementById("fastModeToggle"),
  autoCompileToggle: document.getElementById("autoCompileToggle"),
  saveStatus: document.getElementById("saveStatus"),
  btnNewProject: document.getElementById("btnNewProject"),
  btnDeleteProject: document.getElementById("btnDeleteProject"),
  btnThemeToggle: document.getElementById("btnThemeToggle"),
  btnExportZip: document.getElementById("btnExportZip"),
  btnDownloadPdf: document.getElementById("btnDownloadPdf"),
  btnCompile: document.getElementById("btnCompile"),
  btnEmptyCompile: document.getElementById("btnEmptyCompile"),
  compileSpinner: document.getElementById("compileSpinner"),
  compileBtnText: document.getElementById("compileBtnText"),
  compileTimeBadge: document.getElementById("compileTimeBadge"),

  btnNewFile: document.getElementById("btnNewFile"),
  btnUploadTrigger: document.getElementById("btnUploadTrigger"),
  fileUploadInput: document.getElementById("fileUploadInput"),
  dropZone: document.getElementById("dropZone"),
  fileTree: document.getElementById("fileTree"),

  activeFileName: document.getElementById("activeFileName"),
  mainBadge: document.getElementById("mainBadge"),
  btnSetMain: document.getElementById("btnSetMain"),
  btnInsertFigure: document.getElementById("btnInsertFigure"),
  btnToggleLogs: document.getElementById("btnToggleLogs"),
  issueCountBadge: document.getElementById("issueCountBadge"),

  aceContainer: document.getElementById("aceEditorContainer"),
  fallbackEditor: document.getElementById("fallbackEditor"),
  imagePreviewPane: document.getElementById("imagePreviewPane"),
  previewImg: document.getElementById("previewImg"),
  previewMetaText: document.getElementById("previewMetaText"),
  latexSnippetCode: document.getElementById("latexSnippetCode"),
  btnCopySnippet: document.getElementById("btnCopySnippet"),

  logsDrawer: document.getElementById("logsDrawer"),
  logsSummary: document.getElementById("logsSummary"),
  issuesList: document.getElementById("issuesList"),
  rawLogOutput: document.getElementById("rawLogOutput"),
  btnCloseLogs: document.getElementById("btnCloseLogs"),

  pdfEmptyState: document.getElementById("pdfEmptyState"),
  pdfFrame: document.getElementById("pdfFrame"),

  modalNewProject: document.getElementById("modalNewProject"),
  formNewProject: document.getElementById("formNewProject"),
  btnCancelNewProject: document.getElementById("btnCancelNewProject"),

  modalNewFile: document.getElementById("modalNewFile"),
  formNewFile: document.getElementById("formNewFile"),
  btnCancelNewFile: document.getElementById("btnCancelNewFile"),

  toastContainer: document.getElementById("toastContainer"),
};

function toast(message, type = "info") {
  const node = document.createElement("div");
  node.className = `toast ${type}`;
  node.textContent = message;
  els.toastContainer.appendChild(node);
  setTimeout(() => node.remove(), 3500);
}

async function api(url, options = {}) {
  const res = await fetch(url, options);
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      detail = body.detail || detail;
    } catch {
      // ignore non-json
    }
    throw new Error(detail);
  }
  if (res.status === 204) return null;
  return res.json();
}

function asciiSafeFilename(name, fallback = "file") {
  const cleaned = (name || "")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/g, "d")
    .replace(/Đ/g, "D")
    .replace(/[^a-zA-Z0-9._-]+/g, "_")
    .replace(/^_+|_+$/g, "");
  return cleaned || fallback;
}

async function downloadViaBlob(url, filename, fileTypes = null) {
  if (window.pywebview?.api?.save_from_url) {
    try {
      const res = await window.pywebview.api.save_from_url(url, filename, fileTypes);
      if (res?.saved) {
        toast(`Đã lưu file: ${res.path}`, "success");
        return;
      }
      if (res?.cancelled) {
        return;
      }
      if (res?.error) {
        throw new Error(res.error);
      }
    } catch (err) {
      toast(`Lỗi lưu file: ${err.message}`, "error");
      return;
    }
  }

  try {
    const res = await fetch(url);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const blob = await res.blob();
    const blobUrl = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = blobUrl;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(blobUrl), 1500);
  } catch (err) {
    toast(`Lỗi tải xuống: ${err.message}`, "error");
  }
}

function initEditor() {
  if (window.ace) {
    const editor = window.ace.edit(els.aceContainer);
    editor.setTheme("ace/theme/chrome");
    editor.session.setMode("ace/mode/latex");
    editor.setOptions({
      fontSize: "14px",
      showPrintMargin: false,
      wrap: true,
      tabSize: 2,
      useSoftTabs: true,
      enableBasicAutocompletion: true,
      enableLiveAutocompletion: true,
    });
    const langTools = window.ace.require("ace/ext/language_tools");
    if (langTools) {
      langTools.addCompleter({
        identifierRegexps: [/[a-zA-Z_0-9.\-\/]/],
        getCompletions(_editor, session, pos, _prefix, callback) {
          const files = state.currentProject?.files || [];
          const lineUpToCursor = session.getLine(pos.row).slice(0, pos.column);
          const inIncludeGraphics = /\\includegraphics(?:\[[^\]]*\])?\{[^}]*$/.test(lineUpToCursor);
          const suggestions = [];
          const seen = new Set();

          for (const f of files) {
            if (!isImagePath(f.path)) continue;
            const addSuggestion = (val, score, meta) => {
              if (seen.has(val)) return;
              seen.add(val);
              suggestions.push({ caption: val, value: val, score, meta });
            };
            addSuggestion(f.path, inIncludeGraphics ? 1000 : 800, "Ảnh dự án");
            const base = f.path.split("/").pop();
            if (base && base !== f.path) {
              addSuggestion(base, inIncludeGraphics ? 950 : 750, "Ảnh (tên ngắn)");
            }
          }
          callback(null, suggestions);
        },
      });
    }
    editor.on("change", () => {
      if (state.isSettingEditorValue) return;
      markDirty();
    });
    editor.commands.addCommand({
      name: "saveAndCompile",
      bindKey: { win: "Ctrl-S", mac: "Command-S" },
      exec: () => saveAndCompile(),
    });
    editor.commands.addCommand({
      name: "quickCompile",
      bindKey: { win: "Ctrl-Enter", mac: "Command-Enter" },
      exec: () => saveAndCompile(),
    });
    state.aceEditor = editor;
  } else {
    els.aceContainer.classList.add("hidden");
    els.fallbackEditor.classList.remove("hidden");
    els.fallbackEditor.addEventListener("input", () => {
      if (!state.isSettingEditorValue) markDirty();
    });
  }
}

function getEditorValue() {
  if (state.aceEditor) return state.aceEditor.getValue();
  return els.fallbackEditor.value;
}

function setEditorValue(val) {
  state.isSettingEditorValue = true;
  if (state.aceEditor) {
    state.aceEditor.setValue(val || "", -1);
  } else {
    els.fallbackEditor.value = val || "";
  }
  state.isSettingEditorValue = false;
}

function insertAtCursor(snippet) {
  if (state.aceEditor) {
    state.aceEditor.insert(snippet);
    state.aceEditor.focus();
  } else {
    const ta = els.fallbackEditor;
    const start = ta.selectionStart || 0;
    const end = ta.selectionEnd || 0;
    ta.value = ta.value.slice(0, start) + snippet + ta.value.slice(end);
    markDirty();
  }
}

function markDirty() {
  state.dirty = true;
  els.saveStatus.textContent = "Chưa lưu...";
  els.saveStatus.classList.add("unsaved");
  clearTimeout(state.autoSaveTimer);
  state.autoSaveTimer = setTimeout(async () => {
    await saveCurrentFile(true);
    if (els.autoCompileToggle.checked && !state.isCompiling) {
      await compileCurrentProject(true);
    }
  }, 900);
}

function markSaved() {
  state.dirty = false;
  els.saveStatus.textContent = "Đã lưu DB";
  els.saveStatus.classList.remove("unsaved");
}

async function loadCompilers() {
  const data = await api("/api/compilers");
  state.compilers = data.compilers;
  els.compilerSelect.innerHTML = "";
  for (const c of state.compilers) {
    const opt = document.createElement("option");
    opt.value = c.name;
    opt.textContent = c.available ? c.name : `${c.name} (chưa cài)`;
    opt.disabled = !c.available;
    els.compilerSelect.appendChild(opt);
  }
}

async function showDashboard() {
  if (state.dirty && state.currentFile && !state.currentFile.is_binary) {
    await saveCurrentFile(true);
  }
  state.view = "dashboard";
  els.dashboardView.classList.remove("hidden");
  els.workspace.classList.add("hidden");
  els.btnBackDashboard.classList.add("hidden");
  els.editorProjectPicker.classList.add("hidden");
  els.editorTopbarCenter.classList.add("hidden");
  els.editorTopbarRight.classList.add("hidden");
  await loadProjects(null, false);
  renderDashboardTable();
}

async function showEditor(projectId) {
  state.view = "editor";
  els.dashboardView.classList.add("hidden");
  els.workspace.classList.remove("hidden");
  els.btnBackDashboard.classList.remove("hidden");
  els.editorProjectPicker.classList.remove("hidden");
  els.editorTopbarCenter.classList.remove("hidden");
  els.editorTopbarRight.classList.remove("hidden");
  await loadProjects(projectId, true);
  if (state.aceEditor) state.aceEditor.resize();
}

function formatDateTime(isoStr) {
  try {
    return new Date(isoStr).toLocaleString("vi-VN", {
      dateStyle: "short",
      timeStyle: "short",
    });
  } catch {
    return isoStr || "";
  }
}

function renderDashboardTable() {
  const q = (els.projectSearchInput.value || "").trim().toLowerCase();
  const filtered = state.projects.filter(
    (p) =>
      p.name.toLowerCase().includes(q) ||
      (p.description || "").toLowerCase().includes(q)
  );
  els.projectCountLabel.textContent = `${filtered.length} / ${state.projects.length} dự án`;
  els.projectsTableBody.innerHTML = "";

  if (filtered.length === 0) {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td colspan="6" style="text-align:center; padding:28px; color:var(--text-muted);">Không có dự án nào phù hợp. Hãy tạo mới hoặc import file .zip!</td>`;
    els.projectsTableBody.appendChild(tr);
    return;
  }

  for (const p of filtered) {
    const tr = document.createElement("tr");

    const tdName = document.createElement("td");
    const openBtn = document.createElement("button");
    openBtn.className = "proj-title-link";
    openBtn.textContent = p.name;
    openBtn.onclick = () => showEditor(p.id);
    tdName.appendChild(openBtn);
    if (p.description) {
      const desc = document.createElement("div");
      desc.className = "proj-desc";
      desc.textContent = p.description;
      tdName.appendChild(desc);
    }

    const tdMain = document.createElement("td");
    tdMain.innerHTML = `<code>${p.main_file}</code> <span class="muted-text">(${p.compiler})</span>`;

    const tdCount = document.createElement("td");
    tdCount.textContent = `${p.file_count} tệp`;

    const tdStatus = document.createElement("td");
    const pill = document.createElement("span");
    const st = p.last_status || "none";
    pill.className = `status-pill ${st}`;
    pill.textContent = st === "success" ? "Thành công" : st === "error" ? "Có lỗi" : "Chưa biên dịch";
    tdStatus.appendChild(pill);

    const tdTime = document.createElement("td");
    tdTime.className = "muted-text";
    tdTime.textContent = formatDateTime(p.updated_at);

    const tdActions = document.createElement("td");
    const actWrap = document.createElement("div");
    actWrap.className = "row-actions";

    const btnOpen = document.createElement("button");
    btnOpen.className = "icon-btn icon-btn-accent";
    btnOpen.textContent = "Mở";
    btnOpen.onclick = () => showEditor(p.id);
    actWrap.appendChild(btnOpen);

    if (p.has_pdf) {
      const aPdf = document.createElement("button");
      aPdf.className = "icon-btn";
      aPdf.textContent = "PDF";
      aPdf.title = "Tải file PDF";
      aPdf.onclick = () =>
        downloadViaBlob(
          `/api/projects/${p.id}/pdf?download=true`,
          `${asciiSafeFilename(p.name, "document")}.pdf`,
          ["PDF files (*.pdf)", "All files (*.*)"]
        );
      actWrap.appendChild(aPdf);
    }

    const aZip = document.createElement("button");
    aZip.className = "icon-btn";
    aZip.textContent = "ZIP";
    aZip.title = "Tải toàn bộ dự án (.zip)";
    aZip.onclick = () =>
      downloadViaBlob(
        `/api/projects/${p.id}/export`,
        `${asciiSafeFilename(p.name, "project")}.zip`,
        ["ZIP archives (*.zip)", "All files (*.*)"]
      );
    actWrap.appendChild(aZip);

    const btnRename = document.createElement("button");
    btnRename.className = "icon-btn";
    btnRename.textContent = "Đổi tên";
    btnRename.onclick = async () => {
      const newName = prompt("Nhập tên dự án mới:", p.name);
      if (!newName || newName.trim() === p.name) return;
      await api(`/api/projects/${p.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: newName.trim() }),
      });
      await loadProjects(null, false);
      renderDashboardTable();
      toast("Đã đổi tên dự án", "success");
    };
    actWrap.appendChild(btnRename);

    const btnDel = document.createElement("button");
    btnDel.className = "icon-btn";
    btnDel.style.color = "var(--danger)";
    btnDel.textContent = "Xóa";
    btnDel.onclick = async () => {
      if (!confirm(`Xóa toàn bộ dự án "${p.name}"?`)) return;
      await api(`/api/projects/${p.id}`, { method: "DELETE" });
      await loadProjects(null, false);
      renderDashboardTable();
      toast("Đã xóa dự án");
    };
    actWrap.appendChild(btnDel);

    tdActions.appendChild(actWrap);
    tr.append(tdName, tdMain, tdCount, tdStatus, tdTime, tdActions);
    els.projectsTableBody.appendChild(tr);
  }
}

async function importZipArchive(file, customName = "") {
  const formData = new FormData();
  formData.append("file", file);
  if (customName) formData.append("name", customName);

  const created = await api("/api/projects/import", {
    method: "POST",
    body: formData,
  });
  toast(`Đã import "${created.name}" (${created.files.length} tệp)`, "success");
  await showEditor(created.id);
}

async function loadProjects(selectId = null, autoOpen = true) {
  state.projects = await api("/api/projects");
  els.projectSelect.innerHTML = "";
  for (const p of state.projects) {
    const opt = document.createElement("option");
    opt.value = p.id;
    opt.textContent = p.name;
    els.projectSelect.appendChild(opt);
  }
  if (!autoOpen) return;
  if (state.projects.length === 0) {
    state.currentProject = null;
    els.fileTree.innerHTML = "";
    await showDashboard();
    return;
  }
  const targetId = selectId || state.projects[0].id;
  els.projectSelect.value = String(targetId);
  await openProject(targetId);
}

async function openProject(projectId) {
  const proj = await api(`/api/projects/${projectId}`);
  state.currentProject = proj;
  els.compilerSelect.value = proj.compiler;
  els.btnExportZip.href = `/api/projects/${proj.id}/export`;

  renderFileTree();
  updatePdfPane(proj.has_pdf ? `/api/projects/${proj.id}/pdf?t=${Date.now()}` : null);

  if (proj.last_log) {
    els.rawLogOutput.textContent = proj.last_log;
    els.logsSummary.textContent = proj.last_status === "success" ? "Biên dịch thành công" : "Có lỗi biên dịch";
  } else {
    els.rawLogOutput.textContent = "";
    els.logsSummary.textContent = "Chưa biên dịch";
  }

  // Open main_file or first text file
  const mainFile = proj.files.find((f) => f.path === proj.main_file) || proj.files[0];
  if (mainFile) {
    await openFile(mainFile);
  } else {
    state.currentFile = null;
    setEditorValue("");
  }
}

function isImagePath(path) {
  return /\.(png|jpe?g|gif|webp|svg|bmp)$/i.test(path);
}

function renderFileTree() {
  const proj = state.currentProject;
  if (!proj) return;
  els.fileTree.innerHTML = "";

  // Group files by top-level folder
  const groups = new Map();
  for (const f of proj.files) {
    const parts = f.path.split("/");
    const folder = parts.length > 1 ? parts.slice(0, -1).join("/") : "";
    if (!groups.has(folder)) groups.set(folder, []);
    groups.get(folder).push(f);
  }

  const sortedFolders = Array.from(groups.keys()).sort((a, b) => {
    if (a === "") return -1;
    if (b === "") return 1;
    return a.localeCompare(b);
  });

  for (const folder of sortedFolders) {
    if (folder) {
      const fHeader = document.createElement("div");
      fHeader.className = "tree-folder";
      fHeader.textContent = `📁 ${folder}/`;
      els.fileTree.appendChild(fHeader);
    }

    for (const f of groups.get(folder)) {
      const row = document.createElement("div");
      row.className = "tree-item" + (state.currentFile?.id === f.id ? " active" : "");

      const label = document.createElement("div");
      label.className = "tree-item-label";

      const tag = document.createElement("span");
      const ext = f.path.split(".").pop().toLowerCase();
      tag.className = "file-tag " + (isImagePath(f.path) ? "img" : ext === "tex" ? "tex" : "");
      tag.textContent = ext.toUpperCase();

      const nameSpan = document.createElement("span");
      nameSpan.textContent = folder ? f.path.slice(folder.length + 1) : f.path;
      nameSpan.title = f.path;

      label.appendChild(tag);
      label.appendChild(nameSpan);
      row.appendChild(label);

      const actions = document.createElement("div");
      actions.className = "tree-item-actions";

      if (isImagePath(f.path)) {
        const insertBtn = document.createElement("button");
        insertBtn.className = "mini-btn";
        insertBtn.title = "Chèn \\includegraphics vào main.tex";
        insertBtn.textContent = "+TeX";
        insertBtn.onclick = (e) => {
          e.stopPropagation();
          insertImageSnippetIntoMain(f.path);
        };
        actions.appendChild(insertBtn);
      }

      const dlBtn = document.createElement("button");
      dlBtn.className = "mini-btn";
      dlBtn.title = "Tải file này về máy";
      dlBtn.textContent = "↓";
      dlBtn.onclick = (e) => {
        e.stopPropagation();
        const baseName = f.path.split("/").pop() || "file";
        downloadViaBlob(`/api/projects/${proj.id}/files/${f.id}/download`, baseName);
      };

      const renameBtn = document.createElement("button");
      renameBtn.className = "mini-btn";
      renameBtn.title = "Đổi tên";
      renameBtn.textContent = "✎";
      renameBtn.onclick = (e) => {
        e.stopPropagation();
        renameFile(f);
      };

      const delBtn = document.createElement("button");
      delBtn.className = "mini-btn del";
      delBtn.title = "Xóa file";
      delBtn.textContent = "✕";
      delBtn.onclick = (e) => {
        e.stopPropagation();
        deleteFile(f);
      };

      actions.appendChild(dlBtn);
      actions.appendChild(renameBtn);
      actions.appendChild(delBtn);
      row.appendChild(actions);

      row.onclick = () => openFile(f);
      els.fileTree.appendChild(row);
    }
  }
}

async function openFile(fileMeta) {
  if (state.dirty && state.currentFile && !state.currentFile.is_binary) {
    await saveCurrentFile(true);
  }

  state.currentFile = fileMeta;
  els.activeFileName.textContent = fileMeta.path;

  const isMain = state.currentProject.main_file === fileMeta.path;
  els.mainBadge.classList.toggle("hidden", !isMain);
  const canBeMain = !fileMeta.is_binary && fileMeta.path.endsWith(".tex") && !isMain;
  els.btnSetMain.classList.toggle("hidden", !canBeMain);

  renderFileTree();

  if (fileMeta.is_binary && isImagePath(fileMeta.path)) {
    els.imagePreviewPane.classList.remove("hidden");
    els.btnInsertFigure.classList.remove("hidden");
    els.previewImg.src = `/api/projects/${state.currentProject.id}/raw/${encodeURI(fileMeta.path)}?t=${Date.now()}`;
    const kb = (fileMeta.size_bytes / 1024).toFixed(1);
    els.previewMetaText.textContent = `${fileMeta.path} — ${kb} KB (${fileMeta.mime_type})`;
    els.latexSnippetCode.textContent = `\\includegraphics[width=0.75\\textwidth]{${fileMeta.path}}`;
  } else if (fileMeta.is_binary) {
    els.imagePreviewPane.classList.add("hidden");
    els.btnInsertFigure.classList.add("hidden");
    setEditorValue(`% Binary file: ${fileMeta.path} (${fileMeta.size_bytes} bytes)`);
  } else {
    els.imagePreviewPane.classList.add("hidden");
    els.btnInsertFigure.classList.add("hidden");
    const detail = await api(`/api/projects/${state.currentProject.id}/files/${fileMeta.id}`);
    setEditorValue(detail.content_text || "");
    markSaved();
  }
}

async function saveCurrentFile(silent = false) {
  if (!state.currentProject || !state.currentFile || state.currentFile.is_binary) return;
  if (!state.dirty && silent) return;

  const content = getEditorValue();
  await api(`/api/projects/${state.currentProject.id}/files/${state.currentFile.id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ content_text: content }),
  });
  markSaved();
  if (!silent) toast("Đã lưu thay đổi vào database", "success");
}

async function saveAndCompile() {
  if (!state.currentProject) return;
  await saveCurrentFile(true);
  await compileCurrentProject();
}

async function compileCurrentProject(silent = false) {
  if (!state.currentProject || state.isCompiling) return;
  state.isCompiling = true;
  els.btnCompile.disabled = true;
  els.compileSpinner.classList.remove("hidden");
  els.compileBtnText.textContent = "Đang biên dịch...";

  try {
    const res = await api(`/api/projects/${state.currentProject.id}/compile`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ fast_mode: els.fastModeToggle.checked }),
    });

    els.compileTimeBadge.textContent = `${res.compiler} • ${res.duration_ms} ms`;
    els.rawLogOutput.textContent = res.log || "";
    renderIssues(res.issues || []);

    if (res.status === "success" && res.pdf_url) {
      updatePdfPane(res.pdf_url);
      els.logsSummary.textContent = `Biên dịch thành công (${res.duration_ms} ms)`;
      if (!silent) toast(`Biên dịch PDF thành công (${res.duration_ms} ms)!`, "success");
    } else {
      els.logsSummary.textContent = `Biên dịch lỗi (${res.issues.length} vấn đề)`;
      els.logsDrawer.classList.remove("hidden");
      if (!silent) toast("Biên dịch có lỗi. Xem Logs bên dưới.", "error");
    }
  } catch (err) {
    toast(err.message, "error");
  } finally {
    state.isCompiling = false;
    els.btnCompile.disabled = false;
    els.compileSpinner.classList.add("hidden");
    els.compileBtnText.textContent = "Recompile";
  }
}

function updatePdfPane(pdfUrl) {
  if (pdfUrl) {
    els.pdfEmptyState.classList.add("hidden");
    els.pdfFrame.classList.remove("hidden");
    els.pdfFrame.src = pdfUrl;
    els.btnDownloadPdf.classList.remove("disabled");
    els.btnDownloadPdf.href = `/api/projects/${state.currentProject.id}/pdf?download=true`;
  } else {
    els.pdfEmptyState.classList.remove("hidden");
    els.pdfFrame.classList.add("hidden");
    els.pdfFrame.src = "about:blank";
    els.btnDownloadPdf.classList.add("disabled");
    els.btnDownloadPdf.href = "#";
  }
}

function renderIssues(issues) {
  els.issuesList.innerHTML = "";
  const errCount = issues.filter((i) => i.level === "error").length;
  if (issues.length > 0) {
    els.issueCountBadge.textContent = String(issues.length);
    els.issueCountBadge.classList.remove("hidden");
  } else {
    els.issueCountBadge.classList.add("hidden");
  }

  for (const issue of issues) {
    const row = document.createElement("div");
    row.className = `issue-row ${issue.level}`;
    const loc = issue.line ? `Dòng ${issue.line}: ` : "";
    row.textContent = `[${issue.level.toUpperCase()}] ${loc}${issue.message}`;
    if (issue.line && state.aceEditor) {
      row.onclick = () => {
        state.aceEditor.gotoLine(issue.line, 0, true);
        state.aceEditor.focus();
      };
    }
    els.issuesList.appendChild(row);
  }
  if (errCount > 0) {
    els.logsDrawer.classList.remove("hidden");
  }
}

async function insertImageSnippetIntoMain(imagePath) {
  if (!state.currentProject) return;
  const snippet = `\n\\begin{figure}[htbp]\n    \\centering\n    \\includegraphics[width=0.75\\textwidth]{${imagePath}}\n    \\caption{Mô tả hình ảnh}\n\\end{figure}\n`;

  // If currently editing a .tex file, insert at cursor; otherwise switch to main.tex and insert
  if (state.currentFile && !state.currentFile.is_binary && state.currentFile.path.endsWith(".tex")) {
    insertAtCursor(snippet);
    await saveCurrentFile(true);
    toast(`Đã chèn ảnh ${imagePath} vào ${state.currentFile.path}`, "success");
    return;
  }

  const mainFile = state.currentProject.files.find((f) => f.path === state.currentProject.main_file);
  if (mainFile) {
    await openFile(mainFile);
    const val = getEditorValue();
    const endDocIdx = val.lastIndexOf("\\end{document}");
    if (endDocIdx !== -1) {
      const updated = val.slice(0, endDocIdx) + snippet + "\n" + val.slice(endDocIdx);
      setEditorValue(updated);
      markDirty();
      await saveCurrentFile(true);
    } else {
      insertAtCursor(snippet);
      await saveCurrentFile(true);
    }
    toast(`Đã chèn ảnh ${imagePath} vào ${mainFile.path}`, "success");
  }
}

async function uploadFiles(fileList) {
  if (!state.currentProject || !fileList || fileList.length === 0) return;
  const formData = new FormData();
  for (const file of fileList) {
    formData.append("files", file);
  }
  try {
    const uploaded = await api(`/api/projects/${state.currentProject.id}/upload`, {
      method: "POST",
      body: formData,
    });
    const proj = await api(`/api/projects/${state.currentProject.id}`);
    state.currentProject = proj;
    renderFileTree();
    toast(`Đã tải lên ${uploaded.length} tệp vào database`, "success");
    if (uploaded.length === 1) {
      await openFile(uploaded[0]);
    }
  } catch (err) {
    toast(`Lỗi tải lên: ${err.message}`, "error");
  }
}

async function renameFile(fileMeta) {
  const newPath = prompt("Nhập tên/đường dẫn mới:", fileMeta.path);
  if (!newPath || newPath.trim() === fileMeta.path) return;
  try {
    await api(`/api/projects/${state.currentProject.id}/files/${fileMeta.id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ new_path: newPath.trim() }),
    });
    await openProject(state.currentProject.id);
    toast("Đã đổi tên tệp", "success");
  } catch (err) {
    toast(err.message, "error");
  }
}

async function deleteFile(fileMeta) {
  if (!confirm(`Xóa tệp "${fileMeta.path}" khỏi dự án?`)) return;
  try {
    await api(`/api/projects/${state.currentProject.id}/files/${fileMeta.id}`, {
      method: "DELETE",
    });
    await openProject(state.currentProject.id);
    toast("Đã xóa tệp", "success");
  } catch (err) {
    toast(err.message, "error");
  }
}

function setupSplitters() {
  const workspace = document.getElementById("workspace");
  const paneFiles = document.getElementById("paneFiles");
  const panePdf = document.getElementById("panePdf");
  const pdfFrame = document.getElementById("pdfFrame");

  function attachSplitter(splitterId, isRight = false) {
    const splitter = document.getElementById(splitterId);
    let dragging = false;

    const endDrag = (e) => {
      if (!dragging) return;
      dragging = false;
      splitter.classList.remove("active");
      document.body.style.cursor = "";
      document.body.style.userSelect = "";
      if (pdfFrame) pdfFrame.style.pointerEvents = "";
      if (e?.pointerId !== undefined && splitter.hasPointerCapture?.(e.pointerId)) {
        splitter.releasePointerCapture(e.pointerId);
      }
      if (state.aceEditor) state.aceEditor.resize();
    };

    splitter.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      dragging = true;
      splitter.classList.add("active");
      document.body.style.cursor = "col-resize";
      document.body.style.userSelect = "none";
      if (pdfFrame) pdfFrame.style.pointerEvents = "none";
      splitter.setPointerCapture?.(e.pointerId);
    });

    splitter.addEventListener("pointermove", (e) => {
      if (!dragging) return;
      const rect = workspace.getBoundingClientRect();
      if (!isRight) {
        const maxLeft = Math.max(200, rect.width - 520);
        const w = Math.max(180, Math.min(maxLeft, e.clientX - rect.left));
        paneFiles.style.flex = `0 0 ${w}px`;
        paneFiles.style.width = `${w}px`;
      } else {
        const filesW = paneFiles.getBoundingClientRect().width;
        const maxRight = Math.max(220, rect.width - filesW - 230);
        const rightW = Math.max(220, Math.min(maxRight, rect.right - e.clientX));
        panePdf.style.flex = `0 0 ${rightW}px`;
        panePdf.style.width = `${rightW}px`;
      }
      if (state.aceEditor) state.aceEditor.resize();
    });

    splitter.addEventListener("pointerup", endDrag);
    splitter.addEventListener("pointercancel", endDrag);
    window.addEventListener("blur", endDrag);
  }

  attachSplitter("splitterLeft", false);
  attachSplitter("splitterRight", true);
}

function bindEvents() {
  els.projectSelect.addEventListener("change", () => openProject(Number(els.projectSelect.value)));

  els.compilerSelect.addEventListener("change", async () => {
    if (!state.currentProject) return;
    await api(`/api/projects/${state.currentProject.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ compiler: els.compilerSelect.value }),
    });
    state.currentProject.compiler = els.compilerSelect.value;
    toast(`Đã chuyển compiler sang ${els.compilerSelect.value}`);
  });

  els.btnCompile.addEventListener("click", saveAndCompile);
  els.btnEmptyCompile.addEventListener("click", saveAndCompile);

  els.btnSetMain.addEventListener("click", async () => {
    if (!state.currentProject || !state.currentFile) return;
    await api(`/api/projects/${state.currentProject.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ main_file: state.currentFile.path }),
    });
    state.currentProject.main_file = state.currentFile.path;
    els.mainBadge.classList.remove("hidden");
    els.btnSetMain.classList.add("hidden");
    toast(`Đã đặt ${state.currentFile.path} làm file chính`, "success");
  });

  els.btnInsertFigure.addEventListener("click", () => {
    if (state.currentFile) insertImageSnippetIntoMain(state.currentFile.path);
  });
  els.btnCopySnippet.addEventListener("click", () => {
    if (state.currentFile) insertImageSnippetIntoMain(state.currentFile.path);
  });

  els.btnToggleLogs.addEventListener("click", () => els.logsDrawer.classList.toggle("hidden"));
  els.btnCloseLogs.addEventListener("click", () => els.logsDrawer.classList.add("hidden"));

  els.btnThemeToggle.addEventListener("click", () => {
    state.darkMode = !state.darkMode;
    document.body.classList.toggle("dark", state.darkMode);
    if (state.aceEditor) {
      state.aceEditor.setTheme(state.darkMode ? "ace/theme/tomorrow_night" : "ace/theme/chrome");
    }
  });

  els.btnExportZip.addEventListener("click", (e) => {
    e.preventDefault();
    if (!state.currentProject) return;
    downloadViaBlob(
      `/api/projects/${state.currentProject.id}/export`,
      `${asciiSafeFilename(state.currentProject.name, "project")}.zip`,
      ["ZIP archives (*.zip)", "All files (*.*)"]
    );
  });

  els.btnDownloadPdf.addEventListener("click", (e) => {
    e.preventDefault();
    if (!state.currentProject || els.btnDownloadPdf.classList.contains("disabled")) return;
    downloadViaBlob(
      `/api/projects/${state.currentProject.id}/pdf?download=true`,
      `${asciiSafeFilename(state.currentProject.name, "document")}.pdf`,
      ["PDF files (*.pdf)", "All files (*.*)"]
    );
  });

  // Upload button & drag-drop (both dropZone and entire left file pane)
  els.btnUploadTrigger.addEventListener("click", () => els.fileUploadInput.click());
  els.fileUploadInput.addEventListener("change", (e) => {
    uploadFiles(e.target.files);
    e.target.value = "";
  });

  const paneFiles = document.getElementById("paneFiles");
  [els.dropZone, paneFiles].forEach((zone) => {
    ["dragenter", "dragover"].forEach((ev) => {
      zone.addEventListener(ev, (e) => {
        e.preventDefault();
        els.dropZone.classList.add("dragover");
      });
    });
    ["dragleave", "drop"].forEach((ev) => {
      zone.addEventListener(ev, (e) => {
        e.preventDefault();
        els.dropZone.classList.remove("dragover");
      });
    });
  });
  paneFiles.addEventListener("drop", (e) => {
    e.preventDefault();
    if (e.dataTransfer?.files?.length) {
      uploadFiles(e.dataTransfer.files);
    }
  });

  // Dashboard & Navigation
  els.brandHomeBtn.addEventListener("click", showDashboard);
  els.btnBackDashboard.addEventListener("click", showDashboard);
  els.projectSearchInput.addEventListener("input", renderDashboardTable);
  els.btnDashNewProject.addEventListener("click", () => els.modalNewProject.classList.remove("hidden"));

  let droppedZipFile = null;
  const importZipDropArea = document.getElementById("importZipDropArea");
  const importZipDropLabel = document.getElementById("importZipDropLabel");
  const importZipFileInput = document.getElementById("importZipFile");
  const resetImportModal = () => {
    droppedZipFile = null;
    els.formImportZip.reset();
    importZipDropLabel.innerHTML = 'Kéo &amp; thả file <strong>.zip</strong> vào đây hoặc bấm để chọn file';
  };
  const setSelectedZipFile = (file) => {
    if (!file) return;
    droppedZipFile = file;
    importZipDropLabel.innerHTML = `Đã chọn: <strong>${file.name}</strong>`;
    const nameInput = document.getElementById("importZipName");
    if (!nameInput.value.trim()) {
      nameInput.value = file.name.replace(/\.zip$/i, "");
    }
  };

  els.btnDashImportZip.addEventListener("click", () => {
    resetImportModal();
    els.modalImportZip.classList.remove("hidden");
  });
  els.btnImportZipTop.addEventListener("click", () => {
    resetImportModal();
    els.modalImportZip.classList.remove("hidden");
  });
  els.btnCancelImportZip.addEventListener("click", () => els.modalImportZip.classList.add("hidden"));

  importZipDropArea.addEventListener("click", () => importZipFileInput.click());
  importZipFileInput.addEventListener("change", (e) => {
    if (e.target.files?.[0]) setSelectedZipFile(e.target.files[0]);
  });
  ["dragenter", "dragover"].forEach((ev) => {
    importZipDropArea.addEventListener(ev, (e) => {
      e.preventDefault();
      importZipDropArea.classList.add("dragover");
    });
  });
  ["dragleave", "drop"].forEach((ev) => {
    importZipDropArea.addEventListener(ev, (e) => {
      e.preventDefault();
      importZipDropArea.classList.remove("dragover");
    });
  });
  importZipDropArea.addEventListener("drop", (e) => {
    const file = e.dataTransfer?.files?.[0];
    if (file) setSelectedZipFile(file);
  });

  els.formImportZip.addEventListener("submit", async (e) => {
    e.preventDefault();
    const nameInput = document.getElementById("importZipName");
    const targetFile = droppedZipFile || importZipFileInput.files?.[0];
    if (!targetFile) {
      toast("Vui lòng chọn hoặc kéo thả file .zip trước", "error");
      return;
    }
    try {
      els.modalImportZip.classList.add("hidden");
      await importZipArchive(targetFile, nameInput.value.trim());
      resetImportModal();
    } catch (err) {
      toast(`Lỗi import ZIP: ${err.message}`, "error");
    }
  });

  ["dragenter", "dragover"].forEach((ev) => {
    els.zipDropBanner.addEventListener(ev, (e) => {
      e.preventDefault();
      els.zipDropBanner.classList.add("dragover");
    });
  });
  ["dragleave", "drop"].forEach((ev) => {
    els.zipDropBanner.addEventListener(ev, (e) => {
      e.preventDefault();
      els.zipDropBanner.classList.remove("dragover");
    });
  });
  els.zipDropBanner.addEventListener("drop", async (e) => {
    const file = e.dataTransfer?.files?.[0];
    if (!file) return;
    try {
      await importZipArchive(file);
    } catch (err) {
      toast(`Lỗi import ZIP: ${err.message}`, "error");
    }
  });

  // New Project Modal
  els.btnNewProject.addEventListener("click", () => els.modalNewProject.classList.remove("hidden"));
  els.btnCancelNewProject.addEventListener("click", () => els.modalNewProject.classList.add("hidden"));
  els.formNewProject.addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = document.getElementById("newProjectName").value.trim();
    const description = document.getElementById("newProjectDesc").value.trim();
    const template = document.getElementById("newProjectTemplate").value;
    try {
      const created = await api("/api/projects", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, description, template }),
      });
      els.modalNewProject.classList.add("hidden");
      els.formNewProject.reset();
      await showEditor(created.id);
      toast(`Đã tạo dự án "${created.name}"`, "success");
    } catch (err) {
      toast(err.message, "error");
    }
  });

  // Delete Project
  els.btnDeleteProject.addEventListener("click", async () => {
    if (!state.currentProject) return;
    if (!confirm(`Xóa toàn bộ dự án "${state.currentProject.name}"?`)) return;
    await api(`/api/projects/${state.currentProject.id}`, { method: "DELETE" });
    toast("Đã xóa dự án");
    await loadProjects();
  });

  // New File Modal
  els.btnNewFile.addEventListener("click", () => els.modalNewFile.classList.remove("hidden"));
  els.btnCancelNewFile.addEventListener("click", () => els.modalNewFile.classList.add("hidden"));
  els.formNewFile.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.currentProject) return;
    const path = document.getElementById("newFilePath").value.trim();
    try {
      const created = await api(`/api/projects/${state.currentProject.id}/files`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path, content_text: "% New LaTeX file\n" }),
      });
      els.modalNewFile.classList.add("hidden");
      els.formNewFile.reset();
      const proj = await api(`/api/projects/${state.currentProject.id}`);
      state.currentProject = proj;
      await openFile(created);
      toast(`Đã tạo tệp ${created.path}`, "success");
    } catch (err) {
      toast(err.message, "error");
    }
  });

  // Global Ctrl+S fallback
  window.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
      e.preventDefault();
      saveAndCompile();
    }
  });
}

(async function bootstrap() {
  initEditor();
  setupSplitters();
  bindEvents();
  await loadCompilers();
  await showDashboard();
})();
