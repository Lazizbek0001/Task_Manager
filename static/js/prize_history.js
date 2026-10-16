let currentPage = 1;
let totalPages = 1;

const prizeHistoryPage = document.getElementById("prizeHistoryPage");
const prizeHistoryJsonUrl = prizeHistoryPage ? prizeHistoryPage.dataset.historyUrl : "";

const historyTableBody = document.getElementById("historyTableBody");
const historyInfo = document.getElementById("historyInfo");
const paginationInfo = document.getElementById("paginationInfo");
const pageNumbers = document.getElementById("pageNumbers");

const statusFilter = document.getElementById("statusFilter");
const perPageSelect = document.getElementById("perPageSelect");
const refreshBtn = document.getElementById("refreshBtn");

const prevBtn = document.getElementById("prevBtn");
const nextBtn = document.getElementById("nextBtn");

function escapeHtml(value) {
    if (value === null || value === undefined) return "";

    return String(value)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}

function buildHistoryUrl(page = 1) {
    const params = new URLSearchParams();

    params.set("page", page);
    params.set("per_page", perPageSelect.value);

    if (statusFilter.value) {
        params.set("status", statusFilter.value);
    }

    return `${prizeHistoryJsonUrl}?${params.toString()}`;
}

function getStatusBadge(status, statusDisplay) {
    if (status === "pending") {
        return `
            <span class="status-pill pending">
                <i class="fa-solid fa-clock"></i>
                ${escapeHtml(statusDisplay)}
            </span>
        `;
    }

    if (status === "approved") {
        return `
            <span class="status-pill approved">
                <i class="fa-solid fa-circle-check"></i>
                ${escapeHtml(statusDisplay)}
            </span>
        `;
    }

    if (status === "rejected") {
        return `
            <span class="status-pill rejected">
                <i class="fa-solid fa-circle-xmark"></i>
                ${escapeHtml(statusDisplay)}
            </span>
        `;
    }

    if (status === "cancelled") {
        return `
            <span class="status-pill cancelled">
                <i class="fa-solid fa-ban"></i>
                ${escapeHtml(statusDisplay)}
            </span>
        `;
    }

    return `
        <span class="status-pill default">
            ${escapeHtml(statusDisplay)}
        </span>
    `;
}

async function loadHistory(page = 1) {
    currentPage = page;

    historyTableBody.innerHTML = `
        <tr>
            <td colspan="8" class="loading-cell">
                <i class="fa-solid fa-spinner fa-spin mr-2"></i>
                ${t('Loading history...')}
            </td>
        </tr>
    `;

    try {
        const response = await fetch(buildHistoryUrl(page), {
            headers: {
                "X-Requested-With": "XMLHttpRequest"
            }
        });

        const data = await response.json();

        if (!response.ok || !data.success) {
            throw new Error(data.message || t("Failed to load history."));
        }

        renderHistory(data.redemptions || []);
        renderPagination(data.pagination);

    } catch (error) {
        historyInfo.textContent = t("Error loading history.");

        historyTableBody.innerHTML = `
            <tr>
                <td colspan="8" class="error-cell">
                    <i class="fa-solid fa-triangle-exclamation mr-2"></i>
                    ${escapeHtml(error.message)}
                </td>
            </tr>
        `;
    }
}

function renderHistory(redemptions) {
    if (!redemptions.length) {
        historyInfo.textContent = `0 ${t("requests found")}`;

        historyTableBody.innerHTML = `
            <tr>
                <td colspan="8" class="empty-cell">
                    <i class="fa-solid fa-gift"></i>
                    <p>${t('No prize history found.')}</p>
                </td>
            </tr>
        `;
        return;
    }

    historyTableBody.innerHTML = redemptions.map(item => {
        const imageHtml = item.prize_image
            ? `<img src="${escapeHtml(item.prize_image)}" alt="${escapeHtml(item.prize_name)}">`
            : `<i class="fa-solid fa-gift"></i>`;

        return `
            <tr>
                <td>
                    <div class="prize-cell">
                        <div class="prize-avatar">
                            ${imageHtml}
                        </div>

                        <div class="min-w-0">
                            <div class="prize-name">
                                ${escapeHtml(item.prize_name)}
                            </div>

                            <div class="prize-org">
                                ${escapeHtml(item.organization)}
                            </div>
                        </div>
                    </div>
                </td>

                <td class="muted-cell">
                    ${escapeHtml(item.branch)}
                </td>

                <td>
                    <span class="badge cost-pill">
                        <i class="fa-solid fa-coins"></i>
                        ${escapeHtml(item.cost)}
                    </span>
                </td>

                <td>
                    ${getStatusBadge(item.status, item.status_display)}
                </td>

                <td class="muted-cell">
                    ${escapeHtml(item.created)}
                </td>

                <td class="muted-cell">
                    ${escapeHtml(item.reviewed_by)}
                </td>

                <td class="muted-cell">
                    ${escapeHtml(item.reviewed_at)}
                </td>

                <td class="note-cell" title="${escapeHtml(item.note)}">
                    ${escapeHtml(item.note)}
                </td>
            </tr>
        `;
    }).join("");
}

function renderPagination(pagination) {
    if (!pagination) {
        historyInfo.textContent = `0 ${t("requests found")}`;
        paginationInfo.textContent = "";
        pageNumbers.innerHTML = "";
        prevBtn.disabled = true;
        nextBtn.disabled = true;
        return;
    }

    currentPage = pagination.current_page;
    totalPages = pagination.total_pages;

    historyInfo.textContent = `${pagination.total_items} ${t('requests found')}`;
    paginationInfo.textContent = `${t('Showing')} ${pagination.start_index}-${pagination.end_index} ${t('of')} ${pagination.total_items}`;

    prevBtn.disabled = !pagination.has_previous;
    nextBtn.disabled = !pagination.has_next;

    renderPageNumbers();
}

function renderPageNumbers() {
    pageNumbers.innerHTML = "";

    const maxButtons = window.innerWidth < 520 ? 3 : 5;

    let startPage = Math.max(1, currentPage - Math.floor(maxButtons / 2));
    let endPage = Math.min(totalPages, startPage + maxButtons - 1);

    if (endPage - startPage < maxButtons - 1) {
        startPage = Math.max(1, endPage - maxButtons + 1);
    }

    for (let page = startPage; page <= endPage; page++) {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = page;

        button.className = page === currentPage
            ? "page-number-btn active"
            : "page-number-btn";

        button.onclick = () => loadHistory(page);

        pageNumbers.appendChild(button);
    }
}

function goPrevious() {
    if (currentPage > 1) {
        loadHistory(currentPage - 1);
    }
}

function goNext() {
    if (currentPage < totalPages) {
        loadHistory(currentPage + 1);
    }
}

if (refreshBtn) {
    refreshBtn.addEventListener("click", function () {
        loadHistory(currentPage);
    });
}

if (prevBtn) {
    prevBtn.addEventListener("click", goPrevious);
}

if (nextBtn) {
    nextBtn.addEventListener("click", goNext);
}

if (statusFilter) {
    statusFilter.addEventListener("change", () => loadHistory(1));
}

if (perPageSelect) {
    perPageSelect.addEventListener("change", () => loadHistory(1));
}

window.addEventListener("resize", function () {
    renderPageNumbers();
});

document.addEventListener("DOMContentLoaded", function () {
    loadHistory(1);
});