const apiBase = "/api";
const sessionId = `session-${crypto.randomUUID().slice(0, 8)}`;

const elements = {
    messages: document.getElementById("messages"),
    chatForm: document.getElementById("chat-form"),
    chatInput: document.getElementById("chat-input"),
    stateView: document.getElementById("state-view"),
    sessionLabel: document.getElementById("session-id-label"),
    ordersTable: document.getElementById("orders-table"),
    returnsGrid: document.getElementById("returns-grid"),
    statsGrid: document.getElementById("stats-grid"),
    refreshOrders: document.getElementById("refresh-orders"),
    applyReturnFilters: document.getElementById("apply-return-filters"),
    returnStatusFilter: document.getElementById("return-status-filter"),
    returnOrderFilter: document.getElementById("return-order-filter"),
};

elements.sessionLabel.textContent = sessionId;

function addMessage(role, content, meta = "") {
    const wrapper = document.createElement("article");
    wrapper.className = `message ${role}`;
    wrapper.innerHTML = `<div>${content}</div>${meta ? `<small>${meta}</small>` : ""}`;
    elements.messages.appendChild(wrapper);
    elements.messages.scrollTop = elements.messages.scrollHeight;
}

function setLoading(enabled) {
    const existing = document.getElementById("loading-message");
    if (enabled && !existing) {
        const loader = document.createElement("article");
        loader.id = "loading-message";
        loader.className = "message bot loading";
        elements.messages.appendChild(loader);
        elements.messages.scrollTop = elements.messages.scrollHeight;
    }
    if (!enabled && existing) existing.remove();
}

async function fetchJson(url, options = {}) {
    const response = await fetch(url, {
        headers: { "Content-Type": "application/json" },
        ...options,
    });
    if (!response.ok) {
        throw new Error(`Request failed: ${response.status}`);
    }
    return response.json();
}

async function sendMessage(message) {
    addMessage("user", message, new Date().toLocaleTimeString());
    setLoading(true);
    try {
        const payload = await fetchJson(`${apiBase}/chat`, {
            method: "POST",
            body: JSON.stringify({ session_id: sessionId, message }),
        });
        setLoading(false);
        addMessage("bot", payload.message, payload.state.return_id ? `Return: ${payload.state.return_id}` : "LangGraph state updated");
        elements.stateView.textContent = JSON.stringify(payload.state, null, 2);
        await loadDashboardData();
    } catch (error) {
        setLoading(false);
        addMessage("bot", "The backend is not reachable right now. Please try again.", "System");
        console.error(error);
    }
}

function renderOrders(orders) {
    elements.ordersTable.innerHTML = orders
        .map(
            (order) => `
            <tr>
                <td><strong>${order.order_id}</strong></td>
                <td>${order.product_name}</td>
                <td>${new Date(order.delivered_at).toLocaleDateString()}</td>
                <td>${order.status}</td>
                <td>${order.item_condition}</td>
                <td>${order.amount} ${order.currency}</td>
            </tr>
        `
        )
        .join("");
}

function renderStats(orders, returns) {
    const stats = [
        { label: "Orders", value: orders.length },
        { label: "Open Returns", value: returns.filter((item) => item.status !== "refund_processed").length },
        { label: "Refund Processed", value: returns.filter((item) => item.status === "refund_processed").length },
        { label: "Replacement Cases", value: returns.filter((item) => item.return_type === "replacement").length },
    ];

    elements.statsGrid.innerHTML = stats
        .map(
            (stat) => `
            <article class="stat-card">
                <span>${stat.label}</span>
                <strong>${stat.value}</strong>
            </article>
        `
        )
        .join("");
}

function renderReturns(returns) {
    if (!returns.length) {
        elements.returnsGrid.innerHTML = `<article class="return-card">No returns match the selected filters.</article>`;
        return;
    }

    elements.returnsGrid.innerHTML = returns
        .map(
            (item) => `
            <article class="return-card">
                <div class="return-card-header">
                    <div>
                        <p class="eyebrow">Order ${item.order_public_id || item.order_id}</p>
                        <h3>${item.return_id}</h3>
                    </div>
                    <span class="status-pill">${item.status}</span>
                </div>
                <p><strong>Type:</strong> ${item.return_type}</p>
                <p><strong>Reason:</strong> ${item.reason}</p>
                <p><strong>Eligibility:</strong> ${item.eligibility_reason}</p>
                <p><strong>Pickup:</strong> ${item.pickup_date || "TBD"} ${item.pickup_window || ""}</p>
                <p><strong>Refund:</strong> ${item.refund_status}</p>
                <div class="timeline">
                    ${item.status_logs
                        .map(
                            (log) => `
                            <div class="timeline-item">
                                <span>${log.status}</span>
                                <span>${new Date(log.created_at).toLocaleString()}</span>
                            </div>
                            <div>${log.message}</div>
                        `
                        )
                        .join("")}
                </div>
            </article>
        `
        )
        .join("");
}

async function loadOrders() {
    const orders = await fetchJson(`${apiBase}/orders`);
    renderOrders(orders);
    return orders;
}

async function loadReturns() {
    const params = new URLSearchParams();
    if (elements.returnStatusFilter.value) params.set("status", elements.returnStatusFilter.value);
    if (elements.returnOrderFilter.value) params.set("order_id", elements.returnOrderFilter.value.trim());

    const suffix = params.toString() ? `?${params.toString()}` : "";
    const returns = await fetchJson(`${apiBase}/returns${suffix}`);
    renderReturns(returns);
    return returns;
}

async function loadDashboardData() {
    const [orders, returns] = await Promise.all([loadOrders(), loadReturns()]);
    renderStats(orders, returns);
}

document.querySelectorAll(".nav-link").forEach((button) => {
    button.addEventListener("click", () => {
        document.querySelectorAll(".nav-link").forEach((item) => item.classList.remove("active"));
        document.querySelectorAll(".view").forEach((item) => item.classList.remove("active"));
        button.classList.add("active");
        document.getElementById(`view-${button.dataset.view}`).classList.add("active");
    });
});

elements.chatForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const message = elements.chatInput.value.trim();
    if (!message) return;
    elements.chatInput.value = "";
    await sendMessage(message);
});

elements.refreshOrders.addEventListener("click", loadDashboardData);
elements.applyReturnFilters.addEventListener("click", loadReturns);

addMessage(
    "bot",
    "Hello, I can handle returns end-to-end. Share an order ID and tell me if the item is damaged, wrong, or a change-of-mind return.",
    "Automated returns assistant"
);
elements.stateView.textContent = JSON.stringify({ session_id: sessionId }, null, 2);
loadDashboardData();
