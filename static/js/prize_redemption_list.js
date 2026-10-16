let currentPage = 1;
let totalPages = 1;
let searchTimer = null;
let redemptionCache = {};

const redemptionsPage = document.getElementById("redemptionsPage");
const redemptionListJsonUrl = redemptionsPage ? redemptionsPage.dataset.redemptionsUrl : "";

const redemptionTableBody = document.getElementById("redemptionTableBody");
const redemptionInfo = document.getElementById("redemptionInfo");
const paginationInfo = document.getElementById("paginationInfo");
const pageNumbers = document.getElementById("pageNumbers");

const searchInput = document.getElementById("searchInput");
const statusFilter = document.getElementById("statusFilter");
const perPageSelect = document.getElementById("perPageSelect");
const refreshBtn = document.getElementById("refreshBtn");

const prevBtn = document.getElementById("prevBtn");
const nextBtn = document.getElementById("nextBtn");

const detailModal = document.getElementById("detailModal");
const detailModalBackdrop = document.getElementById("detailModalBackdrop");
const closeDetailModalBtn = document.getElementById("closeDetailModalBtn");
const modalTitle = document.getElementById("modalTitle");
const modalContent = document.getElementById("modalContent");

function escapeHtml(value) {
    if (value === null || value === undefined) return "";

    return String(value)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}

function escapeJsString(value) {
    if (value === null || value === undefined) return "";

    return String(value)
        .replaceAll("\\", "\\\\")
        .replaceAll("'", "\\'")
        .replaceAll('"', '\\"')
        .replaceAll("\n", "\\n")
        .replaceAll("\r", "\\r");
}

function getCookie(name) {
    const cookies = document.cookie ? document.cookie.split(";") : [];

    for (let cookie of cookies) {
        cookie = cookie.trim();

        if (cookie.startsWith(name + "=")) {
            return decodeURIComponent(cookie.substring(name.length + 1));
        }
    }

    return "";
}

function showMiniMessage(message, success = true) {
    const box = document.createElement("div");

    box.className = success
        ? "glass rounded-3xl px-5 py-4 text-emerald-200 mb-4"
        : "glass rounded-3xl px-5 py-4 text-red-300 mb-4";

    box.innerHTML = `
        <i class="fa-solid ${success ? "fa-check" : "fa-triangle-exclamation"} mr-2"></i>
        ${escapeHtml(message)}
    `;

    const main = document.querySelector("main");

    if (main) {
        main.prepend(box);
    }

    setTimeout(() => {
        box.remove();
    }, 3500);
}

function closeAllRedemptionMenus() {
    document.querySelectorAll(".redemption-action-menu.open").forEach(menu => {
        menu.classList.remove("open");
    });

    document.querySelectorAll(".redemption-dots-btn[aria-expanded='true']").forEach(button => {
        button.setAttribute("aria-expanded", "false");
    });
}

function toggleRedemptionMenu(menuId, event) {
    event.stopPropagation();

    const menu = document.getElementById(menuId);
    const button = event.currentTarget;
    const isOpen = menu && menu.classList.contains("open");

    closeAllRedemptionMenus();

    if (menu && !isOpen) {
        menu.classList.add("open");
        button.setAttribute("aria-expanded", "true");
    }
}

function buildRedemptionUrl(page = 1) {
    const params = new URLSearchParams();

    params.set("page", page);
    params.set("per_page", perPageSelect.value);

    if (searchInput.value.trim()) {
        params.set("search", searchInput.value.trim());
    }

    if (statusFilter.value) {
        params.set("status", statusFilter.value);
    }

    return `${redemptionListJsonUrl}?${params.toString()}`;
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

    return `
        <span class="status-pill default">
            ${escapeHtml(statusDisplay)}
        </span>
    `;
}

async function loadRedemptions(page = 1) {
    currentPage = page;
    closeAllRedemptionMenus();

    redemptionTableBody.innerHTML = `
        <tr>
            <td colspan="8" class="loading-cell">
                <i class="fa-solid fa-spinner fa-spin mr-2"></i>
                ${t('Loading redemptions...')}
            </td>
        </tr>
    `;

    try {
        const response = await fetch(buildRedemptionUrl(page), {
            headers: {
                "X-Requested-With": "XMLHttpRequest"
            }
        });

        const data = await response.json();

        if (!response.ok || !data.success) {
            throw new Error(data.message || t("Failed to load redemptions."));
        }

        redemptionCache = {};

        (data.redemptions || []).forEach(item => {
            redemptionCache[String(item.id)] = item;
        });

        renderRedemptions(data.redemptions || []);
        renderPagination(data.pagination);

    } catch (error) {
        redemptionInfo.textContent = t("Error loading redemptions.");

        redemptionTableBody.innerHTML = `
            <tr>
                <td colspan="8" class="error-cell">
                    <i class="fa-solid fa-triangle-exclamation mr-2"></i>
                    ${escapeHtml(error.message)}
                </td>
            </tr>
        `;
    }
}

function renderRedemptions(redemptions) {
    if (!redemptions.length) {
        redemptionInfo.textContent = `0 ${t("redemptions found")}`;

        redemptionTableBody.innerHTML = `
            <tr>
                <td colspan="8" class="empty-cell">
                    ${t('No redemptions found.')}
                </td>
            </tr>
        `;
        return;
    }

    redemptionTableBody.innerHTML = redemptions.map(item => {
        const rowId = escapeHtml(item.id);
        const menuId = `redemption-action-menu-${rowId}`;

        const userPhoto = item.profile_photo
            ? `<img src="${escapeHtml(item.profile_photo)}" alt="">`
            : `<i class="fa-solid fa-user"></i>`;

        const prizeImage = item.prize_image
            ? `<img src="${escapeHtml(item.prize_image)}" alt="">`
            : `<i class="fa-solid fa-gift"></i>`;

        const approveButton = item.status === "pending" ? `
            <button
                type="button"
                class="redemption-action-item approve"
                onclick="approveRedemption('${escapeJsString(item.approve_url)}', '${escapeJsString(item.id)}')"
            >
                <i class="fa-solid fa-check" style="color:#86efac;"></i>
                ${t('Approve request')}
            </button>
        ` : "";

        const rejectButton = item.status === "pending" ? `
            <button
                type="button"
                class="redemption-action-item reject"
                onclick="rejectRedemption('${escapeJsString(item.reject_url)}', '${escapeJsString(item.id)}')"
            >
                <i class="fa-solid fa-xmark" style="color:#fca5a5;"></i>
                ${t('Reject request')}
            </button>
        ` : "";

        return `
            <tr id="redemption-row-${rowId}">
                <td>
                    <div class="entity-cell">
                        <div class="entity-avatar">
                            ${userPhoto}
                        </div>

                        <div class="min-w-0">
                            <div class="entity-title">
                                ${escapeHtml(item.profile_full_name)}
                            </div>
                            <div class="entity-subtitle">
                                @${escapeHtml(item.profile_username)}
                            </div>
                            <div class="entity-meta">
                                ${t('PIN')}: ${escapeHtml(item.profile_pin)}
                            </div>
                        </div>
                    </div>
                </td>

                <td>
                    <div class="entity-cell">
                        <div class="entity-avatar">
                            ${prizeImage}
                        </div>

                        <div class="min-w-0">
                            <div class="entity-title">
                                ${escapeHtml(item.prize_name)}
                            </div>
                            <div class="entity-subtitle">
                                ${escapeHtml(item.prize_organization)}
                            </div>
                        </div>
                    </div>
                </td>

                <td class="muted-cell">
                    ${escapeHtml(item.prize_branch)}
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

                <td class="reviewed-cell">
                    <div>${escapeHtml(item.reviewed_by)}</div>
                    <small>${escapeHtml(item.reviewed_at)}</small>
                </td>

                <td class="redemption-actions-cell">
                    <div class="redemption-action-wrap">
                        <button
                            type="button"
                            class="redemption-dots-btn"
                            onclick="toggleRedemptionMenu('${menuId}', event)"
                            aria-label="${escapeHtml(t('Redemption actions'))}"
                            aria-expanded="false"
                        >
                            <i class="fa-solid fa-ellipsis-vertical"></i>
                        </button>

                        <div class="redemption-action-menu" id="${menuId}">
                            <button
                                type="button"
                                class="redemption-action-item"
                                onclick="openDetailModal('${escapeJsString(item.id)}')"
                            >
                                <i class="fa-solid fa-eye" style="color:#7dd3fc;"></i>
                                ${t('View details')}
                            </button>

                            ${
                                approveButton || rejectButton
                                    ? `<div class="redemption-action-separator"></div>${approveButton}${rejectButton}`
                                    : ""
                            }
                        </div>
                    </div>
                </td>
            </tr>
        `;
    }).join("");
}

function openDetailModal(redemptionId) {
    closeAllRedemptionMenus();

    const item = redemptionCache[String(redemptionId)];

    if (!item) {
        showMiniMessage(t("Redemption detail not found."), false);
        return;
    }

    modalTitle.textContent = `${t('Request')} #${item.id} — ${item.prize_name}`;

    const userPhoto = item.profile_photo
        ? `<img src="${escapeHtml(item.profile_photo)}" alt="">`
        : `<i class="fa-solid fa-user text-slate-300 text-4xl"></i>`;

    const prizeImage = item.prize_image
        ? `<img src="${escapeHtml(item.prize_image)}" alt="">`
        : `<i class="fa-solid fa-gift text-slate-300 text-5xl"></i>`;

    modalContent.innerHTML = `
        <div class="detail-grid">
            <div class="glass detail-card">
                <h3>${t('User detail')}</h3>

                <div class="detail-profile-head">
                    <div class="detail-avatar">
                        ${userPhoto}
                    </div>

                    <div class="min-w-0">
                        <p class="detail-name">${escapeHtml(item.profile_full_name)}</p>
                        <p class="detail-muted">@${escapeHtml(item.profile_username)}</p>
                        <p class="detail-small">${escapeHtml(item.profile_role)}</p>
                    </div>
                </div>

                <div class="detail-info-grid">
                    <div class="detail-info-box">
                        <p>${t('Phone')}</p>
                        <strong>${escapeHtml(item.profile_phone)}</strong>
                    </div>

                    <div class="detail-info-box">
                        <p>${t('PIN')}</p>
                        <strong>${escapeHtml(item.profile_pin)}</strong>
                    </div>

                    <div class="detail-info-box">
                        <p>${t('Organization')}</p>
                        <strong>${escapeHtml(item.profile_organization)}</strong>
                    </div>

                    <div class="detail-info-box">
                        <p>${t('Branch')}</p>
                        <strong>${escapeHtml(item.profile_branch)}</strong>
                    </div>
                </div>
            </div>

            <div class="glass detail-card">
                <h3>${t('Prize detail')}</h3>

                <div class="detail-prize-image">
                    ${prizeImage}
                </div>

                <div class="detail-stack">
                    <div class="detail-info-box">
                        <p>${t('Prize')}</p>
                        <strong>${escapeHtml(item.prize_name)}</strong>
                    </div>

                    <div class="detail-info-box">
                        <p>${t('Description')}</p>
                        <span>${escapeHtml(item.prize_description)}</span>
                    </div>

                    <div class="detail-info-grid">
                        <div class="detail-info-box">
                            <p>${t('Organization')}</p>
                            <strong>${escapeHtml(item.prize_organization)}</strong>
                        </div>

                        <div class="detail-info-box">
                            <p>${t('Branch')}</p>
                            <strong>${escapeHtml(item.prize_branch)}</strong>
                        </div>
                    </div>
                </div>
            </div>
        </div>

        <div class="glass detail-redemption-card">
            <h3>${t('Redemption detail')}</h3>

            <div class="detail-redemption-grid">
                <div class="detail-info-box">
                    <p>${t('Cost')}</p>
                    <strong>${escapeHtml(item.cost)} ${t('coins')}</strong>
                </div>

                <div class="detail-info-box">
                    <p>${t('Status')}</p>
                    <div style="margin-top:.35rem;">${getStatusBadge(item.status, item.status_display)}</div>
                </div>

                <div class="detail-info-box">
                    <p>${t('Requested')}</p>
                    <strong>${escapeHtml(item.created)}</strong>
                </div>

                <div class="detail-info-box">
                    <p>${t('Reviewed by')}</p>
                    <strong>${escapeHtml(item.reviewed_by)}</strong>
                </div>

                <div class="detail-info-box">
                    <p>${t('Reviewed at')}</p>
                    <strong>${escapeHtml(item.reviewed_at)}</strong>
                </div>

                <div class="detail-info-box">
                    <p>${t('Note')}</p>
                    <strong>${escapeHtml(item.note)}</strong>
                </div>
            </div>
        </div>
    `;

    detailModal.classList.remove("hidden");
    document.body.classList.add("sidebar-locked");
}

function closeDetailModal() {
    detailModal.classList.add("hidden");
    document.body.classList.remove("sidebar-locked");
}

async function approveRedemption(approveUrl, redemptionId) {
    closeAllRedemptionMenus();

    const note = prompt(t("Approval note optional:"));

    if (note === null) {
        return;
    }

    try {
        const formData = new FormData();
        formData.append("note", note.trim());

        const response = await fetch(approveUrl, {
            method: "POST",
            headers: {
                "X-CSRFToken": getCookie("csrftoken"),
                "X-Requested-With": "XMLHttpRequest"
            },
            body: formData
        });

        const data = await response.json();

        if (!response.ok || !data.success) {
            throw new Error(data.message || t("Could not approve request."));
        }

        showMiniMessage(data.message, true);
        loadRedemptions(currentPage);

    } catch (error) {
        showMiniMessage(error.message, false);
    }
}

async function rejectRedemption(rejectUrl, redemptionId) {
    closeAllRedemptionMenus();

    const note = prompt(t("Why are you rejecting this prize request?"));

    if (note === null) {
        return;
    }

    if (!note.trim()) {
        showMiniMessage(t("Reject note is required."), false);
        return;
    }

    try {
        const formData = new FormData();
        formData.append("note", note.trim());

        const response = await fetch(rejectUrl, {
            method: "POST",
            headers: {
                "X-CSRFToken": getCookie("csrftoken"),
                "X-Requested-With": "XMLHttpRequest"
            },
            body: formData
        });

        const data = await response.json();

        if (!response.ok || !data.success) {
            throw new Error(data.message || t("Could not reject request."));
        }

        showMiniMessage(data.message, true);
        loadRedemptions(currentPage);

    } catch (error) {
        showMiniMessage(error.message, false);
    }
}

function renderPagination(pagination) {
    if (!pagination) {
        redemptionInfo.textContent = `0 ${t("redemptions found")}`;
        paginationInfo.textContent = "";
        pageNumbers.innerHTML = "";
        prevBtn.disabled = true;
        nextBtn.disabled = true;
        return;
    }

    currentPage = pagination.current_page;
    totalPages = pagination.total_pages;

    redemptionInfo.textContent = `${pagination.total_items} ${t('redemptions found')}`;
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

        button.onclick = () => loadRedemptions(page);

        pageNumbers.appendChild(button);
    }
}

function goPrevious() {
    if (currentPage > 1) {
        loadRedemptions(currentPage - 1);
    }
}

function goNext() {
    if (currentPage < totalPages) {
        loadRedemptions(currentPage + 1);
    }
}

if (refreshBtn) {
    refreshBtn.addEventListener("click", function () {
        loadRedemptions(currentPage);
    });
}

if (prevBtn) {
    prevBtn.addEventListener("click", goPrevious);
}

if (nextBtn) {
    nextBtn.addEventListener("click", goNext);
}

if (searchInput) {
    searchInput.addEventListener("input", function () {
        clearTimeout(searchTimer);
        searchTimer = setTimeout(() => loadRedemptions(1), 350);
    });
}

if (statusFilter) {
    statusFilter.addEventListener("change", () => loadRedemptions(1));
}

if (perPageSelect) {
    perPageSelect.addEventListener("change", () => loadRedemptions(1));
}

if (detailModalBackdrop) {
    detailModalBackdrop.addEventListener("click", closeDetailModal);
}

if (closeDetailModalBtn) {
    closeDetailModalBtn.addEventListener("click", closeDetailModal);
}

document.addEventListener("click", closeAllRedemptionMenus);

document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") {
        closeAllRedemptionMenus();
        closeDetailModal();
    }
});

window.addEventListener("resize", function () {
    renderPageNumbers();
});

document.addEventListener("DOMContentLoaded", function () {
    loadRedemptions(1);
});