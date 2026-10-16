/* Approval route and signing on the document detail page:
   decide, sign (via window.EdoSigner), refuse to sign, route editor, start / cancel route, accept arrival. */
(function () {
    "use strict";

    var E = window.EdoDetail;
    if (!E) return;
    var root = E.root, tr = E.tr;

    function byId(id) { return document.getElementById(id); }

    function fail(message, button) {
        E.showToast(message || tr("Something went wrong."));
        if (button) button.disabled = false;
    }

    /* Generic submit helper for modal forms. */
    function bind(modalId, buttonId, url, build, validate) {
        var box = byId(modalId);
        if (!box) return;
        var button = byId(buttonId);
        box.querySelector("form").addEventListener("submit", function (e) {
            e.preventDefault();
            var problem = validate ? validate() : "";
            if (problem) { E.modalError(box, problem); return; }
            button.disabled = true;
            E.post(url(), build()).then(function (res) {
                if (res.success) { window.location.reload(); return; }
                E.modalError(box, res.message || tr("Something went wrong."));
                button.disabled = false;
            });
        });
    }

    /* Buttons that post immediately (after an optional confirm). */
    function bindAction(buttonId, url) {
        var button = byId(buttonId);
        if (!button) return;
        button.addEventListener("click", function () {
            var question = button.dataset.confirm;
            if (question && !window.confirm(question)) return;
            button.disabled = true;
            E.post(url, new FormData()).then(function (res) {
                if (res.success) { window.location.reload(); return; }
                fail(res.message, button);
            });
        });
    }

    bindAction("edRouteStartBtn", root.dataset.routeStartUrl);
    bindAction("edRouteCancelBtn", root.dataset.routeCancelUrl);
    bindAction("edArrivalBtn", root.dataset.acceptArrivalUrl);

    /* ---------- decision: approve / approve with remarks / reject ---------- */
    var decisionModal = byId("edDecisionModal");
    var decision = "";
    if (decisionModal) {
        var decisionComment = byId("edDecisionComment");
        var decisionSubmit = byId("edDecisionSubmit");
        var strictWarning = decisionModal.querySelector("[data-strict-warning]");
        var commentReq = decisionModal.querySelector("[data-comment-req]");

        document.addEventListener("click", function (e) {
            var btn = e.target.closest("[data-route-decide]");
            if (!btn) return;
            decision = btn.dataset.routeDecide;
            var needsComment = decision !== "approved";
            decisionModal.querySelector("[data-decision-title]").textContent = btn.dataset.title;
            decisionSubmit.textContent = btn.dataset.submit;
            decisionSubmit.className = decision === "rejected" ? "btn-danger" : "btn-liquid";
            commentReq.hidden = !needsComment;
            strictWarning.hidden = !(decision === "rejected" && decisionModal.dataset.strict === "1");
            decisionComment.required = needsComment;
            E.openModal("edDecisionModal", btn);
            decisionComment.focus();
        });

        bind("edDecisionModal", "edDecisionSubmit",
            function () { return root.dataset.decideUrl; },
            function () {
                var fd = new FormData();
                fd.append("decision", decision);
                fd.append("comment", decisionComment.value.trim());
                return fd;
            },
            function () {
                if (decision !== "approved" && !decisionComment.value.trim()) return tr("A comment is required.");
                return "";
            });
    }

    /* ---------- refuse to sign ---------- */
    bind("edRefuseModal", "edRefuseSubmit",
        function () { return root.dataset.refuseSignUrl; },
        function () {
            var fd = new FormData();
            fd.append("comment", byId("edRefuseComment").value.trim());
            return fd;
        },
        function () {
            return byId("edRefuseComment").value.trim() ? "" : tr("A comment is required.");
        });

    /* ---------- sign ---------- */
    var signBtn = byId("edSignBtn");
    var signModal = byId("edSignModal");
    if (signBtn && signModal) {
        var signChallenge = null;
        var signSubmit = byId("edSignSubmit");
        var slot = signModal.querySelector("[data-sign-slot]");
        var ui = { modal: signModal, slot: slot };

        signBtn.addEventListener("click", function () {
            var signer = window.EdoSigner;
            if (!signer) { E.showToast(tr("Signing is not available.")); return; }
            signBtn.disabled = true;
            fetch(root.dataset.signChallengeUrl, { credentials: "same-origin", headers: { Accept: "application/json" } })
                .then(function (r) { return r.json(); })
                .then(function (data) {
                    signBtn.disabled = false;
                    if (!data.success) { E.showToast(data.message || tr("Something went wrong.")); return; }
                    signChallenge = data.challenge || {};
                    var sha = signChallenge.sha256 || "";
                    signModal.querySelector("[data-sign-file]").textContent = data.file || "—";
                    var hash = signModal.querySelector("[data-sign-hash]");
                    hash.textContent = sha.length > 24 ? sha.slice(0, 12) + "…" + sha.slice(-8) : (sha || "—");
                    hash.title = sha;
                    if (signer.mount) signer.mount(slot, data, ui);
                    E.openModal("edSignModal", signBtn);
                    var first = slot.querySelector("input,select,textarea,button");
                    if (first) first.focus();
                })
                .catch(function () { fail(tr("Something went wrong."), signBtn); });
        });

        signModal.querySelector("form").addEventListener("submit", function (e) {
            e.preventDefault();
            var signer = window.EdoSigner;
            if (!signer || !signChallenge) return;
            signSubmit.disabled = true;
            Promise.resolve()
                .then(function () { return signer.sign(signChallenge, ui); })
                .then(function (fields) {
                    var fd = fields instanceof FormData ? fields : new FormData();
                    if (!(fields instanceof FormData)) {
                        Object.keys(fields || {}).forEach(function (k) { fd.append(k, fields[k]); });
                    }
                    return E.post(root.dataset.signUrl, fd);
                })
                .then(function (res) {
                    if (res.success) { window.location.reload(); return; }
                    E.modalError(signModal, res.message || tr("Something went wrong."));
                    signSubmit.disabled = false;
                    if (signer.reset) signer.reset(ui);
                })
                .catch(function (err) {
                    E.modalError(signModal, (err && err.message) || tr("Something went wrong."));
                    signSubmit.disabled = false;
                });
        });
    }

    /* ---------- route editor ---------- */
    var routeModal = byId("edRouteModal");
    if (!routeModal) return;

    var approversBox = byId("edRouteApprovers");
    var signersBox = byId("edRouteSigners");
    var recipientsBox = byId("edRouteRecipients");
    var preview = byId("edRoutePreview");
    var employees = null;
    var names = {};
    var approvers = [], signers = [], recipients = [];

    /* prefill from the rendered card */
    (function prefill() {
        var prevOrder = null;
        Array.prototype.forEach.call(document.querySelectorAll("#edRouteSteps [data-step-kind]"), function (li) {
            var id = li.dataset.stepProfile;
            names[id] = li.dataset.stepName;
            if (li.dataset.stepKind === "sign") {
                signers.push({ profile: id });
            } else {
                approvers.push({ profile: id, strict: li.dataset.stepStrict === "1", parallel: prevOrder !== null && prevOrder === li.dataset.stepOrder });
                prevOrder = li.dataset.stepOrder;
            }
        });
        Array.prototype.forEach.call(document.querySelectorAll("#edRouteDeliveries [data-delivery-profile]"), function (li) {
            names[li.dataset.deliveryProfile] = li.dataset.deliveryName;
            recipients.push({ profile: li.dataset.deliveryProfile, purpose: li.dataset.deliveryPurpose === "execution" ? "execution" : "info" });
        });
    })();

    function el(tag, className, text) {
        var node = document.createElement(tag);
        if (className) node.className = className;
        if (text) node.textContent = text;
        return node;
    }

    function iconButton(icon, label, handler, disabled) {
        var b = el("button", "icon-btn");
        b.type = "button";
        b.setAttribute("aria-label", label);
        b.title = label;
        b.disabled = !!disabled;
        b.innerHTML = '<i class="fa-solid ' + icon + '"></i>';
        b.addEventListener("click", handler);
        return b;
    }

    function employeeSelect(row, onlySigners, label) {
        var select = el("select", "input-liquid ed-route-emp");
        select.setAttribute("aria-label", label);
        var blank = el("option", "", tr("Choose employee"));
        blank.value = "";
        select.appendChild(blank);
        var seen = {};
        (employees || []).forEach(function (p) {
            if (onlySigners && !p.can_sign && String(p.id) !== String(row.profile)) return;
            seen[p.id] = true;
            var o = el("option", "", p.branch ? p.name + " · " + p.branch : p.name);
            o.value = p.id;
            select.appendChild(o);
        });
        if (row.profile && !seen[row.profile]) {
            var known = el("option", "", names[row.profile] || String(row.profile));
            known.value = row.profile;
            select.appendChild(known);
        }
        select.value = row.profile || "";
        select.addEventListener("change", function () { row.profile = select.value; renderPreview(); });
        return select;
    }

    function move(list, i, delta) {
        var j = i + delta;
        if (j < 0 || j >= list.length) return;
        var t = list[i]; list[i] = list[j]; list[j] = t;
        renderAll();
    }

    function remove(list, i) { list.splice(i, 1); renderAll(); }

    function renderApprovers() {
        approversBox.innerHTML = "";
        if (!approvers.length) approversBox.appendChild(el("p", "ed-empty", tr("No approvers. The document will go straight to signing.")));
        approvers.forEach(function (row, i) {
            var line = el("div", "ed-route-row");
            line.appendChild(employeeSelect(row, false, tr("Approver")));
            var opts = el("div", "ed-route-opts");

            var strict = el("label", "ed-route-check");
            var sc = el("input"); sc.type = "checkbox"; sc.checked = !!row.strict;
            sc.addEventListener("change", function () { row.strict = sc.checked; });
            strict.appendChild(sc); strict.appendChild(el("span", "", tr("Strict")));
            strict.title = tr("A rejection on a strict step stops the whole route.");
            opts.appendChild(strict);

            if (i > 0) {
                var par = el("label", "ed-route-check");
                var pc = el("input"); pc.type = "checkbox"; pc.checked = !!row.parallel;
                pc.addEventListener("change", function () { row.parallel = pc.checked; renderPreview(); });
                par.appendChild(pc); par.appendChild(el("span", "", tr("In parallel with previous")));
                opts.appendChild(par);
            }
            line.appendChild(opts);

            var tools = el("div", "ed-route-tools");
            tools.appendChild(iconButton("fa-arrow-up", tr("Move up"), function () { move(approvers, i, -1); }, i === 0));
            tools.appendChild(iconButton("fa-arrow-down", tr("Move down"), function () { move(approvers, i, 1); }, i === approvers.length - 1));
            tools.appendChild(iconButton("fa-trash", tr("Remove"), function () { remove(approvers, i); }));
            line.appendChild(tools);
            approversBox.appendChild(line);
        });
    }

    function renderSigners() {
        signersBox.innerHTML = "";
        if (!signers.length) signersBox.appendChild(el("p", "ed-empty", tr("No signers yet.")));
        signers.forEach(function (row, i) {
            var line = el("div", "ed-route-row");
            line.appendChild(employeeSelect(row, true, tr("Signer")));
            var tools = el("div", "ed-route-tools");
            tools.appendChild(iconButton("fa-trash", tr("Remove"), function () { remove(signers, i); }));
            line.appendChild(tools);
            signersBox.appendChild(line);
        });
    }

    function renderRecipients() {
        if (!recipientsBox) return;
        recipientsBox.innerHTML = "";
        if (!recipients.length) recipientsBox.appendChild(el("p", "ed-empty", tr("No planned recipients.")));
        recipients.forEach(function (row, i) {
            var line = el("div", "ed-route-row");
            line.appendChild(employeeSelect(row, false, tr("Recipient")));
            var purpose = el("select", "input-liquid ed-route-purpose");
            purpose.setAttribute("aria-label", tr("Purpose"));
            [["info", tr("For information")], ["execution", tr("For execution")]].forEach(function (p) {
                var o = el("option", "", p[1]); o.value = p[0]; purpose.appendChild(o);
            });
            purpose.value = row.purpose;
            purpose.addEventListener("change", function () { row.purpose = purpose.value; });
            line.appendChild(purpose);
            var tools = el("div", "ed-route-tools");
            tools.appendChild(iconButton("fa-trash", tr("Remove"), function () { remove(recipients, i); }));
            line.appendChild(tools);
            recipientsBox.appendChild(line);
        });
    }

    function nameOf(id) {
        var found = (employees || []).filter(function (p) { return String(p.id) === String(id); })[0];
        return found ? found.name : (names[id] || "?");
    }

    function buildSteps() {
        var steps = [], stage = 0, first = true;
        approvers.forEach(function (row) {
            if (!row.profile) return;
            if (first || !row.parallel) stage++;
            first = false;
            steps.push({ profile: Number(row.profile), order: stage, kind: "approve", is_strict: !!row.strict });
        });
        signers.forEach(function (row) {
            if (!row.profile) return;
            steps.push({ profile: Number(row.profile), order: 1, kind: "sign", is_strict: false });
        });
        return steps;
    }

    function renderPreview() {
        preview.innerHTML = "";
        var steps = buildSteps();
        if (!steps.length) { preview.appendChild(el("li", "ed-empty", tr("No route steps yet."))); return; }
        var stages = {}, order = [];
        steps.forEach(function (s) {
            var key = s.kind === "sign" ? "sign" : "a" + s.order;
            if (!stages[key]) { stages[key] = { title: s.kind === "sign" ? tr("Signing") : tr("Stage") + " " + s.order, people: [] }; order.push(key); }
            stages[key].people.push(nameOf(s.profile) + (s.is_strict ? " (" + tr("Strict").toLowerCase() + ")" : ""));
        });
        order.forEach(function (key) {
            var li = el("li", "ed-route-stage" + (key === "sign" ? " is-sign" : ""));
            li.appendChild(el("b", "", stages[key].title));
            li.appendChild(el("span", "", stages[key].people.join(", ")));
            preview.appendChild(li);
        });
    }

    function renderAll() {
        renderApprovers();
        renderSigners();
        renderRecipients();
        renderPreview();
    }

    function ensureEmployees() {
        if (employees !== null) return;
        fetch(root.dataset.lookupsUrl, { credentials: "same-origin", headers: { Accept: "application/json" } })
            .then(function (r) { return r.json(); })
            .then(function (data) { employees = data.employees || []; renderAll(); })
            .catch(function () {
                employees = [];
                renderAll();
                E.modalError(routeModal, tr("Could not load data."));
            });
    }

    document.addEventListener("click", function (e) {
        if (e.target.closest('[data-open-modal="edRouteModal"]')) { renderAll(); ensureEmployees(); }
    });
    byId("edRouteAddApprover").addEventListener("click", function () { approvers.push({ profile: "", strict: false, parallel: false }); renderAll(); });
    byId("edRouteAddSigner").addEventListener("click", function () { signers.push({ profile: "" }); renderAll(); });
    var addRecipient = byId("edRouteAddRecipient");
    if (addRecipient) addRecipient.addEventListener("click", function () { recipients.push({ profile: "", purpose: "info" }); renderAll(); });

    bind("edRouteModal", "edRouteSubmit",
        function () { return root.dataset.routeSetUrl; },
        function () {
            var fd = new FormData();
            fd.append("steps", JSON.stringify(buildSteps()));
            fd.append("deliveries", JSON.stringify(recipients.filter(function (r) { return r.profile; })
                .map(function (r) { return { profile: Number(r.profile), purpose: r.purpose }; })));
            return fd;
        },
        function () {
            var rows = approvers.concat(signers, recipients);
            if (rows.some(function (r) { return !r.profile; })) return tr("Choose an employee in every row or remove empty rows.");
            if (!signers.length) return tr("Add at least one signer to the route.");
            return "";
        });
})();
