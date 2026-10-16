let currentPage = 1;
let totalPages = 1;
let searchTimer = null;

const branchesPage = document.getElementById("branchesPage");
const branchListJsonUrl = branchesPage ? branchesPage.dataset.branchesUrl : "";

const organizationFilter = document.getElementById("organizationFilter");
const searchInput = document.getElementById("searchInput");
const perPageSelect = document.getElementById("perPageSelect");
const refreshBtn = document.getElementById("refreshBtn");

const branchTableBody = document.getElementById("branchTableBody");
const branchInfo = document.getElementById("branchInfo");
const paginationInfo = document.getElementById("paginationInfo");
const pageNumbers = document.getElementById("pageNumbers");

const prevBtn = document.getElementById("prevBtn");
const nextBtn = document.getElementById("nextBtn");

function escapeHtml(value) {
    if (value === null || value === undefined) {
        return "";
    }

    return String(value)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}

function escapeJsString(value) {
    if (value === null || value === undefined) {
        return "";
    }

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

function closeAllBranchMenus() {
    document.querySelectorAll(".branch-action-menu.open").forEach(menu => {
        menu.classList.remove("open");
    });

    document.querySelectorAll(".branch-dots-btn[aria-expanded='true']").forEach(button => {
        button.setAttribute("aria-expanded", "false");
    });
}

function toggleBranchMenu(menuId, event) {
    event.stopPropagation();

    const menu = document.getElementById(menuId);
    const button = event.currentTarget;
    const isOpen = menu && menu.classList.contains("open");

    closeAllBranchMenus();

    if (menu && !isOpen) {
        menu.classList.add("open");
        button.setAttribute("aria-expanded", "true");
    }
}

function buildBranchListUrl(page = 1) {
    const params = new URLSearchParams();

    params.set("page", page);
    params.set("per_page", perPageSelect.value);

    if (organizationFilter.value) {
        params.set("organization_id", organizationFilter.value);
    }

    if (searchInput.value.trim()) {
        params.set("search", searchInput.value.trim());
    }

    return `${branchListJsonUrl}?${params.toString()}`;
}

async function deleteBranch(deleteUrl, branchId) {
    closeAllBranchMenus();

    const confirmed = confirm(t("Delete this branch?"));

    if (!confirmed) {
        return;
    }

    try {
        const response = await fetch(deleteUrl, {
            method: "POST",
            headers: {
                "X-CSRFToken": getCookie("csrftoken"),
                "X-Requested-With": "XMLHttpRequest"
            }
        });

        let data = {};

        try {
            data = await response.json();
        } catch (error) {
            data = {};
        }

        if (!response.ok || data.success === false) {
            throw new Error(data.message || t("Could not delete branch."));
        }

        const row = document.getElementById(`branch-row-${branchId}`);

        if (row) {
            row.remove();
        }

        showMiniMessage(data.message || t("Branch deleted successfully."), true);
        loadBranches(currentPage);

    } catch (error) {
        showMiniMessage(error.message, false);
    }
}

async function loadBranches(page = 1) {
    currentPage = page;
    closeAllBranchMenus();

    branchTableBody.innerHTML = `
        <tr>
            <td colspan="6" class="loading-cell">
                <i class="fa-solid fa-spinner fa-spin mr-2"></i>
                ${t("Loading branches...")}
            </td>
        </tr>
    `;

    try {
        const response = await fetch(buildBranchListUrl(page), {
            headers: {
                "X-Requested-With": "XMLHttpRequest"
            }
        });

        let data = {};

        try {
            data = await response.json();
        } catch (error) {
            data = {};
        }

        if (!response.ok || data.success === false) {
            throw new Error(data.message || data.data || t("Failed to load branches."));
        }

        renderBranches(data.branches || []);
        renderPagination(data.pagination);

    } catch (error) {
        branchInfo.textContent = t("Error loading branches.");

        branchTableBody.innerHTML = `
            <tr>
                <td colspan="6" class="error-cell">
                    <i class="fa-solid fa-triangle-exclamation mr-2"></i>
                    ${escapeHtml(error.message)}
                </td>
            </tr>
        `;

        paginationInfo.textContent = "";
        pageNumbers.innerHTML = "";
        prevBtn.disabled = true;
        nextBtn.disabled = true;
    }
}

function renderBranches(branches) {
    if (!branches.length) {
        branchInfo.textContent = `0 ${t("branches found")}`;

        branchTableBody.innerHTML = `
            <tr>
                <td colspan="6" class="empty-cell">
                    ${t("No branches found.")}
                </td>
            </tr>
        `;
        return;
    }

    branchTableBody.innerHTML = branches.map(branch => {
        const branchId = escapeHtml(branch.id);
        const menuId = `branch-action-menu-${branchId}`;

        const statusBadge = branch.is_active
            ? `
                <span class="status-pill active">
                    <i class="fa-solid fa-circle-check"></i>
                    ${t("Active")}
                </span>
            `
            : `
                <span class="status-pill inactive">
                    <i class="fa-solid fa-circle-xmark"></i>
                    ${t("Inactive")}
                </span>
            `;

        return `
            <tr id="branch-row-${branchId}">
                <td>
                    <div class="branch-name-cell">
                        <div class="branch-icon">
                            <i class="fa-solid fa-code-branch"></i>
                        </div>

                        <div class="min-w-0">
                            <div class="branch-name">
                                ${escapeHtml(branch.name)}
                            </div>

                            <div class="branch-id">
                                ID: ${escapeHtml(branch.id)}
                            </div>
                        </div>
                    </div>
                </td>

                <td class="branch-muted-cell">
                    ${escapeHtml(branch.organization || "-")}
                </td>

                <td class="branch-muted-cell">
                    ${escapeHtml(branch.address || "-")}
                </td>

                <td>
                    ${statusBadge}
                </td>

                <td class="created-cell">
                    ${escapeHtml(branch.created || "-")}
                </td>

                <td class="branch-actions-cell">
                    <div class="branch-action-wrap">
                        <button
                            type="button"
                            class="branch-dots-btn"
                            onclick="toggleBranchMenu('${menuId}', event)"
                            aria-label="${escapeHtml(t("Branch actions"))}"
                            aria-expanded="false"
                        >
                            <i class="fa-solid fa-ellipsis-vertical"></i>
                        </button>

                        <div class="branch-action-menu" id="${menuId}">
                            <a href="${escapeHtml(branch.edit_url)}" class="branch-action-item">
                                <i class="fa-solid fa-pen" style="color:#7dd3fc;"></i>
                                ${t("Edit branch")}
                            </a>

                            <div class="branch-action-separator"></div>

                            <button
                                type="button"
                                class="branch-action-item danger"
                                onclick="deleteBranch('${escapeJsString(branch.delete_url)}', '${escapeJsString(branch.id)}')"
                            >
                                <i class="fa-solid fa-trash" style="color:#fca5a5;"></i>
                                ${t("Delete branch")}
                            </button>
                        </div>
                    </div>
                </td>
            </tr>
        `;
    }).join("");
}

function renderPagination(pagination) {
    if (!pagination) {
        branchInfo.textContent = "";
        paginationInfo.textContent = "";
        pageNumbers.innerHTML = "";
        prevBtn.disabled = true;
        nextBtn.disabled = true;
        return;
    }

    currentPage = pagination.current_page;
    totalPages = pagination.total_pages;

    branchInfo.textContent = `${pagination.total_items} ${t("branches found")}`;
    paginationInfo.textContent = `${t("Showing")} ${pagination.start_index}-${pagination.end_index} ${t("of")} ${pagination.total_items}`;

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

        button.onclick = () => loadBranches(page);

        pageNumbers.appendChild(button);
    }
}

function goPrevious() {
    if (currentPage > 1) {
        loadBranches(currentPage - 1);
    }
}

function goNext() {
    if (currentPage < totalPages) {
        loadBranches(currentPage + 1);
    }
}

if (refreshBtn) {
    refreshBtn.addEventListener("click", function () {
        loadBranches(currentPage);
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
        searchTimer = setTimeout(() => loadBranches(1), 350);
    });
}

if (organizationFilter) {
    organizationFilter.addEventListener("change", function () {
        loadBranches(1);
    });
}

if (perPageSelect) {
    perPageSelect.addEventListener("change", function () {
        loadBranches(1);
    });
}

document.addEventListener("click", closeAllBranchMenus);

document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") {
        closeAllBranchMenus();
    }
});

window.addEventListener("resize", function () {
    renderPageNumbers();
});

document.addEventListener("DOMContentLoaded", function () {
    loadBranches(1);
});