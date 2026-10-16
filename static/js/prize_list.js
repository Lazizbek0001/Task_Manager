let currentPage = 1;
let totalPages = 1;
let searchTimer = null;

const prizesPage = document.getElementById("prizesPage");
const prizeListJsonUrl = prizesPage ? prizesPage.dataset.prizesUrl : "";

const prizeGrid = document.getElementById("prizeGrid");
const prizeInfo = document.getElementById("prizeInfo");
const paginationInfo = document.getElementById("paginationInfo");
const pageNumbers = document.getElementById("pageNumbers");
const walletBalance = document.getElementById("walletBalance");

const searchInput = document.getElementById("searchInput");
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

function buildPrizesUrl(page = 1) {
    const params = new URLSearchParams();

    params.set("page", page);
    params.set("per_page", perPageSelect.value);

    if (searchInput.value.trim()) {
        params.set("search", searchInput.value.trim());
    }

    if (statusFilter.value) {
        params.set("status", statusFilter.value);
    }

    return `${prizeListJsonUrl}?${params.toString()}`;
}

async function loadPrizes(page = 1) {
    currentPage = page;

    prizeGrid.innerHTML = `
        <div class="glass prize-state-card">
            <i class="fa-solid fa-spinner fa-spin"></i>
            <p>${t('Loading prizes...')}</p>
        </div>
    `;

    try {
        const response = await fetch(buildPrizesUrl(page), {
            headers: {
                "X-Requested-With": "XMLHttpRequest"
            }
        });

        const data = await response.json();

        if (!response.ok || data.success === false) {
            throw new Error(data.message || t("Failed to load prizes"));
        }

        if (walletBalance && data.wallet) {
            walletBalance.textContent = data.wallet.balance;
        }

        renderPrizes(data.prizes || [], data.can_manage);
        renderPagination(data.pagination);

    } catch (error) {
        prizeInfo.textContent = t("Error loading prizes.");

        prizeGrid.innerHTML = `
            <div class="glass prize-state-card text-red-300">
                <i class="fa-solid fa-triangle-exclamation"></i>
                <p>${escapeHtml(error.message || t("Could not load prizes."))}</p>
            </div>
        `;
    }
}

function getUnavailableMessage(prize, canManage) {
    if (Number(prize.stock || 0) <= 0) {
        return {
            icon: "fa-box-open",
            text: t("Out of stock"),
            className: "text-red-200 bg-red-400/10 border-red-300/20"
        };
    }

    if (!prize.is_active) {
        return {
            icon: "fa-lock",
            text: t("Prize is inactive"),
            className: "text-slate-300 bg-white/10 border-white/10"
        };
    }

    if (prize.not_enough_coins) {
        return {
            icon: "fa-coins",
            text: t("Not enough coins"),
            className: "text-yellow-200 bg-yellow-400/10 border-yellow-300/20"
        };
    }

    if (canManage) {
        return {
            icon: "fa-user-shield",
            text: t("Buying unavailable for this account"),
            className: "text-slate-300 bg-white/10 border-white/10"
        };
    }

    return {
        icon: "fa-ban",
        text: t("Not available"),
        className: "text-red-200 bg-red-400/10 border-red-300/20"
    };
}

function renderPrizes(prizes, canManage) {
    if (!prizes.length) {
        prizeInfo.textContent = `0 ${t("prizes found")}`;

        prizeGrid.innerHTML = `
            <div class="glass prize-state-card">
                <i class="fa-solid fa-gift"></i>
                <p>${t('No prizes found.')}</p>
            </div>
        `;
        return;
    }

    prizeGrid.innerHTML = prizes.map(prize => {
        const imageHtml = prize.image
            ? `
                <img
                    src="${escapeHtml(prize.image)}"
                    alt="${escapeHtml(prize.name)}"
                >
            `
            : `
                <div class="prize-no-image">
                    <i class="fa-solid fa-gift"></i>
                    <p>${t('No image')}</p>
                </div>
            `;

        const activeBadge = prize.is_active
            ? `
                <span class="badge text-emerald-200 bg-emerald-400/10">
                    <i class="fa-solid fa-circle-check"></i>
                    ${t('Active')}
                </span>
            `
            : `
                <span class="badge text-red-200 bg-red-400/10">
                    <i class="fa-solid fa-circle-xmark"></i>
                    ${t('Inactive')}
                </span>
            `;

        const stockBadge = Number(prize.stock || 0) > 0
            ? `<span class="badge">${t('Stock')}: ${escapeHtml(prize.stock)}</span>`
            : `<span class="badge text-red-200 bg-red-400/10">${t('Out of stock')}</span>`;

        const manageActions = canManage ? `
            <div class="manage-actions">
                <a href="${escapeHtml(prize.edit_url)}" class="btn-soft">
                    <i class="fa-solid fa-pen"></i>
                    ${t('Edit')}
                </a>

                <form method="post" action="${escapeHtml(prize.delete_url)}" onsubmit="return confirm('${escapeHtml(t('Delete this prize?'))}');">
                    <input type="hidden" name="csrfmiddlewaretoken" value="${getCookie("csrftoken")}">
                    <button type="submit" class="btn-soft text-red-200">
                        <i class="fa-solid fa-trash"></i>
                        ${t('Delete')}
                    </button>
                </form>
            </div>
        ` : "";

        let buyAction = "";

        if (prize.can_redeem) {
            buyAction = `
                <div class="buy-action">
                    <form method="post" action="${escapeHtml(prize.redeem_url)}" onsubmit="return confirm('${escapeHtml(t('Buy this prize for'))} ${escapeHtml(prize.cost)} ${escapeHtml(t('coins?'))}');">
                        <input type="hidden" name="csrfmiddlewaretoken" value="${getCookie("csrftoken")}">
                        <button type="submit" class="btn-liquid">
                            <i class="fa-solid fa-cart-shopping"></i>
                            ${t('Buy Prize')}
                        </button>
                    </form>
                </div>
            `;
        } else {
            const unavailable = getUnavailableMessage(prize, canManage);

            buyAction = `
                <div class="unavailable-box ${unavailable.className}">
                    <div class="unavailable-box-icon">
                        <i class="fa-solid ${unavailable.icon}"></i>
                    </div>

                    <div>
                        <strong>${escapeHtml(unavailable.text)}</strong>
                        <p>
                            ${canManage ? t("You can still edit or delete this prize.") : t("Check stock, active status, or your coin balance.")}
                        </p>
                    </div>
                </div>
            `;
        }

        return `
            <article class="glass liquid-card prize-card">
                <div class="prize-image-box">
                    ${imageHtml}
                </div>

                <div class="prize-body">
                    <div class="prize-card-head">
                        <div class="min-w-0">
                            <h2 class="prize-name">
                                ${escapeHtml(prize.name)}
                            </h2>

                            <p class="prize-branch">
                                ${escapeHtml(prize.branch)}
                            </p>

                            <p class="prize-organization">
                                ${escapeHtml(prize.organization)}
                            </p>
                        </div>

                        <span class="badge prize-cost">
                            <i class="fa-solid fa-coins"></i>
                            ${escapeHtml(prize.cost)}
                        </span>
                    </div>

                    <p class="prize-description">
                        ${escapeHtml(prize.description)}
                    </p>

                    <div class="prize-badges">
                        ${activeBadge}
                        ${stockBadge}
                    </div>

                    <div class="prize-actions">
                        ${manageActions}
                        ${buyAction}
                    </div>
                </div>
            </article>
        `;
    }).join("");
}

function renderPagination(pagination) {
    if (!pagination) {
        prizeInfo.textContent = `0 ${t("prizes found")}`;
        paginationInfo.textContent = "";
        pageNumbers.innerHTML = "";
        prevBtn.disabled = true;
        nextBtn.disabled = true;
        return;
    }

    currentPage = pagination.current_page;
    totalPages = pagination.total_pages;

    prizeInfo.textContent = `${pagination.total_items} ${t('prizes found')}`;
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

        button.onclick = () => loadPrizes(page);

        pageNumbers.appendChild(button);
    }
}

function goPrevious() {
    if (currentPage > 1) {
        loadPrizes(currentPage - 1);
    }
}

function goNext() {
    if (currentPage < totalPages) {
        loadPrizes(currentPage + 1);
    }
}

if (refreshBtn) {
    refreshBtn.addEventListener("click", function () {
        loadPrizes(currentPage);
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
        searchTimer = setTimeout(() => loadPrizes(1), 350);
    });
}

if (statusFilter) {
    statusFilter.addEventListener("change", () => loadPrizes(1));
}

if (perPageSelect) {
    perPageSelect.addEventListener("change", () => loadPrizes(1));
}

window.addEventListener("resize", function () {
    renderPageNumbers();
});

document.addEventListener("DOMContentLoaded", function () {
    loadPrizes(1);
});