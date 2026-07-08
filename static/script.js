const state = {
  documentId: null,
  currentFileName: "",
  fileType: "",
  pageCount: 0,
  currentPage: 1,
  pdfZoom: 1.6,
  fitWidth: true,
  activeHighlight: null,
  pageInfoCache: {},
  docxParagraphs: [],
  uploadedDocxParagraphs: [],
  lastResults: [],
  lastKeyword: "",
  lastResultDocumentId: null,
  lastResultFileName: "",
  lastResultFileType: "",
  activeHistoryDocumentId: null,
  viewingHistorySnapshot: false
};

const els = {
  fileInput: document.getElementById("fileInput"),
  uploadBtn: document.getElementById("uploadBtn"),
  fileInfo: document.getElementById("fileInfo"),
  keywordInput: document.getElementById("keywordInput"),
  searchBtn: document.getElementById("searchBtn"),
  exactWordToggle: document.getElementById("exactWordToggle"),
  ignoreAccentToggle: document.getElementById("ignoreAccentToggle"),
  useOcrToggle: document.getElementById("useOcrToggle"),
  ocrLanguageSelect: document.getElementById("ocrLanguageSelect"),
    beforeWindowInput: document.getElementById("beforeWindowInput"),
  afterWindowInput: document.getElementById("afterWindowInput"),
  beforeHeader: document.getElementById("beforeHeader"),
  afterHeader: document.getElementById("afterHeader"),
  statusLine: document.getElementById("statusLine"),
  resultsBody: document.getElementById("resultsBody"),
  resultCount: document.getElementById("resultCount"),
  previewArea: document.getElementById("previewArea"),
  previewControls: document.getElementById("previewControls"),
  prevPageBtn: document.getElementById("prevPageBtn"),
  nextPageBtn: document.getElementById("nextPageBtn"),
  jumpPageBtn: document.getElementById("jumpPageBtn"),
  pageInput: document.getElementById("pageInput"),
  pageLabel: document.getElementById("pageLabel"),
  fitWidthBtn: document.getElementById("fitWidthBtn"),
  zoomOutBtn: document.getElementById("zoomOutBtn"),
  zoomInBtn: document.getElementById("zoomInBtn"),
  zoomLabel: document.getElementById("zoomLabel"),
  historySearchInput: document.getElementById("historySearchInput"),
  historyList: document.getElementById("historyList"),
  clearHistoryBtn: document.getElementById("clearHistoryBtn")
};

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function normalizeText(value) {
  return String(value || "")
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/g, "d");
}

function getWindowValue(input, fallback = 5) {
  const value = Number(input?.value);
  if (Number.isNaN(value)) return fallback;
  return Math.max(0, Math.min(50, Math.floor(value)));
}

function getContextWindows() {
  return {
    before: getWindowValue(els.beforeWindowInput, 5),
    after: getWindowValue(els.afterWindowInput, 5)
  };
}

function updateTableHeaders() {
  const windows = getContextWindows();
  els.beforeHeader.textContent = `${windows.before} word${windows.before === 1 ? "" : "s"} before`;
  els.afterHeader.textContent = `${windows.after} word${windows.after === 1 ? "" : "s"} after`;
}

function updateZoomLabel() {
  els.zoomLabel.textContent = state.fitWidth ? "Fit" : `${Math.round(state.pdfZoom * 100)}%`;
}

function setStatus(message, isError = false) {
  els.statusLine.textContent = message || "";
  els.statusLine.style.color = isError ? "#dc2626" : "#6b7280";
}

async function apiFetch(url, options = {}) {
  const response = await fetch(url, options);
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(data?.error || `Request failed: ${response.status}`);
  }
  return data;
}

async function uploadFile() {
  const file = els.fileInput.files[0];
  if (!file) {
    alert("Choose a file first.");
    return;
  }

  const formData = new FormData();
  formData.append("file", file);

  setStatus("Uploading and preparing preview...");
  els.uploadBtn.disabled = true;

  try {
    const data = await apiFetch("/api/upload", {
      method: "POST",
      body: formData
    });

    state.documentId = data.documentId;
    state.activeHistoryDocumentId = data.documentId;
    state.currentFileName = data.fileName;
    state.fileType = data.fileType;
    state.pageCount = data.pageCount || 0;
    state.currentPage = 1;
    state.pdfZoom = 1.6;
    state.fitWidth = true;
    state.activeHighlight = null;
    state.uploadedDocxParagraphs = data.paragraphs || [];
    state.docxParagraphs = state.uploadedDocxParagraphs;
    state.lastResults = [];
    state.lastKeyword = "";
    state.lastResultDocumentId = data.documentId;
    state.lastResultFileName = data.fileName;
    state.lastResultFileType = data.fileType;
    state.viewingHistorySnapshot = false;

    els.fileInfo.textContent = `${data.fileName} (${data.fileType.toUpperCase()})`;
    els.resultCount.textContent = "0 matches";
    els.resultsBody.innerHTML = `<tr><td colspan="5" class="empty">Upload complete. Search a word to see matches.</td></tr>`;

    if (state.fileType === "pdf") {
      els.previewControls.classList.remove("hidden");
      els.pageInput.max = state.pageCount;
      await renderPdfPage(1);
    } else {
      els.previewControls.classList.add("hidden");
      renderDocxPreview();
    }

    setStatus("Upload complete.");
  } catch (error) {
    console.error(error);
    setStatus(error.message, true);
    alert(error.message);
  } finally {
    els.uploadBtn.disabled = false;
  }
}

async function searchDocument() {
  const keyword = els.keywordInput.value.trim();
  if (!state.documentId) {
    alert("Upload a document first.");
    return;
  }
  if (!keyword) {
    alert("Type a word to search.");
    return;
  }

  const windows = getContextWindows();
  updateTableHeaders();

  setStatus(els.useOcrToggle.checked ? "Searching with OCR. This may take longer..." : "Searching...");
  els.searchBtn.disabled = true;

  try {
    const data = await apiFetch("/api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        documentId: state.documentId,
        keyword,
        exactWord: els.exactWordToggle.checked,
        ignoreAccent: els.ignoreAccentToggle.checked,
        useOcr: els.useOcrToggle.checked,
        ocrLanguage: els.ocrLanguageSelect?.value || "vie+eng",
        ocrMode: "clean",
        beforeWindow: windows.before,
        afterWindow: windows.after
      })
    });

    state.lastKeyword = keyword;
    state.lastResults = data.results || [];
    state.lastResultDocumentId = state.documentId;
    state.lastResultFileName = state.currentFileName;
    state.lastResultFileType = state.fileType;
    state.activeHistoryDocumentId = state.documentId;
    state.viewingHistorySnapshot = false;
    if (state.fileType === "docx") {
      state.docxParagraphs = state.uploadedDocxParagraphs;
    }
    renderResults(state.lastResults, state.currentFileName);
    await loadHistory();
    setStatus(data.count > 0
      ? `Search complete: ${data.count} match(es). Saved to Search Library.`
      : "Search complete: 0 matches. Not saved to Search Library.");
  } catch (error) {
    console.error(error);
    setStatus(error.message, true);
    alert(error.message);
  } finally {
    els.searchBtn.disabled = false;
  }
}

function renderResults(results, fileName = "") {
  els.resultCount.textContent = `${results.length} match${results.length === 1 ? "" : "es"}`;

  if (!results.length) {
    els.resultsBody.innerHTML = `<tr><td colspan="5" class="empty">No matches found.</td></tr>`;
    return;
  }

  els.resultsBody.innerHTML = results.map((result, index) => `
    <tr data-index="${index}">
      <td>${index + 1}</td>
      <td>${escapeHtml(result.before || "")}</td>
      <td><strong>${escapeHtml(result.match || "")}</strong></td>
      <td>${escapeHtml(result.after || "")}</td>
      <td>${escapeHtml(result.locationLabel || "")}<br><span class="muted small-text">${escapeHtml(fileName)}</span></td>
    </tr>
  `).join("");
}

function showSavedSnapshotNotice(fileName, fileType) {
  els.previewControls.classList.add("hidden");
  els.previewArea.innerHTML = `
    <div class="saved-snapshot-card">
      <h3>Saved results loaded</h3>
      <p>You are viewing saved results for <strong>${escapeHtml(fileName || "a previous file")}</strong>.</p>
      <p>The table is ready. Click a result row to jump to its location if the file is still available on the server.</p>
      <p class="muted small-text">If preview is unavailable, the saved matches and context will still stay visible here.</p>
    </div>
  `;
}

async function getPdfPageInfo(documentId, pageNumber) {
  const cacheKey = `${documentId}:${pageNumber}`;
  if (state.pageInfoCache[cacheKey]) return state.pageInfoCache[cacheKey];

  const response = await fetch(`/api/document/${documentId}/pdf-page-info/${pageNumber}`);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Could not load PDF page information.");

  state.pageInfoCache[cacheKey] = data;
  return data;
}

async function renderPdfPage(pageNumber, highlight = null) {
  if (!state.activeHistoryDocumentId && !state.documentId) return;

  const documentId = state.activeHistoryDocumentId || state.documentId;
  const totalPages = state.pageCount || Number(els.pageInput.max) || 1;
  pageNumber = Math.max(1, Math.min(totalPages, Number(pageNumber) || 1));
  state.currentPage = pageNumber;
  state.activeHighlight = highlight || null;

  els.pageInput.value = pageNumber;
  els.pageLabel.textContent = `Page ${pageNumber} / ${totalPages}`;
  updateZoomLabel();
  els.previewArea.innerHTML = "";

  let pageInfo;
  try {
    pageInfo = await getPdfPageInfo(documentId, pageNumber);
  } catch (error) {
    els.previewControls.classList.add("hidden");
    els.previewArea.innerHTML = `
      <div class="saved-snapshot-card">
        <h3>Saved results are still available</h3>
        <p>The preview image for this old PDF could not be loaded, but the saved result table is still shown.</p>
      </div>
    `;
    return;
  }

  const availableWidth = Math.max(320, els.previewArea.clientWidth - 36);
  const cssScale = state.fitWidth
    ? Math.max(0.35, Math.min(4, availableWidth / pageInfo.pageWidth))
    : state.pdfZoom;
  const cssWidth = pageInfo.pageWidth * cssScale;
  const cssHeight = pageInfo.pageHeight * cssScale;

  // Ask Flask to render a fresh PNG at device-pixel resolution.
  // The browser then displays it at cssWidth/cssHeight, so the preview stays sharp
  // instead of stretching a low-resolution image after zoom/fit-width changes.
  const renderZoom = Math.max(0.35, Math.min(8, cssScale * (window.devicePixelRatio || 1)));

  const wrap = document.createElement("div");
  wrap.className = `pdf-image-wrap ${state.fitWidth ? "fit-width" : "free-zoom"}`;
  wrap.style.width = `${cssWidth}px`;
  wrap.style.height = `${cssHeight}px`;

  const img = document.createElement("img");
  img.className = "pdf-image";
  img.alt = `Page ${pageNumber}`;
  img.style.width = "100%";
  img.style.height = "100%";
  img.src = `/api/document/${documentId}/pdf-page/${pageNumber}?zoom=${renderZoom}&cache=${Date.now()}`;
  img.onerror = () => {
    els.previewControls.classList.add("hidden");
    els.previewArea.innerHTML = `
      <div class="saved-snapshot-card">
        <h3>Saved results are still available</h3>
        <p>The preview image for this old PDF could not be loaded, but the saved result table is still shown.</p>
      </div>
    `;
  };

  wrap.appendChild(img);
  els.previewArea.appendChild(wrap);

  img.onload = () => {
    if (highlight?.bbox && highlight.pageWidth && highlight.pageHeight) {
      addPdfHighlight(wrap, highlight);
    }
  };
}

function addPdfHighlight(wrap, result) {
  const bbox = result.bbox || {};
  const pageWidth = Number(result.pageWidth || 1);
  const pageHeight = Number(result.pageHeight || 1);

  // Percentage-based overlay: the highlight now scales with Fit width,
  // zoom in/out, and responsive preview resizing.
  const overlay = document.createElement("div");
  overlay.className = "highlight-overlay";

  const box = document.createElement("div");
  box.className = "highlight-box";
  box.style.left = `${((bbox.x0 || 0) / pageWidth) * 100}%`;
  box.style.top = `${((bbox.y0 || 0) / pageHeight) * 100}%`;
  box.style.width = `${Math.max((((bbox.x1 || 0) - (bbox.x0 || 0)) / pageWidth) * 100, 0.8)}%`;
  box.style.height = `${Math.max((((bbox.y1 || 0) - (bbox.y0 || 0)) / pageHeight) * 100, 0.8)}%`;

  overlay.appendChild(box);
  wrap.appendChild(overlay);
}

function renderDocxPreview(activeParagraphIndex = null, keyword = "") {
  els.previewArea.innerHTML = `<div id="docxContent" class="docx-content"></div>`;
  const content = document.getElementById("docxContent");

  if (!state.docxParagraphs.length) {
    content.innerHTML = `<p class="muted">No readable text found in this DOCX.</p>`;
    return;
  }

  content.innerHTML = state.docxParagraphs.map((paragraph, index) => {
    const isActive = index === activeParagraphIndex;
    const displayed = isActive && keyword
      ? highlightKeywordInText(paragraph, keyword)
      : escapeHtml(paragraph);
    return `<p id="docx-p-${index}" class="docx-paragraph ${isActive ? "active" : ""}">${displayed}</p>`;
  }).join("");
}

function highlightKeywordInText(text, keyword) {
  const safeText = escapeHtml(text);
  if (!keyword) return safeText;
  const escapedKeyword = keyword.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  try {
    return safeText.replace(new RegExp(`(${escapedKeyword})`, "giu"), "<mark>$1</mark>");
  } catch {
    return safeText;
  }
}

async function jumpToResult(result) {
  const resultFileType = state.lastResultFileType || state.fileType;
  if (resultFileType === "pdf") {
    state.activeHistoryDocumentId = state.lastResultDocumentId || state.activeHistoryDocumentId || state.documentId;
    await renderPdfPage(result.page || 1, result);
  } else if (resultFileType === "docx") {
    const paragraphIndex = Number(result.paragraphIndex);
    renderDocxPreview(paragraphIndex, state.lastKeyword || result.match);
    requestAnimationFrame(() => {
      document.getElementById(`docx-p-${paragraphIndex}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
    });
  } else {
    alert("To preview this saved result, upload/open the matching document first.");
  }
}

async function handleResultClick(event) {
  const row = event.target.closest("tr[data-index]");
  if (!row) return;
  const result = state.lastResults[Number(row.dataset.index)];
  if (!result) return;
  await jumpToResult(result);
}

async function loadHistory() {
  const data = await apiFetch("/api/history");
  window.__historyGroups = data.groups || [];
  renderHistory();
}

function renderHistory() {
  const query = normalizeText(els.historySearchInput?.value || "");
  const sourceGroups = window.__historyGroups || [];

  // Search Library filter should only match the saved keyword/folder name.
  // It should NOT match file names, because file rows are children of keyword folders.
  const groups = sourceGroups
    .filter(group => !query || normalizeText(group.keyword).includes(query))
    .map(group => ({
      ...group,
      files: (group.files || []).filter(file => Number(file.matchCount || 0) > 0)
    }))
    .filter(group => group.files.length > 0);

  if (!groups.length) {
    els.historyList.innerHTML = `<p class="muted small-text">No matching saved searches.</p>`;
    return;
  }

  els.historyList.innerHTML = groups.map(group => {
    const totalMatches = group.files.reduce((sum, file) => sum + Number(file.matchCount || 0), 0);
    const filesHtml = group.files.map(file => `
      <div class="history-file-row" data-search-id="${escapeHtml(file.searchId)}" data-document-id="${escapeHtml(file.documentId)}" data-file-type="${escapeHtml(file.fileType)}">
        <span class="history-file-name" title="${escapeHtml(file.fileName)}">${escapeHtml(file.fileName)}</span>
        <span class="count-chip">${file.matchCount}x</span>
        <button class="danger small delete-search-btn" data-search-id="${escapeHtml(file.searchId)}">Delete</button>
      </div>
    `).join("");

    return `
      <div class="history-keyword">
        <div class="history-keyword-header">
          <div>
            <div class="history-keyword-title">${escapeHtml(group.keyword)}</div>
            <div class="muted small-text">${totalMatches} shown match(es)</div>
          </div>
          <button class="danger small delete-keyword-btn" data-keyword-norm="${escapeHtml(group.keywordNorm)}">Delete</button>
        </div>
        <div class="history-files">${filesHtml}</div>
      </div>
    `;
  }).join("");
}

async function handleHistoryClick(event) {
  const deleteSearchBtn = event.target.closest(".delete-search-btn");
  if (deleteSearchBtn) {
    event.stopPropagation();
    await apiFetch(`/api/history/search/${deleteSearchBtn.dataset.searchId}`, { method: "DELETE" });
    await loadHistory();
    return;
  }

  const deleteKeywordBtn = event.target.closest(".delete-keyword-btn");
  if (deleteKeywordBtn) {
    event.stopPropagation();
    await apiFetch(`/api/history/keyword/${encodeURIComponent(deleteKeywordBtn.dataset.keywordNorm)}`, { method: "DELETE" });
    await loadHistory();
    return;
  }

  const row = event.target.closest(".history-file-row");
  if (!row) return;

  const groups = window.__historyGroups || [];
  let selectedGroup = null;
  let selectedFile = null;
  for (const group of groups) {
    selectedFile = group.files.find(file => file.searchId === row.dataset.searchId);
    if (selectedFile) {
      selectedGroup = group;
      break;
    }
  }
  if (!selectedFile || !selectedGroup) return;

  state.lastKeyword = selectedGroup.keyword;
  state.lastResults = selectedFile.results || [];
  state.lastResultDocumentId = selectedFile.documentId;
  state.lastResultFileName = selectedFile.fileName;
  state.lastResultFileType = selectedFile.fileType;
  state.activeHistoryDocumentId = selectedFile.documentId;
  state.viewingHistorySnapshot = true;
  els.keywordInput.value = selectedGroup.keyword;
  renderResults(state.lastResults, selectedFile.fileName);

  if (selectedFile.fileType === "pdf") {
    state.pageCount = selectedFile.pageCount || Math.max(...state.lastResults.map(r => Number(r.page || 1)), 1);
    els.previewControls.classList.remove("hidden");
    els.pageInput.max = state.pageCount;
    await renderPdfPage(1);
    setStatus("Saved PDF results loaded from Search Library. Click a result row to trace it.");
  } else {
    els.previewControls.classList.add("hidden");
    try {
      const preview = await apiFetch(`/api/document/${selectedFile.documentId}/docx-preview`);
      state.docxParagraphs = preview.paragraphs || [];
      renderDocxPreview();
      setStatus("Saved DOCX results loaded with paragraph preview.");
    } catch (error) {
      setStatus("Saved DOCX results loaded. Re-upload the DOCX if preview is unavailable.");
    }
  }
}

async function clearAllHistory() {
  if (!confirm("Delete all saved keyword folders and search results?")) return;
  await apiFetch("/api/history", { method: "DELETE" });
  await loadHistory();
}

async function checkOcrStatus() {
  try {
    const data = await apiFetch("/api/ocr-status");
    if (!data.available) {
      setStatus(`${data.message} OCR checkbox will only work after setup.`);
    }
  } catch {
    // Non-blocking.
  }
}

els.fileInput.addEventListener("change", async () => {
  if (!els.fileInput.files.length) return;
  const selectedFile = els.fileInput.files[0];
  els.fileInfo.textContent = `${selectedFile.name} — preparing preview...`;
  await uploadFile();
});

els.uploadBtn.addEventListener("click", uploadFile);
els.searchBtn.addEventListener("click", searchDocument);
els.keywordInput.addEventListener("keydown", event => {
  if (event.key === "Enter") searchDocument();
});
els.resultsBody.addEventListener("click", handleResultClick);
els.historyList.addEventListener("click", handleHistoryClick);
els.clearHistoryBtn.addEventListener("click", clearAllHistory);
els.prevPageBtn.addEventListener("click", () => renderPdfPage(state.currentPage - 1));
els.nextPageBtn.addEventListener("click", () => renderPdfPage(state.currentPage + 1));
els.jumpPageBtn.addEventListener("click", () => renderPdfPage(Number(els.pageInput.value)));
els.pageInput.addEventListener("keydown", event => {
  if (event.key === "Enter") renderPdfPage(Number(els.pageInput.value));
});

els.fitWidthBtn.addEventListener("click", () => {
  state.fitWidth = true;
  renderPdfPage(state.currentPage, state.activeHighlight);
});

els.zoomOutBtn.addEventListener("click", () => {
  state.fitWidth = false;
  state.pdfZoom = Math.max(0.5, Number((state.pdfZoom - 0.2).toFixed(2)));
  renderPdfPage(state.currentPage, state.activeHighlight);
});

els.zoomInBtn.addEventListener("click", () => {
  state.fitWidth = false;
  state.pdfZoom = Math.min(4, Number((state.pdfZoom + 0.2).toFixed(2)));
  renderPdfPage(state.currentPage, state.activeHighlight);
});

els.beforeWindowInput.addEventListener("input", updateTableHeaders);
els.afterWindowInput.addEventListener("input", updateTableHeaders);
els.historySearchInput.addEventListener("input", renderHistory);

updateTableHeaders();
loadHistory();
checkOcrStatus();
