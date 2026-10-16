let assignmentCurrentPage = 1;
let assignmentTotalPages = 1;
let assignmentSearchTimer = null;

let leadingCurrentPage = 1;
let leadingTotalPages = 1;
let leadingSearchTimer = null;

const userTasksPage = document.getElementById("userTasksPage");

const assignmentJsonUrl = userTasksPage ? userTasksPage.dataset.assignmentsUrl : "";
const leadingJsonUrl = userTasksPage ? userTasksPage.dataset.leadingUrl : "";

const assignmentList = document.getElementById("assignmentList");
const assignmentInfo = document.getElementById("assignmentInfo");
const assignmentPaginationInfo = document.getElementById("assignmentPaginationInfo");
const assignmentPageNumbers = document.getElementById("assignmentPageNumbers");
const assignmentPrevBtn = document.getElementById("assignmentPrevBtn");
const assignmentNextBtn = document.getElementById("assignmentNextBtn");

const assignmentSearchInput = document.getElementById("assignmentSearchInput");
const assignmentStatusFilter = document.getElementById("assignmentStatusFilter");
const assignmentDueFilter = document.getElementById("assignmentDueFilter");
const assignmentPerPageSelect = document.getElementById("assignmentPerPageSelect");

const leadingList = document.getElementById("leadingList");
const leadingInfo = document.getElementById("leadingInfo");
const leadingPaginationInfo = document.getElementById("leadingPaginationInfo");
const leadingPageNumbers = document.getElementById("leadingPageNumbers");
const leadingPrevBtn = document.getElementById("leadingPrevBtn");
const leadingNextBtn = document.getElementById("leadingNextBtn");

const leadingSearchInput = document.getElementById("leadingSearchInput");
const leadingStatusFilter = document.getElementById("leadingStatusFilter");
const leadingPerPageSelect = document.getElementById("leadingPerPageSelect");

const refreshAllBtn = document.getElementById("refreshAllBtn");

function escapeHtml(value) {
    if (value === null || value === undefined) return "";

    return String(value)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}

function getStatusBadge(status, display) {
    let className = "default";
    let icon = "fa-circle";

    if (status === "accepted") {
        className = "accepted";
        icon = "fa-circle-check";
    } else if (status === "in_progress") {
        className = "in-progress";
        icon = "fa-spinner";
    } else if (status === "review") {
        className = "review";
        icon = "fa-eye";
    } else if (status === "done" || status === "completed") {
        className = "done";
        icon = "fa-circle-check";
    } else if (status === "cancelled") {
        className = "cancelled";
        icon = "fa-circle-xmark";
    }

    return `
        <span class="status-pill ${className}">
            <i class="fa-solid ${icon}"></i>
            ${escapeHtml(display)}
        </span>
    `;
}

function buildAssignmentUrl(page = 1) {
    const params = new URLSearchParams();

    params.set("page", page);
    params.set("per_page", assignmentPerPageSelect.value);

    if (assignmentSearchInput.value.trim()) {
        params.set("search", assignmentSearchInput.value.trim());
    }

    if (assignmentStatusFilter.value) {
        params.set("status", assignmentStatusFilter.value);
    }

    if (assignmentDueFilter && assignmentDueFilter.value) {
        params.set("due", assignmentDueFilter.value);
    }

    return `${assignmentJsonUrl}?${params.toString()}`;
}

function buildLeadingUrl(page = 1) {
    const params = new URLSearchParams();

    params.set("page", page);
    params.set("per_page", leadingPerPageSelect.value);

    if (leadingSearchInput.value.trim()) {
        params.set("search", leadingSearchInput.value.trim());
    }

    if (leadingStatusFilter.value) {
        params.set("status", leadingStatusFilter.value);
    }

    return `${leadingJsonUrl}?${params.toString()}`;
}

const ASSIGNMENT_TABS = [
    { key: "all", label: t("All"), status: "", due: "" },
    { key: "assigned", label: t("New"), status: "assigned", due: "" },
    { key: "accepted", label: t("Accepted"), status: "accepted", due: "" },
    { key: "in_progress", label: t("In Progress"), status: "in_progress", due: "" },
    { key: "overdue", label: t("Overdue"), status: "", due: "overdue", tone: "danger" },
    { key: "done", label: t("Done"), status: "done", due: "", tone: "success" },
    { key: "late", label: t("Completed late"), status: "", due: "late", tone: "warning" },
];

function activeAssignmentTab() {
    const status = assignmentStatusFilter ? assignmentStatusFilter.value : "";
    const due = assignmentDueFilter ? assignmentDueFilter.value : "";
    const match = ASSIGNMENT_TABS.find(tab => tab.status === status && tab.due === due);
    return match ? match.key : null;
}

function renderAssignmentTabs(counts) {
    window.renderStatusTabs(document.getElementById("assignmentTabs"), ASSIGNMENT_TABS, counts, activeAssignmentTab(), function (key) {
        const tab = ASSIGNMENT_TABS.find(item => item.key === key);
        if (assignmentStatusFilter) assignmentStatusFilter.value = tab.status;
        if (assignmentDueFilter) assignmentDueFilter.value = tab.due;
        loadAssignments(1);
    });
}

async function loadAssignments(page = 1) {
    assignmentCurrentPage = page;

    assignmentList.innerHTML = `
        <div class="task-state-card">
            <i class="fa-solid fa-spinner fa-spin"></i>
            <p>${t("Loading assigned tasks...")}</p>
        </div>
    `;

    try {
        const response = await fetch(buildAssignmentUrl(page), {
            headers: {
                "X-Requested-With": "XMLHttpRequest"
            }
        });

        const data = await response.json();

        if (!response.ok || !data.success) {
            throw new Error(data.message || t("Could not load assigned tasks."));
        }

        renderAssignmentTabs(data.tab_counts || {});
        renderAssignments(data.assignments || []);
        renderAssignmentPagination(data.pagination);

    } catch (error) {
        assignmentInfo.textContent = t("Error loading assigned tasks.");

        assignmentList.innerHTML = `
            <div class="task-state-card text-red-300">
                <i class="fa-solid fa-triangle-exclamation"></i>
                <p>${escapeHtml(error.message)}</p>
            </div>
        `;
    }
}

async function loadLeadingTasks(page = 1) {
    leadingCurrentPage = page;

    leadingList.innerHTML = `
        <div class="task-state-card">
            <i class="fa-solid fa-spinner fa-spin"></i>
            <p>${t("Loading leading tasks...")}</p>
        </div>
    `;

    try {
        const response = await fetch(buildLeadingUrl(page), {
            headers: {
                "X-Requested-With": "XMLHttpRequest"
            }
        });

        const data = await response.json();

        if (!response.ok || !data.success) {
            throw new Error(data.message || t("Could not load leading tasks."));
        }

        renderLeadingTasks(data.leading_tasks || []);
        renderLeadingPagination(data.pagination);

    } catch (error) {
        leadingInfo.textContent = t("Error loading leading tasks.");

        leadingList.innerHTML = `
            <div class="task-state-card text-red-300">
                <i class="fa-solid fa-triangle-exclamation"></i>
                <p>${escapeHtml(error.message)}</p>
            </div>
        `;
    }
}

function renderAssignments(assignments) {
    if (!assignments.length) {
        assignmentInfo.textContent = `0 ${t("assigned tasks found")}`;

        assignmentList.innerHTML = `
            <div class="task-state-card">
                <i class="fa-solid fa-inbox"></i>
                <p>${t("No assigned tasks found.")}</p>
            </div>
        `;
        return;
    }

    assignmentList.innerHTML = assignments.map(item => {
        const task = item.task;

        return `
            <article class="glass user-task-card">
                <div class="user-task-card-head">
                    <div class="user-task-main">
                        <div class="user-task-title-row">
                            <h3 class="user-task-title">
                                ${escapeHtml(task.title)}
                            </h3>

                            ${getStatusBadge(item.assignment_status, item.assignment_status_display)}
                            ${getStatusBadge(task.status, task.status_display)}
                        </div>

                        <p class="user-task-description">
                            ${escapeHtml(task.description)}
                        </p>
                    </div>

                    <a href="${escapeHtml(task.detail_url)}" class="btn-liquid shrink-0">
                        <i class="fa-solid fa-eye"></i>
                        ${t("Detail")}
                    </a>
                </div>

                <div class="task-info-grid">
                    <div class="task-info-box">
                        <p>${t("Organization")}</p>
                        <strong>${escapeHtml(task.organization)}</strong>
                    </div>

                    <div class="task-info-box">
                        <p>${t("Branch")}</p>
                        <strong>${escapeHtml(task.branch)}</strong>
                    </div>

                    <div class="task-info-box">
                        <p>${t("Leader")}</p>
                        <strong>${escapeHtml(task.task_leader)}</strong>
                    </div>

                    <div class="task-info-box">
                        <p>${t("End date")}</p>
                        <strong>${escapeHtml(task.end_date)}</strong>
                    </div>
                </div>

                <div class="task-meta-line">
                    ${t("Assigned")}: ${escapeHtml(item.assigned_at)}
                    · ${t("Accepted")}: ${escapeHtml(item.accepted_at)}
                    · ${t("Started")}: ${escapeHtml(item.started_at)}
                </div>
            </article>
        `;
    }).join("");
}

function renderLeadingTasks(tasks) {
    if (!tasks.length) {
        leadingInfo.textContent = `0 ${t("leading tasks found")}`;

        leadingList.innerHTML = `
            <div class="task-state-card">
                <i class="fa-solid fa-user-tie"></i>
                <p>${t("No leading tasks found.")}</p>
            </div>
        `;
        return;
    }

    leadingList.innerHTML = tasks.map(task => {
        return `
            <article class="glass user-task-card">
                <div class="user-task-card-head">
                    <div class="user-task-main">
                        <div class="user-task-title-row">
                            <h3 class="user-task-title">
                                ${escapeHtml(task.title)}
                            </h3>

                            ${getStatusBadge(task.status, task.status_display)}

                            <span class="status-pill default">
                                <i class="fa-solid fa-flag"></i>
                                ${escapeHtml(task.priority_display)}
                            </span>
                        </div>

                        <p class="user-task-description">
                            ${escapeHtml(task.description)}
                        </p>
                    </div>

                    <a href="${escapeHtml(task.detail_url)}" class="btn-liquid shrink-0">
                        <i class="fa-solid fa-eye"></i>
                        ${t("Detail")}
                    </a>
                </div>

                <div class="task-info-grid">
                    <div class="task-info-box">
                        <p>${t("Organization")}</p>
                        <strong>${escapeHtml(task.organization)}</strong>
                    </div>

                    <div class="task-info-box">
                        <p>${t("Branch")}</p>
                        <strong>${escapeHtml(task.branch)}</strong>
                    </div>

                    <div class="task-info-box">
                        <p>${t("End date")}</p>
                        <strong>${escapeHtml(task.end_date)}</strong>
                    </div>

                    <div class="task-info-box">
                        <p>${t("Progress")}</p>
                        <strong>${escapeHtml(task.done_count)} / ${escapeHtml(task.assignees_count)} ${t("done")}</strong>
                    </div>
                </div>

                <div class="task-meta-line">
                    ${t("Accepted")}: ${escapeHtml(task.accepted_count)}
                    · ${t("Started")}: ${escapeHtml(task.started_count)}
                    · ${t("Done")}: ${escapeHtml(task.done_count)}
                </div>
            </article>
        `;
    }).join("");
}

function renderAssignmentPagination(pagination) {
    if (!pagination) {
        assignmentPaginationInfo.textContent = "";
        assignmentPageNumbers.innerHTML = "";
        assignmentPrevBtn.disabled = true;
        assignmentNextBtn.disabled = true;
        return;
    }

    assignmentCurrentPage = pagination.current_page;
    assignmentTotalPages = pagination.total_pages;

    assignmentInfo.textContent = `${pagination.total_items} ${t("assigned tasks found")}`;
    assignmentPaginationInfo.textContent = `${t("Showing")} ${pagination.start_index}-${pagination.end_index} ${t("of")} ${pagination.total_items}`;

    assignmentPrevBtn.disabled = !pagination.has_previous;
    assignmentNextBtn.disabled = !pagination.has_next;

    renderPageNumbers(
        assignmentPageNumbers,
        assignmentCurrentPage,
        assignmentTotalPages,
        loadAssignments
    );
}

function renderLeadingPagination(pagination) {
    if (!pagination) {
        leadingPaginationInfo.textContent = "";
        leadingPageNumbers.innerHTML = "";
        leadingPrevBtn.disabled = true;
        leadingNextBtn.disabled = true;
        return;
    }

    leadingCurrentPage = pagination.current_page;
    leadingTotalPages = pagination.total_pages;

    leadingInfo.textContent = `${pagination.total_items} ${t("leading tasks found")}`;
    leadingPaginationInfo.textContent = `${t("Showing")} ${pagination.start_index}-${pagination.end_index} ${t("of")} ${pagination.total_items}`;

    leadingPrevBtn.disabled = !pagination.has_previous;
    leadingNextBtn.disabled = !pagination.has_next;

    renderPageNumbers(
        leadingPageNumbers,
        leadingCurrentPage,
        leadingTotalPages,
        loadLeadingTasks
    );
}

function renderPageNumbers(container, current, total, loader) {
    container.innerHTML = "";

    const maxButtons = window.innerWidth < 520 ? 3 : 5;

    let startPage = Math.max(1, current - Math.floor(maxButtons / 2));
    let endPage = Math.min(total, startPage + maxButtons - 1);

    if (endPage - startPage < maxButtons - 1) {
        startPage = Math.max(1, endPage - maxButtons + 1);
    }

    for (let page = startPage; page <= endPage; page++) {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = page;

        button.className = page === current
            ? "page-number-btn active"
            : "page-number-btn";

        button.onclick = () => loader(page);

        container.appendChild(button);
    }
}

function goAssignmentPrevious() {
    if (assignmentCurrentPage > 1) {
        loadAssignments(assignmentCurrentPage - 1);
    }
}

function goAssignmentNext() {
    if (assignmentCurrentPage < assignmentTotalPages) {
        loadAssignments(assignmentCurrentPage + 1);
    }
}

function goLeadingPrevious() {
    if (leadingCurrentPage > 1) {
        loadLeadingTasks(leadingCurrentPage - 1);
    }
}

function goLeadingNext() {
    if (leadingCurrentPage < leadingTotalPages) {
        loadLeadingTasks(leadingCurrentPage + 1);
    }
}

function refreshAll() {
    loadAssignments(assignmentCurrentPage);
    loadLeadingTasks(leadingCurrentPage);
}

if (refreshAllBtn) {
    refreshAllBtn.addEventListener("click", refreshAll);
}

if (assignmentPrevBtn) {
    assignmentPrevBtn.addEventListener("click", goAssignmentPrevious);
}

if (assignmentNextBtn) {
    assignmentNextBtn.addEventListener("click", goAssignmentNext);
}

if (leadingPrevBtn) {
    leadingPrevBtn.addEventListener("click", goLeadingPrevious);
}

if (leadingNextBtn) {
    leadingNextBtn.addEventListener("click", goLeadingNext);
}

if (assignmentSearchInput) {
    assignmentSearchInput.addEventListener("input", function () {
        clearTimeout(assignmentSearchTimer);
        assignmentSearchTimer = setTimeout(() => loadAssignments(1), 350);
    });
}

if (assignmentDueFilter) {
    assignmentDueFilter.addEventListener("change", () => loadAssignments(1));
}

if (assignmentStatusFilter) {
    assignmentStatusFilter.addEventListener("change", () => loadAssignments(1));
}

if (assignmentPerPageSelect) {
    assignmentPerPageSelect.addEventListener("change", () => loadAssignments(1));
}

if (leadingSearchInput) {
    leadingSearchInput.addEventListener("input", function () {
        clearTimeout(leadingSearchTimer);
        leadingSearchTimer = setTimeout(() => loadLeadingTasks(1), 350);
    });
}

if (leadingStatusFilter) {
    leadingStatusFilter.addEventListener("change", () => loadLeadingTasks(1));
}

if (leadingPerPageSelect) {
    leadingPerPageSelect.addEventListener("change", () => loadLeadingTasks(1));
}

window.addEventListener("resize", function () {
    renderPageNumbers(
        assignmentPageNumbers,
        assignmentCurrentPage,
        assignmentTotalPages,
        loadAssignments
    );

    renderPageNumbers(
        leadingPageNumbers,
        leadingCurrentPage,
        leadingTotalPages,
        loadLeadingTasks
    );
});

function applyStatusFromUrl(select, param = "status") {
    const status = new URLSearchParams(window.location.search).get(param);
    if (select && status && select.querySelector(`option[value="${CSS.escape(status)}"]`)) {
        select.value = status;
    }
}

document.addEventListener("DOMContentLoaded", function () {
    applyStatusFromUrl(assignmentStatusFilter);
    applyStatusFromUrl(assignmentDueFilter, "due");
    loadAssignments(1);
    loadLeadingTasks(1);
});