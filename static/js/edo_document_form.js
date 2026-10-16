(function () {
    "use strict";

    var root = document.getElementById("edoForm");
    if (!root) return;

    var form = document.getElementById("edoDocForm");
    var MAX_BYTES = (parseInt(root.dataset.maxMb, 10) || 20) * 1024 * 1024;
    var ALLOWED = ["pdf", "doc", "docx", "xls", "xlsx", "odt", "ods", "rtf", "txt", "jpg", "jpeg", "png"];
    var tr = window.t || function (s) { return s; };

    var el = function (id) { return document.getElementById(id); };
    var directionEl = el("edDirection"), docTypeEl = el("edDocType"), corrEl = el("edCorrespondent");
    var corrSearch = el("edCorrSearch"), corrName = el("edCorrName"), tagsEl = el("edTags");
    var dropEl = el("edDrop"), filesInput = el("edFiles"), fileListEl = el("edFileList");
    var empSearch = el("edEmpSearch"), empList = el("edEmpList"), empPicked = el("edEmpPicked");
    var submitBtn = el("edSubmit"), errBox = el("edoFormError"), errText = el("edoFormErrorText");

    var state = { correspondents: [], employees: [], files: [], selectedEmployees: {}, selectedTags: {} };

    function getCookie(name) {
        var m = document.cookie.match(new RegExp("(?:^|; )" + name + "=([^;]*)"));
        return m ? decodeURIComponent(m[1]) : "";
    }

    function showError(msg) {
        errText.textContent = msg;
        errBox.classList.add("is-visible");
        errBox.scrollIntoView({ behavior: "smooth", block: "center" });
    }
    function clearError() { errBox.classList.remove("is-visible"); errText.textContent = ""; }

    function humanSize(n) {
        if (n < 1024) return n + " B";
        if (n < 1024 * 1024) return (n / 1024).toFixed(1) + " KB";
        return (n / 1024 / 1024).toFixed(1) + " MB";
    }
    function ext(name) { var i = name.lastIndexOf("."); return i < 0 ? "" : name.slice(i + 1).toLowerCase(); }

    function option(value, label) {
        var o = document.createElement("option");
        o.value = value; o.textContent = label;
        return o;
    }

    /* ---------- lookups ---------- */
    function renderDocTypes(items) {
        docTypeEl.innerHTML = "";
        docTypeEl.appendChild(option("", tr("Choose...")));
        items.forEach(function (d) { docTypeEl.appendChild(option(d.id, d.name)); });
    }

    function renderCorrespondents() {
        var q = corrSearch.value.trim().toLowerCase();
        var current = corrEl.value;
        corrEl.innerHTML = "";
        corrEl.appendChild(option("", tr("Choose...")));
        state.correspondents.forEach(function (c) {
            if (!q || c.name.toLowerCase().indexOf(q) !== -1 || String(c.id) === current) {
                corrEl.appendChild(option(c.id, c.name));
            }
        });
        corrEl.value = current;
    }

    function renderTags(items) {
        tagsEl.innerHTML = "";
        if (!items.length) {
            tagsEl.parentNode.classList.add("ed-hidden");
            return;
        }
        items.forEach(function (h) {
            var b = document.createElement("button");
            b.type = "button";
            b.className = "ed-chip";
            b.setAttribute("aria-pressed", "false");
            b.style.setProperty("--chip", /^#[0-9a-f]{3,8}$/i.test(h.color) ? h.color : "#6d72f6");
            b.textContent = "#" + h.name;
            b.addEventListener("click", function () {
                var on = b.getAttribute("aria-pressed") !== "true";
                b.setAttribute("aria-pressed", on ? "true" : "false");
                if (on) state.selectedTags[h.id] = true; else delete state.selectedTags[h.id];
            });
            tagsEl.appendChild(b);
        });
    }

    function renderEmployees() {
        var q = empSearch.value.trim().toLowerCase();
        empList.innerHTML = "";
        var shown = 0;
        state.employees.forEach(function (p) {
            if (q && (p.name + " " + p.branch).toLowerCase().indexOf(q) === -1) return;
            shown++;
            var label = document.createElement("label");
            label.className = "ed-pick";
            var cb = document.createElement("input");
            cb.type = "checkbox";
            cb.checked = !!state.selectedEmployees[p.id];
            cb.addEventListener("change", function () {
                if (cb.checked) state.selectedEmployees[p.id] = true; else delete state.selectedEmployees[p.id];
                updatePicked();
            });
            var name = document.createElement("span");
            name.textContent = p.name;
            label.appendChild(cb); label.appendChild(name);
            if (p.branch) {
                var br = document.createElement("small");
                br.textContent = p.branch;
                label.appendChild(br);
            }
            empList.appendChild(label);
        });
        if (!shown) {
            var empty = document.createElement("div");
            empty.className = "ed-picker-empty";
            empty.textContent = tr("Nothing found.");
            empList.appendChild(empty);
        }
    }

    function updatePicked() {
        var n = Object.keys(state.selectedEmployees).length;
        empPicked.textContent = n ? tr("Selected:") + " " + n : "";
    }

    function loadLookups() {
        fetch(root.dataset.lookupsUrl, { credentials: "same-origin", headers: { Accept: "application/json" } })
            .then(function (r) { return r.json(); })
            .then(function (data) {
                if (!data.success) throw new Error(data.message || "");
                renderDocTypes(data.doc_types || []);
                state.correspondents = data.correspondents || [];
                renderCorrespondents();
                renderTags(data.hashtags || []);
                state.employees = data.employees || [];
                renderEmployees();
            })
            .catch(function () {
                docTypeEl.innerHTML = "";
                docTypeEl.appendChild(option("", tr("Could not load data.")));
                showError(tr("Could not load data."));
            });
    }

    /* ---------- direction toggle ---------- */
    function applyDirection() {
        var incoming = directionEl.value === "incoming";
        el("edSenderSection").classList.toggle("ed-hidden", !incoming);
        corrEl.required = false;
    }

    corrSearch.addEventListener("input", renderCorrespondents);
    corrEl.addEventListener("change", function () { if (corrEl.value) corrName.value = ""; });
    corrName.addEventListener("input", function () { if (corrName.value.trim()) corrEl.value = ""; });
    empSearch.addEventListener("input", renderEmployees);
    directionEl.addEventListener("change", applyDirection);

    /* ---------- files ---------- */
    function fileProblem(f) {
        if (!f.size) return tr("File is empty.");
        if (f.size > MAX_BYTES) return tr("File is too large. Maximum size: 20 MB.");
        if (ALLOWED.indexOf(ext(f.name)) === -1) return tr("This file type is not allowed.");
        return "";
    }

    function addFiles(list) {
        Array.prototype.forEach.call(list, function (f) {
            var dup = state.files.some(function (x) { return x.name === f.name && x.size === f.size && x.lastModified === f.lastModified; });
            if (!dup) state.files.push(f);
        });
        renderFiles();
    }

    function renderFiles() {
        fileListEl.innerHTML = "";
        state.files.forEach(function (f, index) {
            var problem = fileProblem(f);
            var li = document.createElement("li");
            li.className = "ed-file" + (problem ? " is-bad" : "");

            var icon = document.createElement("span");
            icon.className = "ed-file-icon";
            icon.innerHTML = '<i class="fa-solid fa-file"></i>';

            var body = document.createElement("div");
            body.className = "ed-file-body";
            var name = document.createElement("span");
            name.className = "ed-file-name";
            name.textContent = f.name;
            var meta = document.createElement("span");
            meta.className = "ed-file-meta" + (problem ? " is-bad" : "");
            meta.textContent = humanSize(f.size) + (problem ? " · " + problem : (index === 0 ? " · " + tr("Main file") : ""));
            body.appendChild(name); body.appendChild(meta);

            var rm = document.createElement("button");
            rm.type = "button";
            rm.className = "icon-btn";
            rm.setAttribute("aria-label", tr("Remove") + ": " + f.name);
            rm.innerHTML = '<i class="fa-solid fa-xmark"></i>';
            rm.addEventListener("click", function () {
                state.files.splice(index, 1);
                renderFiles();
                dropEl.focus();
            });

            li.appendChild(icon); li.appendChild(body); li.appendChild(rm);
            fileListEl.appendChild(li);
        });
    }

    dropEl.addEventListener("click", function () { filesInput.click(); });
    dropEl.addEventListener("keydown", function (e) {
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); filesInput.click(); }
    });
    filesInput.addEventListener("change", function () { addFiles(filesInput.files); filesInput.value = ""; });
    ["dragenter", "dragover"].forEach(function (ev) {
        dropEl.addEventListener(ev, function (e) { e.preventDefault(); dropEl.classList.add("is-over"); });
    });
    ["dragleave", "drop"].forEach(function (ev) {
        dropEl.addEventListener(ev, function (e) { e.preventDefault(); dropEl.classList.remove("is-over"); });
    });
    dropEl.addEventListener("drop", function (e) { if (e.dataTransfer) addFiles(e.dataTransfer.files); });

    /* ---------- submit ---------- */
    function validate() {
        if (!directionEl.value) return tr("Invalid document direction.");
        if (!docTypeEl.value) { docTypeEl.focus(); return tr("Choose a document type."); }
        if (!el("edSummary").value.trim()) { el("edSummary").focus(); return tr("Summary is required."); }
        if (directionEl.value === "incoming" && !corrEl.value && !corrName.value.trim()) {
            corrSearch.focus();
            return tr("Sender organization is required for incoming documents.");
        }
        if (!state.files.length) return tr("Attach at least one file.");
        for (var i = 0; i < state.files.length; i++) {
            var p = fileProblem(state.files[i]);
            if (p) return state.files[i].name + ": " + p;
        }
        return "";
    }

    form.addEventListener("submit", function (e) {
        e.preventDefault();
        clearError();
        var problem = validate();
        if (problem) { showError(problem); return; }

        var incoming = directionEl.value === "incoming";
        var fd = new FormData();
        fd.append("direction", directionEl.value);
        fd.append("doc_type", docTypeEl.value);
        fd.append("summary", el("edSummary").value.trim());
        fd.append("body", el("edBody").value);
        if (incoming) {
            if (corrEl.value) fd.append("correspondent", corrEl.value);
            else fd.append("correspondent_name", corrName.value.trim());
            fd.append("outgoing_number", el("edOutNumber").value.trim());
            if (el("edOutDate").value) fd.append("outgoing_date", el("edOutDate").value);
            fd.append("signed_by_text", el("edSigned").value.trim());
        }
        if (el("edPages").value) fd.append("pages", el("edPages").value);
        fd.append("delivery_method", el("edDelivery").value);
        if (el("edControl").value) fd.append("control_due_date", el("edControl").value);
        Object.keys(state.selectedTags).forEach(function (id) { fd.append("hashtags", id); });
        state.files.forEach(function (f) { fd.append("files", f, f.name); });
        var emps = Object.keys(state.selectedEmployees);
        emps.forEach(function (id) { fd.append("recipients", id); });
        if (emps.length) fd.append("purpose", el("edPurpose").value);

        submitBtn.disabled = true;
        submitBtn.setAttribute("aria-busy", "true");
        fetch(root.dataset.createUrl, {
            method: "POST",
            body: fd,
            credentials: "same-origin",
            headers: { "X-CSRFToken": getCookie("csrftoken"), Accept: "application/json" }
        })
            .then(function (r) {
                return r.json().catch(function () { return { success: false, message: tr("Something went wrong.") }; });
            })
            .then(function (data) {
                if (data.success && data.url) {
                    window.location.href = data.url;
                    return;
                }
                showError(data.message || tr("Something went wrong."));
                submitBtn.disabled = false;
                submitBtn.removeAttribute("aria-busy");
            })
            .catch(function () {
                showError(tr("Something went wrong."));
                submitBtn.disabled = false;
                submitBtn.removeAttribute("aria-busy");
            });
    });

    applyDirection();
    updatePicked();
    loadLookups();
})();
