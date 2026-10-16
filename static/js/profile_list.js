let currentPage = 1;
let totalPages = 1;
let searchTimer = null;

const profilesPage = document.getElementById("profilesPage");

const profilesJsonUrl = profilesPage ? profilesPage.dataset.profilesUrl : "";
const branchesJsonUrl = profilesPage ? profilesPage.dataset.branchesUrl : "";

const profileTableBody = document.getElementById("profileTableBody");
const profileInfo = document.getElementById("profileInfo");
const paginationInfo = document.getElementById("paginationInfo");
const pageNumbers = document.getElementById("pageNumbers");

const searchInput = document.getElementById("searchInput");
const organizationFilter = document.getElementById("organizationFilter");
const branchFilter = document.getElementById("branchFilter");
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

function closeAllActionMenus() {
    document.querySelectorAll(".action-menu.open").forEach(menu => {
        menu.classList.remove("open");
    });

    document.querySelectorAll(".action-dots-btn[aria-expanded='true']").forEach(button => {
        button.setAttribute("aria-expanded", "false");
    });
}

function toggleActionMenu(menuId, event) {
    event.stopPropagation();

    const menu = document.getElementById(menuId);
    const button = event.currentTarget;
    const isOpen = menu && menu.classList.contains("open");

    closeAllActionMenus();

    if (menu && !isOpen) {
        menu.classList.add("open");
        button.setAttribute("aria-expanded", "true");
    }
}

function buildProfilesUrl(page = 1) {
    const params = new URLSearchParams();

    params.set("page", page);
    params.set("per_page", perPageSelect.value);

    if (searchInput.value.trim()) {
        params.set("search", searchInput.value.trim());
    }

    if (organizationFilter.value) {
        params.set("organization_id", organizationFilter.value);
    }

    if (branchFilter.value) {
        params.set("branch_id", branchFilter.value);
    }

    return `${profilesJsonUrl}?${params.toString()}`;
}

async function loadBranches() {
    const organizationId = organizationFilter.value;

    branchFilter.innerHTML = `<option value="">${t("All branches")}</option>`;

    if (!organizationId) {
        branchFilter.disabled = true;
        return;
    }

    branchFilter.disabled = true;

    try {
        const response = await fetch(`${branchesJsonUrl}?organization_id=${encodeURIComponent(organizationId)}`, {
            headers: {
                "X-Requested-With": "XMLHttpRequest"
            }
        });

        if (!response.ok) {
            throw new Error(t("Failed to load branches."));
        }

        const data = await response.json();

        branchFilter.innerHTML = `<option value="">${t("All branches")}</option>`;

        (data.branches || []).forEach(branch => {
            const option = document.createElement("option");
            option.value = branch.id;
            option.textContent = branch.name;
            branchFilter.appendChild(option);
        });

        branchFilter.disabled = false;

    } catch (error) {
        branchFilter.innerHTML = `<option value="">${t("Could not load branches")}</option>`;
        branchFilter.disabled = true;
    }
}

async function deleteProfile(deleteUrl, profileId) {
    closeAllActionMenus();

    const confirmed = confirm(t("Delete this profile permanently? This will also delete the linked user account."));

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

        const data = await response.json();

        if (!response.ok || !data.success) {
            throw new Error(data.message || t("Could not delete profile."));
        }

        const row = document.getElementById(`profile-row-${profileId}`);

        if (row) {
            row.remove();
        }

        showMiniMessage(data.message, true);
        loadProfiles(currentPage);

    } catch (error) {
        showMiniMessage(error.message, false);
    }
}

async function resetProfilePassword(resetUrl) {
    closeAllActionMenus();

    const confirmed = confirm(t("Reset this user's password to 12345678?"));

    if (!confirmed) {
        return;
    }

    try {
        const response = await fetch(resetUrl, {
            method: "POST",
            headers: {
                "X-CSRFToken": getCookie("csrftoken"),
                "X-Requested-With": "XMLHttpRequest"
            }
        });

        const data = await response.json();

        if (!response.ok || !data.success) {
            throw new Error(data.message || t("Could not reset password."));
        }

        showMiniMessage(data.message, true);

    } catch (error) {
        showMiniMessage(error.message, false);
    }
}

async function loadProfiles(page = 1) {
    currentPage = page;
    closeAllActionMenus();

    profileTableBody.innerHTML = `
        <tr>
            <td colspan="7" class="loading-cell">
                <i class="fa-solid fa-spinner fa-spin mr-2"></i>
                ${t("Loading profiles...")}
            </td>
        </tr>
    `;

    try {
        const response = await fetch(buildProfilesUrl(page), {
            headers: {
                "X-Requested-With": "XMLHttpRequest"
            }
        });

        if (!response.ok) {
            throw new Error(t("Failed to load profiles."));
        }

        const data = await response.json();

        renderProfiles(data.profiles || []);
        renderPagination(data.pagination);

    } catch (error) {
        profileInfo.textContent = t("Error loading profiles.");

        profileTableBody.innerHTML = `
            <tr>
                <td colspan="7" class="error-cell">
                    <i class="fa-solid fa-triangle-exclamation mr-2"></i>
                    Could not load profiles.
                </td>
            </tr>
        `;
    }
}

function renderProfiles(profiles) {
    if (!profiles.length) {
        profileInfo.textContent = `0 ${t("profiles found")}`;

        profileTableBody.innerHTML = `
            <tr>
                <td colspan="7" class="empty-cell">
                    ${t("No profiles found.")}
                </td>
            </tr>
        `;
        return;
    }

    profileTableBody.innerHTML = profiles.map(profile => {
        const profileId = escapeHtml(profile.id);
        const menuId = `profile-action-menu-${profileId}`;

        const photoHtml = profile.photo ? `
            <img
                src="${escapeHtml(profile.photo)}"
                alt="${escapeHtml(profile.full_name || profile.username || t("Profile"))}"
            >
        ` : `
            <i class="fa-solid fa-user text-slate-300"></i>
        `;

        return `
            <tr id="profile-row-${profileId}">
                <td>
                    <div class="profile-user-cell">
                        <div class="profile-avatar">
                            ${photoHtml}
                        </div>

                        <div class="min-w-0">
                            <div class="profile-user-name">
                                ${escapeHtml(profile.full_name || profile.username || "-")}
                            </div>

                            <div class="profile-username">
                                @${escapeHtml(profile.username || "-")}
                            </div>
                        </div>
                    </div>
                </td>

                <td class="profile-muted-cell">
                    ${escapeHtml(profile.organization || "-")}
                </td>

                <td class="profile-muted-cell">
                    ${escapeHtml(profile.branch || "-")}
                </td>

                <td>
                    <span class="role-pill">
                        <i class="fa-solid fa-user-shield"></i>
                        ${escapeHtml(profile.role_display || profile.role || "-")}
                    </span>
                </td>

                <td class="profile-muted-cell">
                    ${escapeHtml(profile.phone || "-")}
                </td>

                <td class="profile-muted-cell">
                    ${escapeHtml(profile.pin || "-")}
                </td>

                <td class="profile-actions-cell">
                    <div class="action-menu-wrap">
                        <button
                            type="button"
                            class="action-dots-btn"
                            onclick="toggleActionMenu('${menuId}', event)"
                            aria-label="${escapeHtml(t("Profile actions"))}"
                            aria-expanded="false"
                        >
                            <i class="fa-solid fa-ellipsis-vertical"></i>
                        </button>

                        <div class="action-menu" id="${menuId}">
                            <a href="${escapeHtml(profile.edit_url)}" class="action-menu-item">
                                <i class="fa-solid fa-pen" style="color:#7dd3fc;"></i>
                                ${t("Edit profile")}
                            </a>

                            <button
                                type="button"
                                class="action-menu-item"
                                onclick="resetProfilePassword('${escapeJsString(profile.reset_password_url)}')"
                            >
                                <i class="fa-solid fa-key" style="color:#fde68a;"></i>
                                ${t("Reset password")}
                            </button>

                            <div class="action-menu-separator"></div>

                            <button
                                type="button"
                                class="action-menu-item danger"
                                onclick="deleteProfile('${escapeJsString(profile.delete_url)}', '${escapeJsString(profile.id)}')"
                            >
                                <i class="fa-solid fa-trash" style="color:#fca5a5;"></i>
                                ${t("Delete profile")}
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
        profileInfo.textContent = t("Pagination data missing.");
        paginationInfo.textContent = "";
        pageNumbers.innerHTML = "";
        prevBtn.disabled = true;
        nextBtn.disabled = true;
        return;
    }

    currentPage = pagination.current_page;
    totalPages = pagination.total_pages;

    profileInfo.textContent = `${pagination.total_items} ${t("profiles found")}`;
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

        button.onclick = () => loadProfiles(page);

        pageNumbers.appendChild(button);
    }
}

function goPrevious() {
    if (currentPage > 1) {
        loadProfiles(currentPage - 1);
    }
}

function goNext() {
    if (currentPage < totalPages) {
        loadProfiles(currentPage + 1);
    }
}

if (refreshBtn) {
    refreshBtn.addEventListener("click", function () {
        loadProfiles(currentPage);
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
        searchTimer = setTimeout(() => loadProfiles(1), 350);
    });
}

if (organizationFilter) {
    organizationFilter.addEventListener("change", async function () {
        await loadBranches();
        loadProfiles(1);
    });
}

if (branchFilter) {
    branchFilter.addEventListener("change", () => loadProfiles(1));
}

if (perPageSelect) {
    perPageSelect.addEventListener("change", () => loadProfiles(1));
}

document.addEventListener("click", closeAllActionMenus);

document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") {
        closeAllActionMenus();
    }
});

window.addEventListener("resize", function () {
    renderPageNumbers();
});

document.addEventListener("DOMContentLoaded", function () {
    loadProfiles(1);
});