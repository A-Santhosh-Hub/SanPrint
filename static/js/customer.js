/**
 * SanPrint 2026 - Mobile-First Customer Ordering Controller
 * Zero Emojis • Native Segmented Controls • Sticky Bottom Thumb-Dock Sync
 */
(function () {
  "use strict";

  const savedTheme = localStorage.getItem("sanprint_theme") || "light";
  document.documentElement.setAttribute("data-theme", savedTheme);
  const themeToggleBtn = document.getElementById("themeToggleBtn");
  if (themeToggleBtn) {
    themeToggleBtn.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme") || "light";
      const next = current === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      localStorage.setItem("sanprint_theme", next);
    });
  }

  const configEl = document.getElementById("initialConfigData");
  if (!configEl) return;

  const CONFIG = JSON.parse(configEl.textContent);
  let RATES = CONFIG.rates || {
    rate_bw: 2.0,
    rate_color: 10.0,
    double_sided_discount: 0.5,
    multiplier_a4: 1.0,
    multiplier_a3: 2.0,
    multiplier_a5: 0.75,
    min_order_charge: 5.0,
  };

  let uploadedItems = [];
  let isUploading = false;
  let isSubmitting = false;

  const dropzone = document.getElementById("uploadDropzone");
  const fileInput = document.getElementById("fileInput");
  const progressBox = document.getElementById("uploadProgressBox");
  const progressText = document.getElementById("uploadProgressText");
  const progressPercent = document.getElementById("uploadProgressPercent");
  const progressBar = document.getElementById("uploadProgressBar");
  const filesListContainer = document.getElementById("filesListContainer");
  const globalAlert = document.getElementById("globalAlert");
  const priceBreakdownLines = document.getElementById("priceBreakdownLines");
  const minChargeRow = document.getElementById("minChargeRow");
  const minChargeAmount = document.getElementById("minChargeAmount");
  const grandTotalAmount = document.getElementById("grandTotalAmount");
  const totalPagesPill = document.getElementById("totalPagesPill");
  const dockTotalAmount = document.getElementById("dockTotalAmount");
  const dockMetaText = document.getElementById("dockMetaText");
  const dockFileCountBadge = document.getElementById("dockFileCountBadge");
  const payUpiBtn = document.getElementById("payUpiBtn");
  const payCashBtn = document.getElementById("payCashBtn");

  // Restore saved customer name/mobile from localStorage for repeat mobile customers
  const nameInputEl = document.getElementById("customerName");
  const mobileInputEl = document.getElementById("customerMobile");
  if (nameInputEl && localStorage.getItem("sanprint_cust_name")) {
    nameInputEl.value = localStorage.getItem("sanprint_cust_name");
  }
  if (mobileInputEl && localStorage.getItem("sanprint_cust_mobile")) {
    mobileInputEl.value = localStorage.getItem("sanprint_cust_mobile");
  }

  function showAlert(msg) {
    if (!globalAlert) return;
    globalAlert.textContent = msg;
    globalAlert.classList.remove("hidden");
    globalAlert.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  function hideAlert() {
    if (!globalAlert) return;
    globalAlert.classList.add("hidden");
    globalAlert.textContent = "";
  }

  function formatBytes(bytes) {
    if (bytes < 1024) return bytes + " B";
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
    return (bytes / (1024 * 1024)).toFixed(2) + " MB";
  }

  function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str || "";
    return div.innerHTML;
  }

  function computeItemPrice(item) {
    const pages = Math.max(1, parseInt(item.page_count, 10) || 1);
    const copies = Math.max(1, parseInt(item.copies, 10) || 1);
    const colorMode = item.color_mode === "color" ? "color" : "bw";
    const sides = item.sides === "double" ? "double" : "single";
    const paperSize = ["A4", "A3", "A5"].includes(item.paper_size) ? item.paper_size : "A4";

    const baseRate = colorMode === "color" ? Number(RATES.rate_color) : Number(RATES.rate_bw);
    const multMap = {
      A4: Number(RATES.multiplier_a4 || 1.0),
      A3: Number(RATES.multiplier_a3 || 2.0),
      A5: Number(RATES.multiplier_a5 || 0.75),
    };
    const sizedRate = Math.round(baseRate * multMap[paperSize] * 100) / 100;

    let unitRate = sizedRate;
    if (sides === "double" && pages >= 2) {
      unitRate = Math.max(0.5, Math.round((sizedRate - Number(RATES.double_sided_discount || 0)) * 100) / 100);
    }

    const totalPages = pages * copies;
    const lineTotal = Math.round(totalPages * unitRate * 100) / 100;
    return {
      pages,
      copies,
      unitRate,
      totalPages,
      lineTotal,
    };
  }

  function updateLivePriceSummary() {
    if (uploadedItems.length === 0) {
      priceBreakdownLines.innerHTML = "Add a document in Step 1 to see your instant per-page breakdown.";
      minChargeRow.classList.add("hidden");
      grandTotalAmount.textContent = "₹0.00";
      if (totalPagesPill) totalPagesPill.textContent = "0 pages";
      if (dockTotalAmount) dockTotalAmount.textContent = "₹0.00";
      if (dockMetaText) dockMetaText.textContent = "No files selected";
      if (dockFileCountBadge) dockFileCountBadge.textContent = "0 Files";
      return;
    }

    let subtotal = 0;
    let sumPages = 0;

    const htmlLines = uploadedItems.map((item) => {
      const calc = computeItemPrice(item);
      subtotal = Math.round((subtotal + calc.lineTotal) * 100) / 100;
      sumPages += calc.totalPages;

      const itemPriceEl = document.getElementById(`item-total-${item.file_id}`);
      if (itemPriceEl) {
        itemPriceEl.textContent = `₹${calc.lineTotal.toFixed(2)}`;
      }

      const modeLabel = item.color_mode === "color" ? "Colour" : "B&W";
      const sideLabel = item.sides === "double" ? "2-Sided" : "1-Sided";
      return `
        <div class="price-row">
          <div style="padding-right:0.5rem;">
            <div style="font-weight:700;word-break:break-word;">${escapeHtml(item.original_name)}</div>
            <div class="small muted">
              ${calc.pages}p &times; ${calc.copies} (${modeLabel}, ${sideLabel}, ${item.paper_size}) @ ₹${calc.unitRate.toFixed(2)}/p
            </div>
          </div>
          <div class="mono" style="font-weight:700;">₹${calc.lineTotal.toFixed(2)}</div>
        </div>
      `;
    });

    priceBreakdownLines.innerHTML = htmlLines.join("");

    const minOrderCharge = Number(RATES.min_order_charge || 0);
    let grandTotal = subtotal;
    if (subtotal > 0 && subtotal < minOrderCharge) {
      const adj = Math.round((minOrderCharge - subtotal) * 100) / 100;
      minChargeAmount.textContent = `+₹${adj.toFixed(2)}`;
      minChargeRow.classList.remove("hidden");
      grandTotal = minOrderCharge;
    } else {
      minChargeRow.classList.add("hidden");
    }

    const formattedTotal = `₹${grandTotal.toFixed(2)}`;
    grandTotalAmount.textContent = formattedTotal;
    if (totalPagesPill) {
      totalPagesPill.textContent = `${sumPages} printed page${sumPages === 1 ? "" : "s"}`;
    }
    if (dockTotalAmount) {
      dockTotalAmount.textContent = formattedTotal;
    }
    if (dockMetaText) {
      dockMetaText.textContent = `Total (${sumPages} page${sumPages === 1 ? "" : "s"})`;
    }
    if (dockFileCountBadge) {
      dockFileCountBadge.textContent = `${uploadedItems.length} File${uploadedItems.length === 1 ? "" : "s"}`;
    }
  }

  function renderUploadedFiles() {
    if (uploadedItems.length === 0) {
      filesListContainer.innerHTML = `
        <div id="emptyFilesState" style="text-align:center;padding:0.9rem 0.25rem 0.2rem 0.25rem;" class="muted small">
          No documents added yet. Tap above to select files.
        </div>
      `;
      updateLivePriceSummary();
      return;
    }

    filesListContainer.innerHTML = uploadedItems
      .map((item, idx) => {
        const calc = computeItemPrice(item);
        const fid = item.file_id;
        return `
        <div class="m-file-card" data-file-id="${fid}">
          <div class="m-file-header">
            <div style="display:flex;align-items:flex-start;gap:0.65rem;min-width:0;">
              <div class="icon-box" style="width:36px;height:36px;" aria-hidden="true">
                <svg class="svg-icon" viewBox="0 0 24 24">
                  <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/>
                </svg>
              </div>
              <div style="min-width:0;">
                <div style="font-weight:700;font-size:0.92rem;word-break:break-word;line-height:1.25;">
                  ${idx + 1}. ${escapeHtml(item.original_name)}
                </div>
                <div style="display:flex;flex-wrap:wrap;gap:0.35rem;margin-top:0.35rem;">
                  <span class="badge badge-received">${item.page_count} ${item.page_count === 1 ? "Page" : "Pages"}</span>
                  <span class="badge badge-completed">${formatBytes(item.size_bytes)}</span>
                  <span class="badge badge-paid mono" id="item-total-${fid}">₹${calc.lineTotal.toFixed(2)}</span>
                </div>
              </div>
            </div>
            <button
              type="button"
              class="icon-btn remove-file-btn"
              data-file-id="${fid}"
              aria-label="Remove ${escapeHtml(item.original_name)}"
              title="Remove file"
            >
              <svg class="svg-icon svg-icon-sm" viewBox="0 0 24 24">
                <line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>
              </svg>
            </button>
          </div>

          <!-- Row 1: Copies Stepper -->
          <div class="m-control-row">
            <span class="m-control-label">Number of Copies</span>
            <div class="stepper">
              <button type="button" class="step-minus" data-file-id="${fid}" aria-label="Decrease copies">&minus;</button>
              <input
                type="number"
                id="copies-${fid}"
                class="copies-input"
                data-file-id="${fid}"
                inputmode="numeric"
                min="1"
                max="500"
                value="${item.copies}"
                aria-label="Copies count"
              >
              <button type="button" class="step-plus" data-file-id="${fid}" aria-label="Increase copies">+</button>
            </div>
          </div>

          <!-- Row 2: Colour Mode Segmented Track -->
          <div style="margin-bottom:0.65rem;">
            <div class="m-control-label" style="margin-bottom:0.3rem;">Colour Mode</div>
            <div class="seg-track">
              <label class="seg-option">
                <input
                  type="radio"
                  name="color-${fid}"
                  class="color-radio"
                  data-file-id="${fid}"
                  value="bw"
                  ${item.color_mode === "bw" ? "checked" : ""}
                >
                <span class="seg-label">Black &amp; White</span>
              </label>
              <label class="seg-option">
                <input
                  type="radio"
                  name="color-${fid}"
                  class="color-radio"
                  data-file-id="${fid}"
                  value="color"
                  ${item.color_mode === "color" ? "checked" : ""}
                >
                <span class="seg-label">Full Colour</span>
              </label>
            </div>
          </div>

          <!-- Row 3: Sides Segmented Track -->
          <div style="margin-bottom:0.65rem;">
            <div class="m-control-label" style="margin-bottom:0.3rem;">Page Sides</div>
            <div class="seg-track">
              <label class="seg-option">
                <input
                  type="radio"
                  name="sides-${fid}"
                  class="sides-radio"
                  data-file-id="${fid}"
                  value="single"
                  ${item.sides === "single" ? "checked" : ""}
                >
                <span class="seg-label">Single-Sided</span>
              </label>
              <label class="seg-option">
                <input
                  type="radio"
                  name="sides-${fid}"
                  class="sides-radio"
                  data-file-id="${fid}"
                  value="double"
                  ${item.sides === "double" ? "checked" : ""}
                >
                <span class="seg-label">Double-Sided</span>
              </label>
            </div>
          </div>

          <!-- Row 4: Paper Size Segmented Track (A4 / A3 / A5) -->
          <div style="margin-bottom:0.65rem;">
            <div class="m-control-label" style="margin-bottom:0.3rem;">Paper Size</div>
            <div class="seg-track" style="grid-template-columns:repeat(3, 1fr);">
              <label class="seg-option">
                <input
                  type="radio"
                  name="paper-${fid}"
                  class="paper-radio"
                  data-file-id="${fid}"
                  value="A4"
                  ${item.paper_size === "A4" ? "checked" : ""}
                >
                <span class="seg-label">A4</span>
              </label>
              <label class="seg-option">
                <input
                  type="radio"
                  name="paper-${fid}"
                  class="paper-radio"
                  data-file-id="${fid}"
                  value="A3"
                  ${item.paper_size === "A3" ? "checked" : ""}
                >
                <span class="seg-label">A3</span>
              </label>
              <label class="seg-option">
                <input
                  type="radio"
                  name="paper-${fid}"
                  class="paper-radio"
                  data-file-id="${fid}"
                  value="A5"
                  ${item.paper_size === "A5" ? "checked" : ""}
                >
                <span class="seg-label">A5</span>
              </label>
            </div>
          </div>

          <!-- Row 5: Optional Note -->
          <div>
            <input
              type="text"
              id="note-${fid}"
              class="note-input"
              data-file-id="${fid}"
              placeholder="Add note (e.g. spiral bind, pages 1-5)..."
              value="${escapeHtml(item.note)}"
              style="min-height:42px;font-size:0.9rem;background:var(--bg-elevated);"
            >
          </div>
        </div>
      `;
      })
      .join("");

    updateLivePriceSummary();
  }

  filesListContainer.addEventListener("click", (e) => {
    const removeBtn = e.target.closest(".remove-file-btn");
    if (removeBtn) {
      const fid = removeBtn.getAttribute("data-file-id");
      uploadedItems = uploadedItems.filter((it) => it.file_id !== fid);
      renderUploadedFiles();
      return;
    }

    const minusBtn = e.target.closest(".step-minus");
    if (minusBtn) {
      const fid = minusBtn.getAttribute("data-file-id");
      const item = uploadedItems.find((it) => it.file_id === fid);
      if (item && item.copies > 1) {
        item.copies -= 1;
        const input = document.getElementById(`copies-${fid}`);
        if (input) input.value = item.copies;
        updateLivePriceSummary();
      }
      return;
    }

    const plusBtn = e.target.closest(".step-plus");
    if (plusBtn) {
      const fid = plusBtn.getAttribute("data-file-id");
      const item = uploadedItems.find((it) => it.file_id === fid);
      if (item && item.copies < 500) {
        item.copies += 1;
        const input = document.getElementById(`copies-${fid}`);
        if (input) input.value = item.copies;
        updateLivePriceSummary();
      }
    }
  });

  filesListContainer.addEventListener("change", (e) => {
    const target = e.target;
    const fid = target.getAttribute("data-file-id");
    if (!fid) return;
    const item = uploadedItems.find((it) => it.file_id === fid);
    if (!item) return;

    if (target.classList.contains("copies-input")) {
      item.copies = Math.min(500, Math.max(1, parseInt(target.value, 10) || 1));
      target.value = item.copies;
    } else if (target.classList.contains("paper-radio")) {
      item.paper_size = target.value;
    } else if (target.classList.contains("color-radio")) {
      item.color_mode = target.value;
    } else if (target.classList.contains("sides-radio")) {
      item.sides = target.value;
    } else if (target.classList.contains("note-input")) {
      item.note = target.value;
    }
    updateLivePriceSummary();
  });

  filesListContainer.addEventListener("input", (e) => {
    const target = e.target;
    const fid = target.getAttribute("data-file-id");
    if (!fid) return;
    const item = uploadedItems.find((it) => it.file_id === fid);
    if (!item) return;

    if (target.classList.contains("note-input")) {
      item.note = target.value;
    } else if (target.classList.contains("copies-input")) {
      const val = parseInt(target.value, 10);
      if (!isNaN(val) && val >= 1 && val <= 500) {
        item.copies = val;
        updateLivePriceSummary();
      }
    }
  });

  function uploadSingleFile(file) {
    return new Promise((resolve, reject) => {
      const maxBytes = (CONFIG.max_file_size_mb || 25) * 1024 * 1024;
      if (file.size > maxBytes) {
        return reject(new Error(`'${file.name}' exceeds the ${CONFIG.max_file_size_mb} MB size limit.`));
      }

      const formData = new FormData();
      formData.append("file", file);

      const xhr = new XMLHttpRequest();
      xhr.open("POST", "/api/upload", true);

      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable) {
          const pct = Math.round((event.loaded / event.total) * 100);
          progressBar.style.width = `${pct}%`;
          progressPercent.textContent = `${pct}%`;
        }
      };

      xhr.onload = () => {
        try {
          const resp = JSON.parse(xhr.responseText || "{}");
          if (xhr.status >= 200 && xhr.status < 300 && resp.ok) {
            resolve(resp.file);
          } else {
            reject(new Error(resp.error || `Failed to upload '${file.name}'.`));
          }
        } catch (err) {
          reject(new Error(`Unexpected response while uploading '${file.name}'.`));
        }
      };

      xhr.onerror = () => reject(new Error(`Network error while uploading '${file.name}'.`));
      xhr.send(formData);
    });
  }

  async function handleFileList(fileList) {
    if (!fileList || fileList.length === 0) return;
    hideAlert();

    const maxFiles = CONFIG.max_files_per_order || 15;
    if (uploadedItems.length + fileList.length > maxFiles) {
      showAlert(`You can upload at most ${maxFiles} files per order.`);
      return;
    }

    isUploading = true;
    progressBox.classList.remove("hidden");

    for (let i = 0; i < fileList.length; i++) {
      const f = fileList[i];
      progressText.textContent = `Uploading ${f.name} (${i + 1}/${fileList.length})...`;
      progressBar.style.width = "0%";
      progressPercent.textContent = "0%";

      try {
        const uploadedMeta = await uploadSingleFile(f);
        uploadedItems.push({
          file_id: uploadedMeta.file_id,
          original_name: uploadedMeta.original_name,
          ext: uploadedMeta.ext,
          size_bytes: uploadedMeta.size_bytes,
          page_count: uploadedMeta.page_count,
          copies: 1,
          color_mode: "bw",
          sides: "single",
          paper_size: "A4",
          note: "",
        });
        renderUploadedFiles();
      } catch (err) {
        showAlert(err.message);
      }
    }

    isUploading = false;
    progressBox.classList.add("hidden");
    fileInput.value = "";
  }

  dropzone.addEventListener("click", () => fileInput.click());
  dropzone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      fileInput.click();
    }
  });

  fileInput.addEventListener("change", (e) => {
    handleFileList(e.target.files);
  });

  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.classList.add("dragover");
  });

  dropzone.addEventListener("dragleave", () => {
    dropzone.classList.remove("dragover");
  });

  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
    if (e.dataTransfer && e.dataTransfer.files) {
      handleFileList(e.dataTransfer.files);
    }
  });

  async function submitOrder(paymentMethod) {
    if (isUploading) {
      showAlert("Please wait for your files to finish uploading.");
      return;
    }
    if (isSubmitting) return;
    hideAlert();

    if (uploadedItems.length === 0) {
      showAlert("Tap 'Add Files from Phone' in Step 1 to attach at least one document.");
      dropzone.scrollIntoView({ behavior: "smooth", block: "center" });
      return;
    }

    const nameInput = document.getElementById("customerName");
    const mobileInput = document.getElementById("customerMobile");
    const customerName = (nameInput.value || "").trim();
    const customerMobile = (mobileInput.value || "").trim().replace(/[\s\-()]/g, "");

    if (customerName.length < 2) {
      showAlert("Please enter your name in Step 2.");
      nameInput.focus();
      return;
    }

    if (!/^\+?\d{10,15}$/.test(customerMobile)) {
      showAlert("Please enter a valid 10-digit mobile number in Step 2.");
      mobileInput.focus();
      return;
    }

    // Save for faster repeat mobile checkouts
    localStorage.setItem("sanprint_cust_name", customerName);
    localStorage.setItem("sanprint_cust_mobile", customerMobile);

    isSubmitting = true;
    payUpiBtn.disabled = true;
    payCashBtn.disabled = true;

    try {
      const response = await fetch("/api/orders", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          customer_name: customerName,
          customer_mobile: customerMobile,
          payment_method: paymentMethod,
          items: uploadedItems,
        }),
      });

      const data = await response.json();
      if (!response.ok || !data.ok) {
        throw new Error(data.error || "Could not submit your order.");
      }

      if (paymentMethod === "UPI") {
        window.location.href = `${data.redirect_url}?launch_upi=1`;
      } else {
        window.location.href = data.redirect_url;
      }
    } catch (err) {
      showAlert(err.message);
      isSubmitting = false;
      payUpiBtn.disabled = false;
      payCashBtn.disabled = false;
    }
  }

  payUpiBtn.addEventListener("click", () => submitOrder("UPI"));
  payCashBtn.addEventListener("click", () => submitOrder("Cash"));
})();
