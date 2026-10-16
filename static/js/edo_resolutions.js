/* Resolutions on the document detail page: write / delegate, accept, return, retake, uncontrol, cancel. */
(function () {
    "use strict";

    var E = window.EdoDetail;
    if (!E) return;
    var root = E.root, tr = E.tr;

    var modal = document.getElementById("edResolutionModal");
    var employees = null;
    var picked = { co: {}, info: {} };

    function actionUrl(id, action) {
        return root.dataset.resolutionActionUrl.replace("/0/accept/", "/" + id + "/" + action + "/");
    }

    function loadEmployees(done) {
        if (employees) { done(); return; }
        fetch(root.dataset.lookupsUrl, { credentials: "same-origin", headers: { Accept: "application/json" } })
            .then(function (r) { return r.json(); })
            .then(function (data) { employees = data.employees || []; done(); })
            .catch(function () { employees = []; E.modalError(modal, tr("Could not load data.")); done(); });
    }

    function fillSelect(select, placeholder) {
        select.innerHTML = "";
        var first = document.createElement("option");
        first.value = "";
        first.textContent = placeholder;
        select.appendChild(first);
        employees.forEach(function (p) {
            var option = document.createElement("option");
            option.value = p.id;
            option.textContent = p.branch ? p.name + " · " + p.branch : p.name;
            select.appendChild(option);
        });
    }

    function renderPicker(kind) {
        var list = modal.querySelector('[data-picker="' + kind + '"]');
        var query = modal.querySelector('[data-picker-search="' + kind + '"]').value.trim().toLowerCase();
        list.innerHTML = "";
        var shown = 0;
        employees.forEach(function (p) {
            if (query && (p.name + " " + p.branch).toLowerCase().indexOf(query) === -1) return;
            shown++;
            var label = document.createElement("label");
            label.className = "ed-pick";
            var box = document.createElement("input");
            box.type = "checkbox";
            box.checked = !!picked[kind][p.id];
            box.addEventListener("change", function () {
                if (box.checked) picked[kind][p.id] = true; else delete picked[kind][p.id];
            });
            var name = document.createElement("span");
            name.textContent = p.name;
            label.appendChild(box);
            label.appendChild(name);
            if (p.branch) {
                var branch = document.createElement("small");
                branch.textContent = p.branch;
                label.appendChild(branch);
            }
            list.appendChild(label);
        });
        if (!shown) {
            var empty = document.createElement("div");
            empty.className = "ed-picker-empty";
            empty.textContent = tr("Nothing found.");
            list.appendChild(empty);
        }
    }

    function openResolution(trigger) {
        var parent = trigger.dataset.parent || "";
        document.getElementById("edResParent").value = parent;
        modal.querySelector("[data-title-new]").hidden = !!parent;
        modal.querySelector("[data-title-delegate]").hidden = !parent;
        picked = { co: {}, info: {} };
        loadEmployees(function () {
            fillSelect(document.getElementById("edResResponsible"), tr("Choose the responsible executor"));
            fillSelect(document.getElementById("edResController"), tr("Me (by default)"));
            renderPicker("co");
            renderPicker("info");
        });
        var due = document.getElementById("edResDue");
        due.min = new Date().toISOString().slice(0, 10);
        E.openModal("edResolutionModal", trigger);
    }

    document.addEventListener("click", function (e) {
        var newBtn = e.target.closest("[data-resolution-new]");
        if (newBtn) { openResolution(newBtn); return; }

        var actionBtn = e.target.closest("[data-resolution-action]");
        if (actionBtn) {
            var question = actionBtn.dataset.confirm;
            if (question && !window.confirm(question)) return;
            var id = actionBtn.closest("[data-resolution-id]").dataset.resolutionId;
            actionBtn.disabled = true;
            E.post(actionUrl(id, actionBtn.dataset.resolutionAction), new FormData()).then(function (res) {
                if (res.success) { window.location.reload(); return; }
                E.showToast(res.message || tr("Something went wrong."));
                actionBtn.disabled = false;
            });
            return;
        }

        var returnBtn = e.target.closest("[data-resolution-return]");
        if (returnBtn) {
            document.getElementById("edReturnModal").dataset.resolutionId = returnBtn.closest("[data-resolution-id]").dataset.resolutionId;
            E.openModal("edReturnModal", returnBtn);
            return;
        }

        var retakeBtn = e.target.closest("[data-resolution-retake]");
        if (retakeBtn) {
            var retake = document.getElementById("edRetakeModal");
            retake.dataset.resolutionId = retakeBtn.closest("[data-resolution-id]").dataset.resolutionId;
            document.getElementById("edRetakeDue").min = new Date().toISOString().slice(0, 10);
            E.openModal("edRetakeModal", retakeBtn);
        }
    });

    ["co", "info"].forEach(function (kind) {
        var search = modal && modal.querySelector('[data-picker-search="' + kind + '"]');
        if (search) search.addEventListener("input", function () { if (employees) renderPicker(kind); });
    });

    function bindSubmit(modalId, buttonId, url, build, validate) {
        var box = document.getElementById(modalId);
        if (!box) return;
        var button = document.getElementById(buttonId);
        box.querySelector("form").addEventListener("submit", function (e) {
            e.preventDefault();
            var problem = validate();
            if (problem) { E.modalError(box, problem); return; }
            button.disabled = true;
            E.post(url(box), build()).then(function (res) {
                if (res.success) { window.location.reload(); return; }
                E.modalError(box, res.message || tr("Something went wrong."));
                button.disabled = false;
            });
        });
    }

    bindSubmit("edResolutionModal", "edResSubmit",
        function () { return root.dataset.resolutionCreateUrl; },
        function () {
            var fd = new FormData();
            fd.append("text", document.getElementById("edResText").value.trim());
            fd.append("responsible", document.getElementById("edResResponsible").value);
            fd.append("due_date", document.getElementById("edResDue").value);
            fd.append("controller", document.getElementById("edResController").value);
            fd.append("parent", document.getElementById("edResParent").value);
            Object.keys(picked.co).forEach(function (id) { fd.append("co_executors", id); });
            Object.keys(picked.info).forEach(function (id) { fd.append("info", id); });
            return fd;
        },
        function () {
            if (!document.getElementById("edResText").value.trim()) return tr("Resolution text is required.");
            if (!document.getElementById("edResResponsible").value) return tr("Choose the responsible executor.");
            return "";
        });

    bindSubmit("edReturnModal", "edReturnSubmit",
        function (box) { return actionUrl(box.dataset.resolutionId, "return"); },
        function () {
            var fd = new FormData();
            fd.append("comment", document.getElementById("edReturnComment").value.trim());
            return fd;
        },
        function () {
            return document.getElementById("edReturnComment").value.trim() ? "" : tr("Reject comment is required.");
        });

    bindSubmit("edRetakeModal", "edRetakeSubmit",
        function (box) { return actionUrl(box.dataset.resolutionId, "retake"); },
        function () {
            var fd = new FormData();
            fd.append("due_date", document.getElementById("edRetakeDue").value);
            fd.append("comment", document.getElementById("edRetakeComment").value.trim());
            return fd;
        },
        function () {
            return document.getElementById("edRetakeDue").value ? "" : tr("Choose a new deadline in the future.");
        });
})();
