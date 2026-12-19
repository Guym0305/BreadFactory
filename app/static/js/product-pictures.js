(function () {
  var root = document.getElementById("product-pictures");
  if (!root) return;

  var urlInput = document.querySelector('input[name="image_url"]');
  var grid = document.getElementById("product-pictures-grid");
  var status = document.getElementById("product-pictures-status");
  var fileInput = document.getElementById("product-picture-file");
  var uploadBtn = document.getElementById("product-picture-upload");
  var previewWrap = document.getElementById("product-pictures-preview");
  var previewImg = document.getElementById("product-pictures-preview-img");
  var selectedNote = document.getElementById("product-pictures-selected");
  if (!urlInput || !grid) return;

  var lang = root.getAttribute("data-lang") || "he";
  var copy = {
    loading: root.getAttribute("data-loading") || "",
    loadFailed: root.getAttribute("data-load-failed") || "",
    uploading: root.getAttribute("data-uploading") || "",
    uploaded: root.getAttribute("data-uploaded") || "",
    uploadFailed: root.getAttribute("data-upload-failed") || "",
    chooseFile: root.getAttribute("data-choose-file") || "",
    selected: root.getAttribute("data-selected") || "",
    network: root.getAttribute("data-network") || "",
  };

  function showStatus(message, isError) {
    if (!status) return;
    status.hidden = !message;
    status.textContent = message || "";
    status.classList.toggle("banner-error", !!isError);
  }

  function errorMessage(err, fallback) {
    var message = err && err.message ? String(err.message) : "";
    if (!message || message === "Failed to fetch") return copy.network || fallback;
    return message;
  }

  function fileNameForUrl(url) {
    var current = (url || "").trim();
    var name = "";
    grid.querySelectorAll(".product-pictures-item").forEach(function (btn) {
      if (btn.dataset.url === current) {
        var cap = btn.querySelector(".product-pictures-name");
        name = cap ? cap.textContent : "";
      }
    });
    return name;
  }

  function syncPreview() {
    var value = (urlInput.value || "").trim();
    if (!value) {
      if (previewWrap) previewWrap.hidden = true;
      if (selectedNote) selectedNote.hidden = true;
      return;
    }
    if (previewImg) previewImg.src = value;
    if (previewWrap) previewWrap.hidden = false;
    if (selectedNote) {
      var name = fileNameForUrl(value);
      selectedNote.hidden = !name;
      selectedNote.textContent = name ? copy.selected.replace("{name}", name) : "";
    }
  }

  function markSelected() {
    var current = (urlInput.value || "").trim();
    grid.querySelectorAll(".product-pictures-item").forEach(function (btn) {
      var selected = btn.dataset.url === current;
      btn.classList.toggle("is-selected", selected);
      btn.setAttribute("aria-pressed", selected ? "true" : "false");
    });
  }

  function choosePicture(url) {
    urlInput.value = url;
    urlInput.dispatchEvent(new Event("input", { bubbles: true }));
    markSelected();
    syncPreview();
    urlInput.focus();
  }

  function renderFiles(files) {
    grid.innerHTML = "";
    files.forEach(function (file) {
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "product-pictures-item";
      btn.dataset.url = file.url;
      btn.setAttribute("aria-pressed", "false");
      var img = document.createElement("img");
      img.src = file.url;
      img.alt = file.name;
      img.loading = "lazy";
      img.width = 120;
      img.height = 120;
      var cap = document.createElement("span");
      cap.className = "product-pictures-name";
      cap.textContent = file.name;
      btn.append(img, cap);
      btn.addEventListener("click", function () {
        choosePicture(file.url);
      });
      grid.appendChild(btn);
    });
    markSelected();
    syncPreview();
  }

  async function readJson(res) {
    var text = await res.text();
    try {
      return text ? JSON.parse(text) : {};
    } catch (err) {
      throw new Error(copy.loadFailed);
    }
  }

  async function loadGallery() {
    showStatus(copy.loading, false);
    try {
      var res = await fetch("/admin/product-pictures?lang=" + encodeURIComponent(lang), {
        credentials: "same-origin",
      });
      var data = await readJson(res);
      if (!res.ok) throw new Error(data.error || copy.loadFailed);
      renderFiles(data.files || []);
      showStatus("", false);
    } catch (err) {
      showStatus(errorMessage(err, copy.loadFailed), true);
    }
  }

  if (uploadBtn) {
    uploadBtn.addEventListener("click", async function () {
      var file = fileInput && fileInput.files && fileInput.files[0];
      if (!file) {
        showStatus(copy.chooseFile, true);
        return;
      }
      showStatus(copy.uploading, false);
      var body = new FormData();
      body.append("file", file);
      try {
        var res = await fetch("/admin/product-pictures/upload?lang=" + encodeURIComponent(lang), {
          method: "POST",
          body: body,
          credentials: "same-origin",
        });
        var data = await readJson(res);
        if (!res.ok) throw new Error(data.error || copy.uploadFailed);
        choosePicture(data.file.url);
        await loadGallery();
        choosePicture(data.file.url);
        showStatus(copy.uploaded, false);
        if (fileInput) fileInput.value = "";
      } catch (err) {
        showStatus(errorMessage(err, copy.uploadFailed), true);
      }
    });
  }

  urlInput.addEventListener("input", function () {
    markSelected();
    syncPreview();
  });
  syncPreview();
  loadGallery();
})();
