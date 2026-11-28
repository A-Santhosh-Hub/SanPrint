/**
 * SanPrint - Shopkeeper Dashboard Controller (Vanilla JS)
 * Zero Emojis - Uses clean vector SVG icons and editorial typography.
 */
(function () {
  "use strict";

  const savedTheme = localStorage.getItem("sanprint_theme") || "light";
  document.documentElement.setAttribute("data-theme", savedTheme);
  const themeToggleBtn = document.getElementById("themeToggleBtn");
  if (themeToggleBtn) {
    themeToggleBtn.addEventListener("click", () => {
      const curr = document.documentElement.getAttribute("data-theme") || "light";
      const next = curr === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      localStorage.setItem("sanprint_theme", next);
    });
  }

  let soundEnabled = localStorage.getItem("sanprint_sound") !== "off";
  const soundToggleBtn = document.getElementById("soundToggleBtn");
  const soundBtnText = document.getElementById("soundBtnText");
  function updateSoundBtnLabel() {
    if (soundBtnText) {
      soundBtnText.textContent = soundEnabled ? "Audio Alert: ON" : "Audio Alert: OFF";
    }
  }
  updateSoundBtnLabel();

  if (soundToggleBtn) {
    soundToggleBtn.addEventListener("click", () => {
      soundEnabled = !soundEnabled;
      localStorage.setItem("sanprint_sound", soundEnabled ? "on" : "off");
      updateSoundBtnLabel();
      if (soundEnabled) playNewOrderChime();
    });
  }

  function playNewOrderChime() {
    if (!soundEnabled) return;
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) return;
      const ctx = new AudioCtx();
      const now = ctx.currentTime;

      [523.25, 783.99].forEach((freq, idx) => {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = "sine";
        osc.frequency.setValueAtTime(freq, now + idx * 0.16);
        gain.gain.setValueAtTime(0.18, now + idx * 0.16);
        gain.gain.exponentialRampToValueAtTime(0.001, now + idx * 0.16 + 0.35);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now + idx * 0.16);
        osc.stop(now + idx * 0.16 + 0.36);
      });
    } catch (e) {}
  }

  const adminToast = document.getElementById("adminToast");
  let toastTimer = null;
  function showToast(msg, isError = false) {
    if (!adminToast) return;
    adminToast.textContent = msg;
    adminToast.className = isError ? "alert alert-error" : "alert alert-success";
    adminToast.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      adminToast.classList.add("hidden");
    }, 3500);
  }

  function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str == null ? "" : String(str);
    return div.innerHTML;
  }

  function statusBadgeClass(status) {
    return "badge badge-" + String(status || "Received").toLowerCase().replace(/\s+/g, "-");
  }

  function formatTime(isoStr) {
    if (!isoStr) return "";
    const parts = isoStr.split("T");
    return parts[1] ? parts[1].slice(0, 5) : isoStr;
  }

  const tabBtns = document.querySelectorAll(".tab-btn");
  const tabPanels = document.querySelectorAll(".tab-panel");

  function switchTab(targetId) {
    tabBtns.forEach((b) => {
      const active = b.getAttribute("data-tab") === targetId;
      b.classList.toggle("active", active);
      b.setAttribute("aria-selected", active ? "true" : "false");
    });
    tabPanels.forEach((p) => {
      p.classList.toggle("hidden", p.id !== targetId);
    });

    if (targetId === "queueTab") fetchLiveQueue();
    if (targetId === "historyTab") fetchHistoryAndReports();
    if (targetId === "customersTab") fetchCustomers();
  }

  tabBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      switchTab(btn.getAttribute("data-tab"));
    });
  });

  let knownOrderIds = new Set();
  let initialLoadComplete = false;
  let currentQueueOrders = [];
  let activeModalOrderId = null;

  const liveQueueContainer = document.getElementById("liveQueueContainer");
  const activeQueueCountBadge = document.getElementById("activeQueueCountBadge");
  const queueFilterSelect = document.getElementById("queueFilterSelect");

  async function fetchLiveQueue() {
    try {
      const res = await fetch("/admin/api/queue", { cache: "no-store" });
      if (res.status === 401) {
        window.location.href = "/admin/login";
        return;
      }
      const data = await res.json();
      if (!data.ok) return;

      const orders = data.orders || [];
      currentQueueOrders = orders;

      const newlyArrivedIds = new Set();
      orders.forEach((o) => {
        if (!knownOrderIds.has(o.order_id)) {
          knownOrderIds.add(o.order_id);
          if (initialLoadComplete) {
            newlyArrivedIds.add(o.order_id);
          }
        }
      });

      if (newlyArrivedIds.size > 0) {
        playNewOrderChime();
        showToast(`${newlyArrivedIds.size} new print order received.`);
      }
      initialLoadComplete = true;

      if (data.shop) {
        updateHeaderShopOpenButton(data.shop.is_open);
        const hName = document.getElementById("headerShopName");
        if (hName) hName.textContent = data.shop.shop_name;
      }

      renderQueueCards(orders, newlyArrivedIds);

      if (activeModalOrderId) {
        const updatedOrder = orders.find((o) => o.order_id === activeModalOrderId);
        if (updatedOrder) renderOrderDetailModal(updatedOrder);
      }
    } catch (err) {}
  }

  function renderQueueCards(orders, newlyArrivedIds = new Set()) {
    const activeStatuses = ["Received", "Payment confirmed", "Printing", "Ready for pickup"];
    const activeCount = orders.filter((o) => activeStatuses.includes(o.status)).length;
    if (activeQueueCountBadge) activeQueueCountBadge.textContent = activeCount;

    const filterMode = queueFilterSelect ? queueFilterSelect.value : "ACTIVE";
    const filtered =
      filterMode === "ACTIVE"
        ? orders.filter((o) => activeStatuses.includes(o.status))
        : orders;

    if (filtered.length === 0) {
      liveQueueContainer.innerHTML = `
        <div class="card" style="grid-column: 1 / -1; text-align:center; padding:2.5rem 1rem;">
          <div class="icon-box icon-box-lg" style="margin:0 auto 0.75rem auto;">
            <svg class="svg-icon svg-icon-lg" viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"/></svg>
          </div>
          <h3 style="margin:0 0 0.25rem 0;">No Active Orders in Queue</h3>
          <p class="small muted" style="margin:0;">Incoming customer print jobs will appear here automatically.</p>
        </div>
      `;
      return;
    }

    liveQueueContainer.innerHTML = filtered
      .map((o) => {
        const isNew = newlyArrivedIds.has(o.order_id);
        const payBadgeClass = o.payment_status === "Paid" ? "badge-paid" : "badge-pending";
        const filesSummary = (o.items || [])
          .map((it) => {
            const mode = it.color_mode === "color" ? "Colour" : "B&W";
            const side = it.sides === "double" ? "2-Sided" : "1-Sided";
            return `
              <div style="display:flex;justify-content:space-between;font-size:0.85rem;padding:0.3rem 0;border-bottom:1px dashed var(--border);">
                <span style="font-weight:600;word-break:break-all;">
                  ${escapeHtml(it.original_name)}
                </span>
                <span class="muted" style="white-space:nowrap;margin-left:0.5rem;">
                  ${it.page_count}p &times; ${it.copies} (${mode}, ${side}, ${it.paper_size})
                </span>
              </div>
            `;
          })
          .join("");

        return `
          <article class="order-card ${isNew ? "highlight-new" : ""}" data-order-id="${o.order_id}">
            <div>
              <div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;margin-bottom:0.7rem;">
                <div style="display:flex;align-items:center;gap:0.6rem;">
                  <span class="token-pill">#${o.token_number}</span>
                  <div>
                    <div style="font-weight:700;font-size:1rem;">${escapeHtml(o.customer_name)}</div>
                    <div class="small muted">${escapeHtml(o.customer_mobile)} &bull; ${formatTime(o.created_at)}</div>
                  </div>
                </div>
                <span class="${statusBadgeClass(o.status)}">${escapeHtml(o.status)}</span>
              </div>

              <div style="background:var(--bg-subtle);border-radius:8px;padding:0.55rem 0.75rem;margin-bottom:0.8rem;">
                ${filesSummary}
              </div>
            </div>

            <div>
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.75rem;">
                <div>
                  <span class="badge ${payBadgeClass}">${escapeHtml(o.payment_method)} &bull; ${escapeHtml(o.payment_status)}</span>
                  <span class="small muted" style="margin-left:0.35rem;">${o.total_pages} pages</span>
                </div>
                <div style="font-size:1.18rem;font-weight:800;">₹${Number(o.total_amount).toFixed(2)}</div>
              </div>

              <div style="display:flex;flex-wrap:wrap;gap:0.4rem;">
                <button
                  type="button"
                  class="btn btn-secondary btn-sm open-detail-btn"
                  data-order-id="${o.order_id}"
                  style="flex:1;"
                >
                  Files &amp; Print (${(o.items || []).length})
                </button>

                ${
                  o.payment_status !== "Paid" && o.status !== "Cancelled"
                    ? `<button type="button" class="btn btn-success btn-sm quick-status-btn" data-order-id="${o.order_id}" data-status="Payment confirmed" data-pay="Paid">
                         Confirm Paid
                       </button>`
                    : ""
                }

                ${
                  o.status === "Received" || o.status === "Payment confirmed"
                    ? `<button type="button" class="btn btn-primary btn-sm quick-status-btn" data-order-id="${o.order_id}" data-status="Printing">
                         Start Print
                       </button>`
                    : ""
                }

                ${
                  o.status === "Printing"
                    ? `<button type="button" class="btn btn-primary btn-sm quick-status-btn" data-order-id="${o.order_id}" data-status="Ready for pickup">
                         Mark Ready
                       </button>`
                    : ""
                }

                ${
                  o.status === "Ready for pickup"
                    ? `<button type="button" class="btn btn-success btn-sm quick-status-btn" data-order-id="${o.order_id}" data-status="Completed">
                         Complete
                       </button>`
                    : ""
                }
              </div>
            </div>
          </article>
        `;
      })
      .join("");
  }

  if (queueFilterSelect) {
    queueFilterSelect.addEventListener("change", () => renderQueueCards(currentQueueOrders));
  }
  const refreshQueueNowBtn = document.getElementById("refreshQueueNowBtn");
  if (refreshQueueNowBtn) {
    refreshQueueNowBtn.addEventListener("click", fetchLiveQueue);
  }

  async function updateOrderStatus(orderId, payload) {
    try {
      const res = await fetch(`/admin/api/orders/${encodeURIComponent(orderId)}/status`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        showToast(data.error || "Failed to update order status.", true);
        return null;
      }
      showToast(`Order #${data.order.token_number} marked as "${data.order.status}"`);
      await fetchLiveQueue();
      return data.order;
    } catch (err) {
      showToast("Network error while updating order.", true);
      return null;
    }
  }

  liveQueueContainer.addEventListener("click", async (e) => {
    const detailBtn = e.target.closest(".open-detail-btn");
    if (detailBtn) {
      const oid = detailBtn.getAttribute("data-order-id");
      openOrderDetailModal(oid);
      return;
    }

    const statusBtn = e.target.closest(".quick-status-btn");
    if (statusBtn) {
      const oid = statusBtn.getAttribute("data-order-id");
      const newStatus = statusBtn.getAttribute("data-status");
      const payStatus = statusBtn.getAttribute("data-pay");
      const payload = { status: newStatus };
      if (payStatus) payload.payment_status = payStatus;
      await updateOrderStatus(oid, payload);
    }
  });

  const orderDetailModal = document.getElementById("orderDetailModal");
  const modalOrderTitle = document.getElementById("modalOrderTitle");
  const modalOrderMeta = document.getElementById("modalOrderMeta");
  const modalOrderBody = document.getElementById("modalOrderBody");
  const closeOrderModalBtn = document.getElementById("closeOrderModalBtn");

  async function openOrderDetailModal(orderId) {
    activeModalOrderId = orderId;
    let order = currentQueueOrders.find((o) => o.order_id === orderId);
    if (!order) {
      const res = await fetch(`/admin/api/orders/${encodeURIComponent(orderId)}`);
      const data = await res.json();
      if (data.ok) order = data.order;
    }
    if (!order) return;
    renderOrderDetailModal(order);
    orderDetailModal.classList.remove("hidden");
  }

  function closeOrderDetailModal() {
    activeModalOrderId = null;
    orderDetailModal.classList.add("hidden");
  }

  if (closeOrderModalBtn) {
    closeOrderModalBtn.addEventListener("click", closeOrderDetailModal);
  }

  function renderOrderDetailModal(order) {
    modalOrderTitle.textContent = `Token #${order.token_number} — ${order.customer_name}`;
    modalOrderMeta.textContent = `Order ${order.order_number} • Mobile: ${order.customer_mobile} • Received: ${order.created_at}`;

    const itemsHtml = (order.items || [])
      .map((it, idx) => {
        const mode = it.color_mode === "color" ? "Full Colour" : "Black & White";
        const side = it.sides === "double" ? "Double-Sided" : "Single-Sided";
        return `
          <div class="card" style="margin-bottom:0.75rem;padding:0.95rem;background:var(--bg-subtle);">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:0.75rem;flex-wrap:wrap;">
              <div>
                <div style="font-weight:700;font-size:0.98rem;">${idx + 1}. ${escapeHtml(it.original_name)}</div>
                <div class="small muted" style="margin-top:0.2rem;">
                  <strong>${it.page_count} pages</strong> &times; <strong>${it.copies} copies</strong>
                  = ${it.total_pages} printed pages (${it.total_sheets} sheets)
                </div>
                <div style="display:flex;gap:0.4rem;flex-wrap:wrap;margin-top:0.4rem;">
                  <span class="badge badge-received">${mode}</span>
                  <span class="badge badge-completed">${side}</span>
                  <span class="badge badge-completed">Paper: ${escapeHtml(it.paper_size)}</span>
                  <span class="badge badge-paid">₹${Number(it.line_total).toFixed(2)}</span>
                </div>
                ${
                  it.note
                    ? `<div class="small" style="margin-top:0.45rem;color:var(--warning);font-weight:600;">Instruction: "${escapeHtml(it.note)}"</div>`
                    : ""
                }
              </div>

              <div style="display:flex;flex-wrap:wrap;gap:0.4rem;">
                <a
                  href="/admin/files/${it.file_id}/view"
                  target="_blank"
                  class="btn btn-secondary btn-sm"
                >
                  Preview
                </a>
                <a
                  href="/admin/files/${it.file_id}/download"
                  class="btn btn-secondary btn-sm"
                >
                  Download
                </a>
                <a
                  href="/admin/files/${it.file_id}/print-view"
                  target="_blank"
                  class="btn btn-primary btn-sm"
                >
                  Browser Print
                </a>
                <button
                  type="button"
                  class="btn btn-outline btn-sm win-open-btn"
                  data-file-id="${it.file_id}"
                  data-action="open"
                  title="Open with default Windows desktop app"
                >
                  Windows App
                </button>
              </div>
            </div>
          </div>
        `;
      })
      .join("");

    modalOrderBody.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.75rem;margin-bottom:1rem;padding:0.75rem 1rem;background:var(--bg-subtle);border-radius:8px;">
        <div>
          <span class="${statusBadgeClass(order.status)}" style="font-size:0.9rem;">Status: ${escapeHtml(order.status)}</span>
          <span class="badge ${order.payment_status === "Paid" ? "badge-paid" : "badge-pending"}" style="margin-left:0.4rem;font-size:0.9rem;">
            ${escapeHtml(order.payment_method)} • ${escapeHtml(order.payment_status)}
          </span>
        </div>
        <div style="font-size:1.3rem;font-weight:800;">Total: ₹${Number(order.total_amount).toFixed(2)}</div>
      </div>

      ${
        order.cancel_reason
          ? `<div class="alert alert-error"><strong>Cancel Reason:</strong> ${escapeHtml(order.cancel_reason)}</div>`
          : ""
      }

      <h3 style="font-size:0.98rem;margin-bottom:0.5rem;">Attached Documents (${(order.items || []).length})</h3>
      ${itemsHtml}

      <h3 style="font-size:0.98rem;margin:1.1rem 0 0.5rem 0;">Order Status Actions</h3>
      <div style="display:flex;flex-wrap:wrap;gap:0.5rem;margin-bottom:1rem;">
        <button type="button" class="btn btn-success btn-sm modal-status-action" data-status="Payment confirmed" data-pay="Paid">
          Confirm Payment (${escapeHtml(order.payment_method)} Received)
        </button>
        <button type="button" class="btn btn-primary btn-sm modal-status-action" data-status="Printing">
          Start Printing
        </button>
        <button type="button" class="btn btn-primary btn-sm modal-status-action" data-status="Ready for pickup">
          Mark Ready for Pickup
        </button>
        <button type="button" class="btn btn-success btn-sm modal-status-action" data-status="Completed">
          Mark Completed
        </button>
      </div>

      <div style="border-top:1px solid var(--border);padding-top:0.85rem;display:flex;gap:0.5rem;align-items:center;flex-wrap:wrap;">
        <input
          type="text"
          id="modalCancelReasonInput"
          placeholder="Reason for cancellation (e.g. Corrupted file, customer requested)..."
          value="${escapeHtml(order.cancel_reason || "")}"
          style="flex:1;min-height:40px;"
        >
        <button type="button" id="modalCancelOrderBtn" class="btn btn-danger btn-sm">
          Cancel Order
        </button>
      </div>
    `;
  }

  modalOrderBody.addEventListener("click", async (e) => {
    if (!activeModalOrderId) return;

    const statusBtn = e.target.closest(".modal-status-action");
    if (statusBtn) {
      const newStatus = statusBtn.getAttribute("data-status");
      const pay = statusBtn.getAttribute("data-pay");
      const payload = { status: newStatus };
      if (pay) payload.payment_status = pay;
      const updated = await updateOrderStatus(activeModalOrderId, payload);
      if (updated) renderOrderDetailModal(updated);
      return;
    }

    if (e.target.id === "modalCancelOrderBtn") {
      const reasonInput = document.getElementById("modalCancelReasonInput");
      const reason = (reasonInput ? reasonInput.value : "").trim() || "Cancelled by shopkeeper";
      const updated = await updateOrderStatus(activeModalOrderId, {
        status: "Cancelled",
        cancel_reason: reason,
      });
      if (updated) renderOrderDetailModal(updated);
      return;
    }

    const winBtn = e.target.closest(".win-open-btn");
    if (winBtn) {
      const fid = winBtn.getAttribute("data-file-id");
      const action = winBtn.getAttribute("data-action") || "open";
      try {
        const res = await fetch(`/admin/api/files/${encodeURIComponent(fid)}/open-local`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action }),
        });
        const data = await res.json();
        showToast(data.message || data.error, !data.ok);
      } catch (err) {
        showToast("Could not open file in Windows app.", true);
      }
    }
  });

  const qrCodeModal = document.getElementById("qrCodeModal");
  const showQrModalBtn = document.getElementById("showQrModalBtn");
  const closeQrModalBtn = document.getElementById("closeQrModalBtn");
  if (showQrModalBtn) {
    showQrModalBtn.addEventListener("click", () => qrCodeModal.classList.remove("hidden"));
  }
  if (closeQrModalBtn) {
    closeQrModalBtn.addEventListener("click", () => qrCodeModal.classList.add("hidden"));
  }

  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeOrderDetailModal();
      if (qrCodeModal) qrCodeModal.classList.add("hidden");
    }
  });

  const quickToggleOpenBtn = document.getElementById("quickToggleOpenBtn");
  const quickToggleOpenText = document.getElementById("quickToggleOpenText");
  let currentShopOpenState = quickToggleOpenBtn
    ? quickToggleOpenBtn.classList.contains("badge-open")
    : true;

  function updateHeaderShopOpenButton(isOpen) {
    currentShopOpenState = Boolean(isOpen);
    if (!quickToggleOpenBtn) return;
    quickToggleOpenBtn.className = isOpen ? "badge badge-open" : "badge badge-closed";
    if (quickToggleOpenText) {
      quickToggleOpenText.textContent = isOpen
        ? "Shop Open (Click to Close)"
        : "Shop Closed (Click to Open)";
    }
    const selectEl = document.getElementById("shopOpenSelect");
    if (selectEl) selectEl.value = isOpen ? "true" : "false";
  }

  if (quickToggleOpenBtn) {
    quickToggleOpenBtn.addEventListener("click", async () => {
      const nextState = !currentShopOpenState;
      const res = await fetch("/admin/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_open: nextState }),
      });
      const data = await res.json();
      if (data.ok) {
        updateHeaderShopOpenButton(data.settings.is_open);
        showToast(
          data.settings.is_open
            ? "Shop is now OPEN for online orders."
            : "Shop is now CLOSED. Customers see the closed message."
        );
      }
    });
  }

  async function fetchHistoryAndReports() {
    const search = (document.getElementById("histSearch")?.value || "").trim();
    const dateFrom = document.getElementById("histDateFrom")?.value || "";
    const dateTo = document.getElementById("histDateTo")?.value || "";
    const status = document.getElementById("histStatus")?.value || "ALL";
    const payment = document.getElementById("histPayment")?.value || "ALL";

    const params = new URLSearchParams();
    if (search) params.set("search", search);
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    if (status !== "ALL") params.set("status", status);
    if (payment !== "ALL") params.set("payment_method", payment);

    try {
      const res = await fetch(`/admin/api/history?${params.toString()}`);
      const data = await res.json();
      if (!data.ok) return;

      const sum = data.daily_summary || {};
      document.getElementById("kpiTotalOrders").textContent = sum.total_orders || 0;
      document.getElementById("kpiPagesPrinted").textContent = sum.pages_printed || 0;
      document.getElementById("kpiRevenue").textContent = `₹${Number(sum.revenue || 0).toFixed(2)}`;
      document.getElementById("kpiPaymentSplit").textContent = `UPI: ₹${Number(
        sum.upi_revenue || 0
      ).toFixed(0)} (${sum.upi_count || 0}) | Cash: ₹${Number(sum.cash_revenue || 0).toFixed(0)} (${
        sum.cash_count || 0
      })`;

      const days = data.last_7_days || [];
      const maxRev = Math.max(10, ...days.map((d) => Number(d.revenue || 0)));
      const chartEl = document.getElementById("sevenDayChart");
      if (chartEl) {
        chartEl.innerHTML = days
          .map((d) => {
            const heightPct = Math.max(4, Math.round((Number(d.revenue) / maxRev) * 115));
            return `
              <div class="bar-col">
                <div class="bar-val">₹${Number(d.revenue).toFixed(0)}</div>
                <div class="bar-fill" style="height:${heightPct}px;" title="${d.date}: ${d.order_count} orders, ${d.pages} pages"></div>
                <div class="bar-label">${escapeHtml(d.label)}<br><span class="small">(${d.order_count})</span></div>
              </div>
            `;
          })
          .join("");
      }

      const tbody = document.getElementById("historyTableBody");
      const orders = data.orders || [];
      if (orders.length === 0) {
        tbody.innerHTML = `<tr><td colspan="9" class="muted" style="text-align:center;padding:1.5rem;">No matching orders found.</td></tr>`;
        return;
      }

      tbody.innerHTML = orders
        .map((o) => {
          return `
            <tr>
              <td><strong>#${o.token_number}</strong></td>
              <td class="mono small">${escapeHtml(o.order_number)}</td>
              <td class="small">${escapeHtml(o.order_date)} ${formatTime(o.created_at)}</td>
              <td>
                <strong>${escapeHtml(o.customer_name)}</strong>
                <div class="small muted">${escapeHtml(o.customer_mobile)}</div>
              </td>
              <td class="small">${(o.items || []).length} file(s) &bull; ${o.total_pages} pgs</td>
              <td><strong>₹${Number(o.total_amount).toFixed(2)}</strong></td>
              <td>
                <span class="badge ${o.payment_status === "Paid" ? "badge-paid" : "badge-pending"}">
                  ${escapeHtml(o.payment_method)} (${escapeHtml(o.payment_status)})
                </span>
              </td>
              <td><span class="${statusBadgeClass(o.status)}">${escapeHtml(o.status)}</span></td>
              <td>
                <button type="button" class="btn btn-secondary btn-sm hist-view-btn" data-order-id="${o.order_id}">
                  View / Print
                </button>
              </td>
            </tr>
          `;
        })
        .join("");
    } catch (err) {
      showToast("Failed to load order history.", true);
    }
  }

  document.getElementById("applyHistoryFilterBtn")?.addEventListener("click", fetchHistoryAndReports);
  document.getElementById("resetHistoryFilterBtn")?.addEventListener("click", () => {
    document.getElementById("histSearch").value = "";
    document.getElementById("histDateFrom").value = "";
    document.getElementById("histDateTo").value = "";
    document.getElementById("histStatus").value = "ALL";
    document.getElementById("histPayment").value = "ALL";
    fetchHistoryAndReports();
  });

  document.getElementById("historyTableBody")?.addEventListener("click", (e) => {
    const btn = e.target.closest(".hist-view-btn");
    if (btn) {
      openOrderDetailModal(btn.getAttribute("data-order-id"));
    }
  });

  async function fetchCustomers() {
    const q = (document.getElementById("customerSearchInput")?.value || "").trim();
    const url = q ? `/admin/api/customers?search=${encodeURIComponent(q)}` : "/admin/api/customers";
    try {
      const res = await fetch(url);
      const data = await res.json();
      if (!data.ok) return;
      const tbody = document.getElementById("customersTableBody");
      const list = data.customers || [];
      if (list.length === 0) {
        tbody.innerHTML = `<tr><td colspan="6" class="muted" style="text-align:center;padding:1.5rem;">No customers recorded yet.</td></tr>`;
        return;
      }
      tbody.innerHTML = list
        .map(
          (c) => `
          <tr>
            <td><strong>${escapeHtml(c.name)}</strong></td>
            <td class="mono">${escapeHtml(c.mobile)}</td>
            <td><span class="badge badge-received">${c.order_count} orders</span></td>
            <td><strong>₹${Number(c.total_spent).toFixed(2)}</strong></td>
            <td class="small muted">${escapeHtml(c.first_seen_at.replace("T", " "))}</td>
            <td class="small muted">${escapeHtml(c.last_order_at.replace("T", " "))}</td>
          </tr>
        `
        )
        .join("");
    } catch (err) {
      showToast("Failed to load customer list.", true);
    }
  }

  document.getElementById("customerSearchInput")?.addEventListener("input", () => {
    fetchCustomers();
  });

  document.getElementById("pricingForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      rate_bw: parseFloat(document.getElementById("rateBwInput").value),
      rate_color: parseFloat(document.getElementById("rateColorInput").value),
      double_sided_discount: parseFloat(document.getElementById("doubleDiscountInput").value),
      min_order_charge: parseFloat(document.getElementById("minOrderChargeInput").value),
      multiplier_a4: parseFloat(document.getElementById("multA4Input").value),
      multiplier_a3: parseFloat(document.getElementById("multA3Input").value),
      multiplier_a5: parseFloat(document.getElementById("multA5Input").value),
    };
    const res = await fetch("/admin/api/pricing", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (res.ok && data.ok) {
      showToast("Pricing rates saved. New customer orders will use the updated rates immediately.");
    } else {
      showToast(data.error || "Could not save pricing settings.", true);
    }
  });

  document.getElementById("shopSettingsForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      shop_name: document.getElementById("shopNameInput").value,
      shop_upi_id: document.getElementById("shopUpiInput").value,
      shop_phone: document.getElementById("shopPhoneInput").value,
      retention_days: parseInt(document.getElementById("retentionDaysInput").value, 10),
      is_open: document.getElementById("shopOpenSelect").value === "true",
      closed_message: document.getElementById("closedMessageInput").value,
      new_password: document.getElementById("newAdminPasswordInput").value,
    };
    const res = await fetch("/admin/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (res.ok && data.ok) {
      document.getElementById("newAdminPasswordInput").value = "";
      updateHeaderShopOpenButton(data.settings.is_open);
      document.getElementById("headerShopName").textContent = data.settings.shop_name;
      showToast("Shop settings saved.");
    } else {
      showToast(data.error || "Could not save shop settings.", true);
    }
  });

  fetchLiveQueue();
  setInterval(fetchLiveQueue, 3000);
})();
