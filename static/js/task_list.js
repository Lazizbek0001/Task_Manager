let currentPage = 1;
let totalPages = 1;
let searchTimer = null;
let loadedTasks = [];

const tasksPage = document.getElementById("tasksPage");

const tasksJsonUrl = tasksPage ? tasksPage.dataset.tasksUrl : "";
const branchesJsonUrl = tasksPage ? tasksPage.dataset.branchesUrl : "";

const taskList = document.getElementById("taskList");
const taskInfo = document.getElementById("taskInfo");
const paginationInfo = document.getElementById("paginationInfo");
const pageNumbers = document.getElementById("pageNumbers");

const searchInput = document.getElementById("searchInput");
const organizationFilter = document.getElementById("organizationFilter");
const branchFilter = document.getElementById("branchFilter");
const statusFilter = document.getElementById("statusFilter");
const priorityFilter = document.getElementById("priorityFilter");
const dueFilter = document.getElementById("dueFilter");
const perPageSelect = document.getElementById("perPageSelect");

const refreshBtn = document.getElementById("refreshBtn");
const prevBtn = document.getElementById("prevBtn");
const nextBtn = document.getElementById("nextBtn");

const taskModal = document.getElementById("taskModal");
const taskModalBackdrop = document.getElementById("taskModalBackdrop");
const closeTaskModalBtn = document.getElementById("closeTaskModalBtn");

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

function buildTasksUrl(page = 1) {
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

    if (statusFilter.value) {
        params.set("status", statusFilter.value);
    }

    if (dueFilter && dueFilter.value) {
        params.set("due", dueFilter.value);
    }

    if (priorityFilter.value) {
        params.set("priority", priorityFilter.value);
    }

    return `${tasksJsonUrl}?${params.toString()}`;
}

function getStatusClass(status) {
    if (status === "new") return "text-slate-200 bg-white/10 border-white/10";
    if (status === "in_progress") return "text-sky-200 bg-sky-400/10 border-sky-300/20";
    if (status === "review") return "text-yellow-200 bg-yellow-400/10 border-yellow-300/20";
    if (status === "completed") return "text-emerald-200 bg-emerald-400/10 border-emerald-300/20";
    if (status === "cancelled") return "text-red-200 bg-red-400/10 border-red-300/20";
    return "text-slate-200 bg-white/10 border-white/10";
}

function getPriorityClass(priority) {
    if (priority === "low") return "text-slate-200 bg-white/10 border-white/10";
    if (priority === "normal") return "text-sky-200 bg-sky-400/10 border-sky-300/20";
    if (priority === "high") return "text-yellow-200 bg-yellow-400/10 border-yellow-300/20";
    if (priority === "urgent") return "text-red-200 bg-red-400/10 border-red-300/20";
    return "text-slate-200 bg-white/10 border-white/10";
}

function getTaskStateIcon(status) {
    if (status === "completed") return "fa-circle-check text-emerald-300";
    if (status === "cancelled") return "fa-circle-xmark text-red-300";
    if (status === "review") return "fa-eye text-yellow-300";
    if (status === "in_progress") return "fa-spinner text-sky-300";
    return "fa-circle-plus text-slate-300";
}

function numberOrZero(value) {
    if (value === null || value === undefined || value === "") {
        return 0;
    }

    return value;
}

function getEndDate(task) {
    if (task.end_date && task.end_date !== "-") {
        return task.end_date;
    }

    if (task.extended_date && task.extended_date !== "-") {
        return task.extended_date;
    }

    return task.due_date || "-";
}

async function loadBranches() {
    const organizationId = organizationFilter.value;

    branchFilter.innerHTML = `<option value="">${t('All branches')}</option>`;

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

        const data = await response.json();

        if (!response.ok || data.success === false || data.status === 403) {
            throw new Error(data.message || data.data || t("Failed to load branches."));
        }

        branchFilter.innerHTML = `<option value="">${t('All branches')}</option>`;

        (data.branches || []).forEach(branch => {
            const option = document.createElement("option");
            option.value = branch.id;
            option.textContent = branch.name;
            branchFilter.appendChild(option);
        });

        branchFilter.disabled = false;

    } catch (error) {
        branchFilter.innerHTML = `<option value="">${t('Could not load branches')}</option>`;
        branchFilter.disabled = true;
    }
}

async function deleteTask(deleteUrl, taskId) {
    const confirmed = confirm(t("Delete this task permanently?"));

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
            throw new Error(data.message || t("Could not delete task."));
        }

        closeTaskModal();
        showMiniMessage(data.message, true);
        loadTasks(currentPage);

    } catch (error) {
        showMiniMessage(error.message, false);
    }
}

async function rejectReview(rejectUrl, taskId) {
    const comment = prompt(t("Why are you rejecting this review?"));

    if (comment === null) {
        return;
    }

    if (!comment.trim()) {
        showMiniMessage(t("Reject comment is required."), false);
        return;
    }

    try {
        const formData = new FormData();
        formData.append("comment", comment.trim());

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
            throw new Error(data.message || t("Could not reject review."));
        }

        closeTaskModal();
        showMiniMessage(data.message, true);
        loadTasks(currentPage);

    } catch (error) {
        showMiniMessage(error.message, false);
    }
}

const TASK_TABS = [
    { key: "all", label: t("All"), status: "", due: "" },
    { key: "new", label: t("New"), status: "new", due: "" },
    { key: "in_progress", label: t("In Progress"), status: "in_progress", due: "" },
    { key: "overdue", label: t("Overdue"), status: "", due: "overdue", tone: "danger" },
    { key: "review", label: t("Review"), status: "review", due: "", tone: "warning" },
    { key: "completed", label: t("Completed"), status: "completed", due: "", tone: "success" },
    { key: "late", label: t("Completed late"), status: "", due: "late", tone: "warning" },
    { key: "cancelled", label: t("Cancelled"), status: "cancelled", due: "" },
];

function activeTaskTab() {
    const status = statusFilter ? statusFilter.value : "";
    const due = dueFilter ? dueFilter.value : "";
    const match = TASK_TABS.find(tab => tab.status === status && tab.due === due);
    return match ? match.key : null;
}

function renderTaskTabs(counts) {
    window.renderStatusTabs(document.getElementById("taskTabs"), TASK_TABS, counts, activeTaskTab(), function (key) {
        const tab = TASK_TABS.find(item => item.key === key);
        if (statusFilter) statusFilter.value = tab.status;
        if (dueFilter) dueFilter.value = tab.due;
        loadTasks(1);
    });
}

async function loadTasks(page = 1) {
    currentPage = page;

    taskList.innerHTML = `
        <div class="glass task-state-card">
            <i class="fa-solid fa-spinner fa-spin"></i>
            <p>${t('Loading tasks...')}</p>
        </div>
    `;

    try {
        const response = await fetch(buildTasksUrl(page), {
            headers: {
                "X-Requested-With": "XMLHttpRequest"
            }
        });

        const data = await response.json();

        if (!response.ok || data.success === false) {
            throw new Error(data.message || t("Failed to load tasks."));
        }

        loadedTasks = data.tasks || [];

        renderTaskTabs(data.tab_counts || {});
        renderTasks(loadedTasks);
        renderPagination(data.pagination);

    } catch (error) {
        taskInfo.textContent = t("Error loading tasks.");

        taskList.innerHTML = `
            <div class="glass task-state-card text-red-300">
                <i class="fa-solid fa-triangle-exclamation"></i>
                <p>${escapeHtml(error.message || t("Could not load tasks."))}</p>
            </div>
        `;
    }
}

function renderTasks(tasks) {
    if (!tasks.length) {
        taskInfo.textContent = `0 ${t('tasks found')}`;

        taskList.innerHTML = `
            <div class="glass task-state-card">
                <i class="fa-solid fa-list-check"></i>
                <p>${t('No tasks found.')}</p>
            </div>
        `;
        return;
    }

    taskList.innerHTML = tasks.map(task => {
        const statusClass = getStatusClass(task.status);
        const priorityClass = getPriorityClass(task.priority);
        const stateIcon = getTaskStateIcon(task.status);
        const endDate = getEndDate(task);

        return `
            <article class="glass liquid-card task-card">
                <div class="task-card-head">
                    <div class="task-card-left">
                        <div class="task-state-icon">
                            <i class="fa-solid ${stateIcon}"></i>
                        </div>

                        <div class="min-w-0">
                            <h3 class="task-card-title">
                                ${escapeHtml(task.title)}
                            </h3>

                            <div class="task-card-badges">
                                <span class="badge ${statusClass}">
                                    ${escapeHtml(task.status_display)}
                                </span>

                                <span class="badge ${priorityClass}">
                                    ${escapeHtml(task.priority_display)}
                                </span>
                            </div>
                        </div>
                    </div>

                    <button
                        type="button"
                        onclick="openTaskModal('${escapeJsString(task.id)}')"
                        class="btn-soft shrink-0"
                    >
                        <i class="fa-solid fa-eye"></i>
                        ${t('View')}
                    </button>
                </div>

                <div class="task-card-info">
                    <div class="task-info-mini">
                        <p>${t('Organization')}</p>
                        <strong>${escapeHtml(task.organization)}</strong>
                    </div>

                    <div class="task-info-mini">
                        <p>${t('Branch')}</p>
                        <strong>${escapeHtml(task.branch)}</strong>
                    </div>

                    <div class="task-info-mini">
                        <p>${t('End date')}</p>
                        <strong>${escapeHtml(endDate)}</strong>
                    </div>

                    <div class="task-info-mini">
                        <p>${t('People')}</p>
                        <strong>${numberOrZero(task.assignees_count)}</strong>
                    </div>
                </div>
            </article>
        `;
    }).join("");
}

function openTaskModal(taskId) {
    const task = loadedTasks.find(item => String(item.id) === String(taskId));

    if (!task) {
        showMiniMessage(t("Task data not found."), false);
        return;
    }

    const statusClass = getStatusClass(task.status);
    const priorityClass = getPriorityClass(task.priority);
    const endDate = getEndDate(task);

    document.getElementById("modalTaskBadges").innerHTML = `
        <span class="badge ${statusClass}">
            ${escapeHtml(task.status_display)}
        </span>

        <span class="badge ${priorityClass}">
            ${escapeHtml(task.priority_display)}
        </span>

        <span class="badge">
            <i class="fa-solid fa-users"></i>
            ${numberOrZero(task.assignees_count)} ${t('people')}
        </span>
    `;

    document.getElementById("modalTaskTitle").textContent = task.title || "-";
    document.getElementById("modalTaskDescription").textContent = task.description || "-";

    document.getElementById("modalOrganization").textContent = task.organization || "-";
    document.getElementById("modalBranch").textContent = task.branch || "-";
    document.getElementById("modalLeader").textContent = task.task_leader || "-";
    document.getElementById("modalCreatedBy").textContent = task.created_by || "-";

    document.getElementById("modalPeopleCount").textContent = `${numberOrZero(task.assignees_count)} ${t('people')}`;
    document.getElementById("modalTotalCount").textContent = numberOrZero(task.assignees_count);
    document.getElementById("modalAcceptedCount").textContent = numberOrZero(task.accepted_count);
    document.getElementById("modalStartedCount").textContent = numberOrZero(task.started_count);
    document.getElementById("modalDoneCount").textContent = numberOrZero(task.done_count);

    document.getElementById("modalStartDate").textContent = task.start_date || "-";
    document.getElementById("modalDueDate").textContent = task.due_date || "-";
    document.getElementById("modalExtendedDate").textContent = task.extended_date || "-";
    document.getElementById("modalEndDate").textContent = endDate || "-";

    renderModalPeople(task);
    renderModalActions(task);

    taskModal.classList.remove("hidden");
    document.body.classList.add("sidebar-locked");
}

function renderModalPeople(task) {
    const peopleBox = document.getElementById("modalPeopleList");
    const assignments = task.assignments || task.assignees || [];

    if (!assignments.length) {
        peopleBox.innerHTML = `
            <div class="task-muted-text">
                ${t('Assignee names are not included in the current JSON response.')}
                ${t('Add assignments list to task_list_json to show names here.')}
            </div>
        `;
        return;
    }

    peopleBox.innerHTML = assignments.map(item => {
        const fullName = item.full_name || item.name || item.profile || item.username || "-";
        const status = item.status_display || item.status || "-";

        return `
            <div class="person-card">
                <strong>${escapeHtml(fullName)}</strong>
                <p>${escapeHtml(status)}</p>
            </div>
        `;
    }).join("");
}

function renderModalActions(task) {
    const actionsBox = document.getElementById("modalActions");

    const isCompleted = task.status === "completed";
    const isCancelled = task.status === "cancelled";
    const isReview = task.status === "review";
    const isLocked = isCompleted || isCancelled;

    let html = "";

    if (!isLocked) {
        html += `
            <a href="${escapeHtml(task.edit_url)}" class="btn-soft">
                <i class="fa-solid fa-pen"></i>
                ${t('Edit')}
            </a>

            <a href="${escapeHtml(task.assign_url)}" class="btn-soft">
                <i class="fa-solid fa-user-plus"></i>
                ${t('Assign')}
            </a>

            <form method="post" action="${escapeHtml(task.complete_url)}" onsubmit="return confirm(t('Mark this task as completed?'));">
                <input type="hidden" name="csrfmiddlewaretoken" value="${getCookie("csrftoken")}">
                <button type="submit" class="btn-soft text-emerald-200">
                    <i class="fa-solid fa-check"></i>
                    ${t('Complete')}
                </button>
            </form>

            <form method="post" action="${escapeHtml(task.cancel_url)}" onsubmit="return confirm(t('Cancel this task?'));">
                <input type="hidden" name="csrfmiddlewaretoken" value="${getCookie("csrftoken")}">
                <button type="submit" class="btn-soft text-red-200">
                    <i class="fa-solid fa-ban"></i>
                    ${t('Cancel')}
                </button>
            </form>
        `;
    }

    if (isReview && !isLocked) {
        html += `
            <button
                type="button"
                class="btn-soft text-yellow-200"
                onclick="rejectReview('${escapeJsString(task.reject_url)}', '${escapeJsString(task.id)}')"
            >
                <i class="fa-solid fa-rotate-left"></i>
                ${t('Reject')}
            </button>
        `;
    }

    html += `
        <button
            type="button"
            class="btn-soft text-red-300"
            onclick="deleteTask('${escapeJsString(task.delete_url)}', '${escapeJsString(task.id)}')"
        >
            <i class="fa-solid fa-trash"></i>
            ${t('Delete')}
        </button>
    `;

    if (isLocked) {
        html = `
            <div class="action-locked-box">
                <strong>${isCompleted ? t('Task completed') : t('Task cancelled')}</strong>
                <p>${t('Workflow actions are locked. You can only delete this task.')}</p>
            </div>
        ` + html;
    }

    actionsBox.innerHTML = html;
}

function closeTaskModal() {
    taskModal.classList.add("hidden");
    document.body.classList.remove("sidebar-locked");
}

function renderPagination(pagination) {
    if (!pagination) {
        taskInfo.textContent = `0 ${t('tasks found')}`;
        paginationInfo.textContent = "";
        pageNumbers.innerHTML = "";
        prevBtn.disabled = true;
        nextBtn.disabled = true;
        return;
    }

    currentPage = pagination.current_page;
    totalPages = pagination.total_pages;

    taskInfo.textContent = `${pagination.total_items} ${t('tasks found')}`;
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

        button.onclick = () => loadTasks(page);

        pageNumbers.appendChild(button);
    }
}

function goPrevious() {
    if (currentPage > 1) {
        loadTasks(currentPage - 1);
    }
}

function goNext() {
    if (currentPage < totalPages) {
        loadTasks(currentPage + 1);
    }
}

if (refreshBtn) {
    refreshBtn.addEventListener("click", function () {
        loadTasks(currentPage);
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
        searchTimer = setTimeout(() => loadTasks(1), 350);
    });
}

if (organizationFilter) {
    organizationFilter.addEventListener("change", async function () {
        await loadBranches();
        loadTasks(1);
    });
}

if (branchFilter) {
    branchFilter.addEventListener("change", () => loadTasks(1));
}

if (statusFilter) {
    statusFilter.addEventListener("change", () => loadTasks(1));
}

if (dueFilter) {
    dueFilter.addEventListener("change", () => loadTasks(1));
}

if (priorityFilter) {
    priorityFilter.addEventListener("change", () => loadTasks(1));
}

if (perPageSelect) {
    perPageSelect.addEventListener("change", () => loadTasks(1));
}

if (taskModalBackdrop) {
    taskModalBackdrop.addEventListener("click", closeTaskModal);
}

if (closeTaskModalBtn) {
    closeTaskModalBtn.addEventListener("click", closeTaskModal);
}

document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") {
        closeTaskModal();
    }
});

window.addEventListener("resize", function () {
    renderPageNumbers();
});

function applyStatusFromUrl(select, param = "status") {
    const status = new URLSearchParams(window.location.search).get(param);
    if (select && status && select.querySelector(`option[value="${CSS.escape(status)}"]`)) {
        select.value = status;
    }
}

document.addEventListener("DOMContentLoaded", function () {
    applyStatusFromUrl(statusFilter);
    applyStatusFromUrl(dueFilter, "due");
    loadTasks(1);
});