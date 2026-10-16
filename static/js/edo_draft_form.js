(function () {
    "use strict";

    var root = document.getElementById("edDraft");
    if (!root) return;

    var form = document.getElementById("edDraftForm");
    var MAX_BYTES = (parseInt(root.dataset.maxMb, 10) || 20) * 1024 * 1024;
    var ALLOWED = ["pdf", "doc", "docx", "xls", "xlsx", "odt", "ods", "rtf", "txt", "jpg", "jpeg", "png"];
    var tr = window.t || function (s) { return s; };

    var el = function (id) { return document.getElementById(id); };
    var docTypeEl = el("edDocType"), tagsEl = el("edTags"), corrName = el("edCorrName");
    var dropEl = el("edDrop"), filesInput = el("edFiles"), fileListEl = el("edFileList");
    var routeEl = el("edRoute"), previewEl = el("edPreview");
    var empSearch = el("edEmpSearch"), empList = el("edEmpList"), delivList = el("edDelivList");
    var saveBtn = el("edSaveDraft"), sendBtn = el("edSend");
    var errBox = el("edFormError"), errText = el("edFormErrorText");

    var state = {
        employees: [], organizations: [], correspondents: [],
        files: [], rows: [], uid: 0,
        deliveries: {}, selectedTags: {}, busy: false
    };
    var orgCombo, corrCombo;

    /* ---------- helpers ---------- */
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
    function node(tag, cls, text) {
        var n = document.createElement(tag);
        if (cls) n.className = cls;
        if (text != null) n.textContent = text;
        return n;
    }
    function icon(cls) { var i = node("i", cls); i.setAttribute("aria-hidden", "true"); return i; }
    function direction() {
        var r = form.querySelector('input[name="direction"]:checked');
        return r ? r.value : "outgoing";
    }
    function employee(id) {
        for (var i = 0; i < state.employees.length; i++) if (state.employees[i].id === id) return state.employees[i];
        return null;
    }

    /* ---------- searchable select ---------- */
    function makeCombo(opts) {
        var wrap = node("div", "ed-combo");
        var input = node("input", "input-liquid");
        input.type = "text";
        input.id = opts.id || "";
        input.setAttribute("role", "combobox");
        input.setAttribute("aria-autocomplete", "list");
        input.setAttribute("aria-expanded", "false");
        input.setAttribute("autocomplete", "off");
        if (opts.label) input.setAttribute("aria-label", opts.label);
        input.placeholder = opts.placeholder || tr("Choose...");
        var list = node("ul", "ed-combo-list");
        list.hidden = true;
        list.setAttribute("role", "listbox");
        var listId = "edl" + (++state.uid);
        list.id = listId;
        input.setAttribute("aria-controls", listId);
        var caret = icon("fa-solid fa-chevron-down ed-combo-caret");
        wrap.appendChild(input); wrap.appendChild(caret); wrap.appendChild(list);

        var value = opts.value == null ? null : opts.value;
        var typed = false, active = -1, shown = [];

        function nameOf(id) {
            var items = opts.getItems();
            for (var i = 0; i < items.length; i++) if (items[i].id === id) return items[i].name;
            return "";
        }
        function sync() { input.value = value == null ? "" : nameOf(value); }
        function choose(item) {
            if (item.disabled) return;
            value = item.id;
            typed = false;
            close();
            if (opts.onChange) opts.onChange(value);
        }
        function render() {
            var q = typed ? input.value.trim().toLowerCase() : "";
            shown = opts.getItems().filter(function (it) {
                return !q || (it.name + " " + (it.sub || "")).toLowerCase().indexOf(q) !== -1;
            });
            list.innerHTML = "";
            if (!shown.length) {
                list.appendChild(node("li", "ed-combo-empty", tr("Nothing found.")));
                input.removeAttribute("aria-activedescendant");
                return;
            }
            if (active >= shown.length) active = shown.length - 1;
            shown.forEach(function (it, i) {
                var li = node("li", "ed-combo-opt" + (i === active ? " is-active" : "") + (it.disabled ? " is-disabled" : ""));
                li.id = listId + "-" + i;
                li.setAttribute("role", "option");
                li.setAttribute("aria-selected", it.id === value ? "true" : "false");
                if (it.disabled) li.setAttribute("aria-disabled", "true");
                li.appendChild(node("span", "", it.name));
                if (it.sub) li.appendChild(node("small", "", it.sub));
                li.addEventListener("mousedown", function (e) { e.preventDefault(); choose(it); });
                list.appendChild(li);
            });
            if (active >= 0) input.setAttribute("aria-activedescendant", listId + "-" + active);
            else input.removeAttribute("aria-activedescendant");
        }
        function open() {
            list.hidden = false;
            input.setAttribute("aria-expanded", "true");
            render();
        }
        function close() {
            list.hidden = true;
            input.setAttribute("aria-expanded", "false");
            input.removeAttribute("aria-activedescendant");
            active = -1;
            typed = false;
            sync();
        }
        function move(delta) {
            if (list.hidden) { open(); return; }
            if (!shown.length) return;
            active = (active + delta + shown.length) % shown.length;
            render();
            var cur = list.querySelector(".is-active");
            if (cur && cur.scrollIntoView) cur.scrollIntoView({ block: "nearest" });
        }
        input.addEventListener("focus", function () { input.select(); open(); });
        input.addEventListener("click", function () { if (list.hidden) open(); });
        input.addEventListener("input", function () { typed = true; active = -1; open(); });
        input.addEventListener("blur", close);
        input.addEventListener("keydown", function (e) {
            if (e.key === "ArrowDown") { e.preventDefault(); move(1); }
            else if (e.key === "ArrowUp") { e.preventDefault(); move(-1); }
            else if (e.key === "Enter") {
                if (!list.hidden && active >= 0 && shown[active]) { e.preventDefault(); choose(shown[active]); }
            } else if (e.key === "Escape") {
                if (!list.hidden) { e.preventDefault(); close(); }
            }
        });
        sync();
        return {
            el: wrap, input: input,
            get value() { return value; },
            set: function (v) { value = v == null ? null : v; sync(); },
            refresh: sync
        };
    }

    /* ---------- lookups ---------- */
    function renderDocTypes(items) {
        docTypeEl.innerHTML = "";
        var first = node("option", "", tr("Choose..."));
        first.value = "";
        docTypeEl.appendChild(first);
        items.forEach(function (d) {
            var o = node("option", "", d.name);
            o.value = d.id;
            docTypeEl.appendChild(o);
        });
    }

    function renderTags(items) {
        tagsEl.innerHTML = "";
        if (!items.length) { tagsEl.parentNode.classList.add("ed-hidden"); return; }
        items.forEach(function (h) {
            var b = node("button", "ed-chip", "#" + h.name);
            b.type = "button";
            b.setAttribute("aria-pressed", "false");
            b.style.setProperty("--chip", /^#[0-9a-f]{3,8}$/i.test(h.color) ? h.color : "#6d72f6");
            b.addEventListener("click", function () {
                var on = b.getAttribute("aria-pressed") !== "true";
                b.setAttribute("aria-pressed", on ? "true" : "false");
                if (on) state.selectedTags[h.id] = true; else delete state.selectedTags[h.id];
            });
            tagsEl.appendChild(b);
        });
    }

    function loadLookups() {
        fetch(root.dataset.lookupsUrl, { credentials: "same-origin", headers: { Accept: "application/json" } })
            .then(function (r) { return r.json(); })
            .then(function (data) {
                if (!data.success) throw new Error(data.message || "");
                renderDocTypes(data.doc_types || []);
                renderTags(data.hashtags || []);
                state.employees = data.employees || [];
                state.organizations = data.organizations || [];
                state.correspondents = data.correspondents || [];
                orgCombo.refresh(); corrCombo.refresh();
                renderRoute();
                renderEmployeePicker();
            })
            .catch(function () {
                docTypeEl.innerHTML = "";
                var o = node("option", "", tr("Could not load data."));
                o.value = "";
                docTypeEl.appendChild(o);
                showError(tr("Could not load data."));
            });
    }

    /* ---------- direction + recipient ---------- */
    function applyDirection() {
        var outgoing = direction() === "outgoing";
        el("edRcptSection").classList.toggle("ed-hidden", !outgoing);
        el("edDistSection").classList.toggle("ed-hidden", outgoing);
    }
    function rcptMode() {
        var r = form.querySelector('input[name="rcpt_mode"]:checked');
        return r ? r.value : "system";
    }
    function applyRcptMode() {
        var system = rcptMode() === "system";
        el("edRcptSystem").classList.toggle("ed-hidden", !system);
        el("edRcptExternal").classList.toggle("ed-hidden", system);
    }

    Array.prototype.forEach.call(form.querySelectorAll('input[name="direction"]'), function (r) {
        r.addEventListener("change", applyDirection);
    });
    Array.prototype.forEach.call(form.querySelectorAll('input[name="rcpt_mode"]'), function (r) {
        r.addEventListener("change", applyRcptMode);
    });

    orgCombo = makeCombo({
        id: "edOrgCombo", placeholder: tr("Search organization..."),
        getItems: function () { return state.organizations; }
    });
    el("edOrgSlot").appendChild(orgCombo.el);
    corrCombo = makeCombo({
        id: "edCorrCombo", placeholder: tr("Search organization..."),
        getItems: function () { return state.correspondents; },
        onChange: function () { corrName.value = ""; }
    });
    el("edCorrSlot").appendChild(corrCombo.el);
    corrName.addEventListener("input", function () { if (corrName.value.trim()) corrCombo.set(null); });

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
            var li = node("li", "ed-file" + (problem ? " is-bad" : ""));
            var ic = node("span", "ed-file-icon");
            ic.appendChild(icon("fa-solid fa-file"));
            var body = node("div", "ed-file-body");
            body.appendChild(node("span", "ed-file-name", f.name));
            body.appendChild(node("span", "ed-file-meta" + (problem ? " is-bad" : ""),
                humanSize(f.size) + (problem ? " · " + problem : (index === 0 ? " · " + tr("Main file") : ""))));
            var rm = node("button", "icon-btn");
            rm.type = "button";
            rm.setAttribute("aria-label", tr("Remove") + ": " + f.name);
            rm.appendChild(icon("fa-solid fa-xmark"));
            rm.addEventListener("click", function () {
                state.files.splice(index, 1);
                renderFiles();
                dropEl.focus();
            });
            li.appendChild(ic); li.appendChild(body); li.appendChild(rm);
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

    /* ---------- route builder ---------- */
    function addRow(kind) {
        state.rows.push({ uid: ++state.uid, profile: null, kind: kind, strict: false, parallel: false });
        normalizeRows();
        var row = state.rows.filter(function (r) { return r.kind === kind; }).pop();
        renderRoute({ uid: row.uid, f: "emp" });
    }

    /* approvals first, then signers; keeps relative order inside each group */
    function normalizeRows() {
        var a = state.rows.filter(function (r) { return r.kind === "approve"; });
        var s = state.rows.filter(function (r) { return r.kind === "sign"; });
        state.rows = a.concat(s);
        var first = true;
        a.forEach(function (r) {
            if (first) r.parallel = false;
            first = false;
        });
        s.forEach(function (r) { r.parallel = false; r.strict = false; });
    }

    function computeOrders() {
        var n = 0;
        state.rows.forEach(function (r) {
            if (r.kind !== "approve") return;
            if (!(r.parallel && n > 0)) n++;
            r.order = n;
        });
        state.rows.forEach(function (r) { if (r.kind === "sign") r.order = n + 1; });
    }

    function groupIndex(row) {
        var same = state.rows.filter(function (r) { return r.kind === row.kind; });
        return { list: same, i: same.indexOf(row) };
    }

    function moveRow(row, delta) {
        var g = groupIndex(row);
        var target = g.list[g.i + delta];
        if (!target) return;
        var a = state.rows.indexOf(row), b = state.rows.indexOf(target);
        state.rows[a] = target; state.rows[b] = row;
        normalizeRows();
    }

    function duplicateUids() {
        var seen = {}, bad = {};
        state.rows.forEach(function (r) {
            if (r.profile == null) return;
            var key = r.kind + ":" + r.profile;
            if (seen[key]) { bad[seen[key]] = true; bad[r.uid] = true; } else seen[key] = r.uid;
        });
        return bad;
    }

    function toggle(label, pressed, disabled, onClick, f) {
        var b = node("button", "ed-tog", label);
        b.type = "button";
        b.setAttribute("aria-pressed", pressed ? "true" : "false");
        b.dataset.f = f;
        if (disabled) b.disabled = true;
        b.addEventListener("click", onClick);
        return b;
    }

    function iconBtn(cls, label, disabled, onClick, f) {
        var b = node("button", "icon-btn");
        b.type = "button";
        b.setAttribute("aria-label", label);
        b.title = label;
        b.dataset.f = f;
        b.appendChild(icon(cls));
        if (disabled) b.disabled = true;
        b.addEventListener("click", onClick);
        return b;
    }

    function renderRoute(focus) {
        normalizeRows();
        computeOrders();
        var dups = duplicateUids();
        routeEl.innerHTML = "";

        state.rows.forEach(function (row) {
            var emp = row.profile != null ? employee(row.profile) : null;
            var g = groupIndex(row);
            var li = node("li", "ed-step" + (dups[row.uid] ? " is-bad" : ""));
            li.dataset.uid = row.uid;

            var badge = node("span", "ed-step-n" + (row.kind === "sign" ? " is-sign" : ""));
            if (row.kind === "sign") badge.appendChild(icon("fa-solid fa-signature"));
            else badge.textContent = row.order;
            badge.setAttribute("aria-hidden", "true");
            li.appendChild(badge);

            var main = node("div", "ed-step-main");
            var combo = makeCombo({
                id: "edEmp" + row.uid,
                label: tr("Employee"),
                placeholder: tr("Search employee..."),
                value: row.profile,
                getItems: function () {
                    return state.employees.map(function (p) {
                        return { id: p.id, name: p.name, sub: p.branch, disabled: row.kind === "sign" && !p.can_sign };
                    });
                },
                onChange: function (v) { row.profile = v; renderRoute({ uid: row.uid, f: "emp" }); }
            });
            combo.input.dataset.f = "emp";
            main.appendChild(combo.el);

            var opts = node("div", "ed-step-opts");
            var seg = node("div", "ed-seg is-sm");
            seg.setAttribute("role", "radiogroup");
            seg.setAttribute("aria-label", tr("Role"));
            [["approve", tr("Approval")], ["sign", tr("Signing")]].forEach(function (k) {
                var lab = node("label", "ed-seg-opt");
                var rb = node("input");
                rb.type = "radio";
                rb.name = "kind" + row.uid;
                rb.value = k[0];
                rb.checked = row.kind === k[0];
                rb.dataset.f = "kind-" + k[0];
                if (k[0] === "sign" && emp && !emp.can_sign) rb.disabled = true;
                rb.addEventListener("change", function () {
                    row.kind = k[0];
                    renderRoute({ uid: row.uid, f: "kind-" + k[0] });
                });
                lab.appendChild(rb); lab.appendChild(node("span", "", k[1]));
                seg.appendChild(lab);
            });
            opts.appendChild(seg);

            var isApprove = row.kind === "approve";
            opts.appendChild(toggle(tr("Strict"), row.strict, !isApprove, function () {
                row.strict = !row.strict;
                renderRoute({ uid: row.uid, f: "strict" });
            }, "strict"));
            opts.appendChild(toggle(tr("Parallel with previous"), row.parallel, !isApprove || g.i === 0, function () {
                row.parallel = !row.parallel;
                renderRoute({ uid: row.uid, f: "par" });
            }, "par"));
            main.appendChild(opts);

            if (emp && !emp.can_sign) {
                var note = node("div", "ed-step-note");
                note.appendChild(icon("fa-solid fa-circle-info"));
                note.appendChild(document.createTextNode(
                    tr("%(name)s cannot sign documents.").replace("%(name)s", emp.name)));
                main.appendChild(note);
            }
            li.appendChild(main);

            var btns = node("div", "ed-step-btns");
            btns.appendChild(iconBtn("fa-solid fa-arrow-up", tr("Move up"), g.i === 0, function () {
                moveRow(row, -1); renderRoute({ uid: row.uid, f: "up" });
            }, "up"));
            btns.appendChild(iconBtn("fa-solid fa-arrow-down", tr("Move down"), g.i === g.list.length - 1, function () {
                moveRow(row, 1); renderRoute({ uid: row.uid, f: "down" });
            }, "down"));
            btns.appendChild(iconBtn("fa-solid fa-trash", tr("Remove"), false, function () {
                state.rows.splice(state.rows.indexOf(row), 1);
                renderRoute({ f: "add" });
            }, "rm"));
            li.appendChild(btns);
            routeEl.appendChild(li);
        });

        renderPreview();
        if (focus) {
            var sel = focus.uid != null
                ? '[data-uid="' + focus.uid + '"] [data-f="' + focus.f + '"]'
                : "#edAddStep";
            var target = routeEl.querySelector(sel) || el("edAddStep");
            if (target && !target.disabled) target.focus();
            else el("edAddStep").focus();
        }
    }

    function renderPreview() {
        previewEl.innerHTML = "";
        var stages = {}, order = [], signers = [];
        state.rows.forEach(function (r) {
            var emp = r.profile != null ? employee(r.profile) : null;
            if (!emp) return;
            if (r.kind === "sign") { signers.push(emp.name); return; }
            if (!stages[r.order]) { stages[r.order] = []; order.push(r.order); }
            stages[r.order].push(emp.name + (r.strict ? " (" + tr("Strict").toLowerCase() + ")" : ""));
        });
        order.forEach(function (n) {
            var line = node("span", "ed-sep");
            line.appendChild(node("b", "", tr("Stage") + " " + n + ": "));
            stages[n].forEach(function (name, i) {
                if (i) line.appendChild(node("span", "ed-par", "∥"));
                line.appendChild(document.createTextNode(name));
            });
            previewEl.appendChild(line);
        });
        if (signers.length) {
            var sl = node("span", "ed-sep");
            sl.appendChild(node("b", "", tr("Signing") + ": "));
            sl.appendChild(document.createTextNode(signers.join(", ")));
            previewEl.appendChild(sl);
        }
    }

    el("edAddStep").addEventListener("click", function () { addRow("approve"); });
    el("edAddSigner").addEventListener("click", function () { addRow("sign"); });

    /* ---------- distribution (internal) ---------- */
    function renderEmployeePicker() {
        var q = empSearch.value.trim().toLowerCase();
        empList.innerHTML = "";
        var shown = 0;
        state.employees.forEach(function (p) {
            if (q && (p.name + " " + p.branch).toLowerCase().indexOf(q) === -1) return;
            shown++;
            var label = node("label", "ed-pick");
            var cb = node("input");
            cb.type = "checkbox";
            cb.checked = !!state.deliveries[p.id];
            cb.addEventListener("change", function () {
                if (cb.checked) state.deliveries[p.id] = state.deliveries[p.id] || "info";
                else delete state.deliveries[p.id];
                renderDeliveries();
            });
            label.appendChild(cb);
            label.appendChild(node("span", "", p.name));
            if (p.branch) label.appendChild(node("small", "", p.branch));
            empList.appendChild(label);
        });
        if (!shown) empList.appendChild(node("div", "ed-picker-empty", tr("Nothing found.")));
    }

    function renderDeliveries() {
        delivList.innerHTML = "";
        state.employees.forEach(function (p) {
            if (!state.deliveries[p.id]) return;
            var li = node("li", "ed-deliv-item");
            li.appendChild(node("span", "ed-deliv-name", p.name));
            var sel = node("select", "input-liquid");
            sel.setAttribute("aria-label", tr("Purpose") + ": " + p.name);
            [["info", tr("For information")], ["execution", tr("For execution")]].forEach(function (o) {
                var op = node("option", "", o[1]);
                op.value = o[0];
                sel.appendChild(op);
            });
            sel.value = state.deliveries[p.id];
            sel.addEventListener("change", function () { state.deliveries[p.id] = sel.value; });
            li.appendChild(sel);
            var rm = iconBtn("fa-solid fa-xmark", tr("Remove") + ": " + p.name, false, function () {
                delete state.deliveries[p.id];
                renderDeliveries();
                renderEmployeePicker();
            }, "rm");
            li.appendChild(rm);
            delivList.appendChild(li);
        });
    }
    empSearch.addEventListener("input", renderEmployeePicker);

    /* ---------- submit ---------- */
    function validate(start) {
        var outgoing = direction() === "outgoing";
        if (!docTypeEl.value) { docTypeEl.focus(); return tr("Choose a document type."); }
        if (!el("edSummary").value.trim()) { el("edSummary").focus(); return tr("Summary is required."); }
        if (outgoing) {
            if (rcptMode() === "system") {
                if (orgCombo.value == null) { orgCombo.input.focus(); return tr("Recipient organization is required for outgoing documents."); }
            } else if (corrCombo.value == null && !corrName.value.trim()) {
                corrCombo.input.focus();
                return tr("Recipient organization is required for outgoing documents.");
            }
        }
        if (!state.files.length) return tr("Attach at least one file.");
        for (var i = 0; i < state.files.length; i++) {
            var p = fileProblem(state.files[i]);
            if (p) return state.files[i].name + ": " + p;
        }
        if (state.rows.length || start) {
            var missing = state.rows.filter(function (r) { return r.profile == null; })[0];
            if (missing) {
                var inp = routeEl.querySelector('[data-uid="' + missing.uid + '"] [data-f="emp"]');
                if (inp) inp.focus();
                return tr("Choose an employee for every step.");
            }
            if (Object.keys(duplicateUids()).length) return tr("An employee is listed twice in the same role.");
            if (!state.rows.some(function (r) { return r.kind === "sign"; })) return tr("Add at least one signer.");
        }
        return "";
    }

    function setBusy(on) {
        state.busy = on;
        saveBtn.disabled = on; sendBtn.disabled = on;
        if (on) form.setAttribute("aria-busy", "true"); else form.removeAttribute("aria-busy");
    }

    function submit(start) {
        if (state.busy) return;
        clearError();
        var problem = validate(start);
        if (problem) { showError(problem); return; }

        var outgoing = direction() === "outgoing";
        var fd = new FormData();
        fd.append("direction", direction());
        fd.append("doc_type", docTypeEl.value);
        fd.append("summary", el("edSummary").value.trim());
        fd.append("body", el("edBody").value);
        Object.keys(state.selectedTags).forEach(function (id) { fd.append("hashtags", id); });
        if (outgoing) {
            if (rcptMode() === "system") fd.append("target_organization", orgCombo.value);
            else if (corrCombo.value != null) fd.append("correspondent", corrCombo.value);
            else fd.append("correspondent_name", corrName.value.trim());
        }
        state.files.forEach(function (f) { fd.append("files", f, f.name); });

        computeOrders();
        fd.append("steps", JSON.stringify(state.rows.map(function (r) {
            return { profile: r.profile, order: r.order, kind: r.kind, is_strict: r.kind === "approve" && r.strict };
        })));
        var deliveries = [];
        if (!outgoing) {
            Object.keys(state.deliveries).forEach(function (id) {
                deliveries.push({ profile: parseInt(id, 10), purpose: state.deliveries[id] });
            });
        }
        fd.append("deliveries", JSON.stringify(deliveries));
        fd.append("start", start ? "1" : "0");

        setBusy(true);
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
                if (data.success && data.url) { window.location.href = data.url; return; }
                showError(data.message || tr("Something went wrong."));
                setBusy(false);
            })
            .catch(function () {
                showError(tr("Something went wrong."));
                setBusy(false);
            });
    }

    form.addEventListener("keydown", function (e) {
        if (e.key === "Enter" && e.target.tagName === "INPUT" && e.target.type !== "checkbox" && e.target.type !== "radio") e.preventDefault();
    });
    form.addEventListener("submit", function (e) { e.preventDefault(); submit(true); });
    saveBtn.addEventListener("click", function () { submit(false); });

    applyDirection();
    applyRcptMode();
    renderRoute();
    loadLookups();
})();
