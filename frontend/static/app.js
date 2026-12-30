function badge(st) {
  if (st === "instant_refund_approved" || st === "auto_approved" || st === "refunded_mock") return "badge badge-ok";
  if (st === "auto_rejected" || st === "out_of_window_closed") return "badge badge-bad";
  return "badge badge-warn";
}

async function loadSummary() {
  const res = await fetch("/api/summary");
  const d = await res.json();
  const b = d.benchmark || {};
  document.getElementById("kpiOrders").textContent = (b.reconciliation?.mart_orders_count ?? 0).toLocaleString();
  document.getElementById("kpiLate").textContent = b.reconciliation ? `${(b.reconciliation.late_delivery_rate * 100).toFixed(1)}%` : "—";
  document.getElementById("kpiCorr").textContent = b.olist_descriptive_correlation?.spearman_delay_vs_review ?? "—";
  document.getElementById("kpiAcc").textContent = b.seeded_replay_300
    ? `${(b.seeded_replay_300.guided_flow_routing_accuracy * 100).toFixed(1)}%`
    : "—";

  const segs = d.olist_friction?.segments || [];
  if (segs.length) {
    Plotly.newPlot("frictionChart", [{
      x: segs.map((s) => s.delivery_segment),
      y: segs.map((s) => s.low_review_share * 100),
      type: "bar",
      marker: { color: "#0284c7" },
    }], { margin: { t: 10, r: 10, b: 60, l: 44 }, yaxis: { title: "1-2 Star Review Share (%)" } }, { responsive: true });
  }

  const fCounts = b.seeded_replay_300?.fixed_state_breakdown || {};
  const gCounts = b.seeded_replay_300?.guided_state_breakdown || {};
  const states = Array.from(new Set([...Object.keys(fCounts), ...Object.keys(gCounts)]));
  if (states.length) {
    Plotly.newPlot("triageChart", [
      { x: states, y: states.map((s) => fCounts[s] || 0), name: "Fixed Rule", type: "bar", marker: { color: "#64748b" } },
      { x: states, y: states.map((s) => gCounts[s] || 0), name: "Guided Flow", type: "bar", marker: { color: "#15803d" } },
    ], { margin: { t: 10, r: 10, b: 68, l: 42 }, barmode: "group" }, { responsive: true });
  }
}

async function loadSamples() {
  const res = await fetch("/api/orders/sample?limit=15");
  const d = await res.json();
  const sel = document.getElementById("orderSelect");
  sel.innerHTML = (d.orders || []).map((o) =>
    `<option value="${o.order_id}">${o.order_id.slice(0, 12)}… | ${o.primary_category} | R$${o.order_items_total_brl.toFixed(0)} | delay=${o.delivery_delay_days ?? "NA"}d</option>`
  ).join("");
}

async function loadReturns() {
  const res = await fetch("/api/returns");
  const d = await res.json();
  document.getElementById("kpiReturns").textContent = d.count ?? 0;
  const tbody = document.getElementById("returnsBody");
  if (!d.returns?.length) {
    tbody.innerHTML = '<tr><td colspan="5">Submit a return request to inspect guided vs fixed-rule routing.</td></tr>';
    return;
  }
  tbody.innerHTML = d.returns.map((r) => `
    <tr>
      <td><code>${r.return_id}</code><br/>Order: <code>${r.order_id.slice(0, 12)}…</code></td>
      <td><strong>${r.flow_mode}</strong><br/>${r.reason} (${r.item_condition})</td>
      <td><span class="${badge(r.routing_state)}">${r.routing_state}</span><br/><small>${r.reason_detail}</small></td>
      <td>${r.final_disposition || r.recommended_disposition}<br/><span class="${badge(r.refund_status)}">${r.refund_status}</span> (R$${r.simulated_refund_brl})</td>
      <td>
        <button type="button" class="btn" onclick="restock('${r.return_id}', 'restock_grade_a')">Approve Restock</button>
        <button type="button" class="btn btn-sec" style="margin-top:4px;" onclick="escalate('${r.return_id}')">Escalate</button>
      </td>
    </tr>
  `).join("");
}

async function loadSupport() {
  const res = await fetch("/api/support");
  const d = await res.json();
  document.getElementById("kpiEsc").textContent = d.count ?? 0;
  const box = document.getElementById("escalationsBox");
  box.innerHTML = d.tickets?.length
    ? d.tickets.map((t) => `<div style="border-bottom:1px solid #e2e8f0; padding:6px 0;"><code>${t.ticket_id}</code> [${t.priority}] — ${t.description}</div>`).join("")
    : "No escalations opened yet.";
}

async function restock(id, disp) {
  await fetch(`/api/returns/${id}/restock`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-User-Role": "merchant" },
    body: JSON.stringify({ disposition: disp, reviewer: "Warehouse QA", approve_simulated_refund: true, note: "Verified in UI" }),
  });
  await loadReturns();
}

async function escalate(id) {
  await fetch("/api/support", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ return_id: id, priority: "high", description: "Carrier delivery exception follow-up" }),
  });
  await loadSupport();
}

document.getElementById("returnForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const res = await fetch("/api/returns", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      order_id: document.getElementById("orderSelect").value,
      reason: document.getElementById("issueReason").value,
      item_condition: document.getElementById("itemCond").value,
      days_since_delivery: Number(document.getElementById("daysSince").value),
      flow_mode: document.getElementById("flowMode").value,
      idempotency_key: document.getElementById("idemKey").value.trim() || `ret-${Date.now()}`,
      note: "Submitted via ReturnFlux v2 UI",
    }),
  });
  const out = await res.json();
  document.getElementById("orderInfoBox").innerHTML = `Processed in ${out.latency_ms}ms (created=${out.created}): <strong>${out.return_case?.routing_state}</strong>`;
  await loadReturns();
});

(async () => {
  await loadSummary();
  await loadSamples();
  await loadReturns();
  await loadSupport();
})();
