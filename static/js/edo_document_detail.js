(function () {
    "use strict";

    var root = document.getElementById("edoDetail");
    if (!root) return;

    var tr = window.t || function (s) { return s; };
    var MAX_BYTES = 20 * 1024 * 1024;
    var ALLOWED = ["pdf", "doc", "docx", "xls", "xlsx", "odt", "ods", "rtf", "txt", "jpg", "jpeg", "png"];
    var toast = document.getElementById("edToast");

    function getCookie(name) {
        var m = document.cookie.match(new RegExp("(?:^|; )" + name + "=([^;]*)"));
        return m ? decodeURIComponent(m[1]) : "";
    }

    function showToast(msg) {
        toast.textContent = msg;
        toast.classList.add("is-visible");
        toast.scrollIntoView({ behavior: "smooth", block: "center" });
    }

    function post(url, fd) {
        return fetch(url, {
            method: "POST",
            body: fd,
            credentials: "same-origin",
            headers: { "X-CSRFToken": getCookie("csrftoken"), Accept: "application/json" }
        }).then(function (r) {
            return r.json().catch(function () { return { success: false, message: tr("Something went wrong.") }; });
        }).catch(function () {
            return { success: false, message: tr("Something went wrong.") };
        });
    }

    /* ---------- modals ---------- */
    var opener = null;
    var FOCUSABLE = 'a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])';

    function openModal(id, trigger) {
        var m = document.getElementById(id);
        if (!m) return;
        opener = trigger || null;
        m.hidden = false;
        m.classList.add("is-open");
        document.body.classList.add("sidebar-locked");
        var first = m.querySelector("input:not([type=hidden]),textarea,select,button");
        if (first) first.focus();
        if (id === "edSendModal") ensureEmployees();
    }

    function closeModal(m) {
        m.classList.remove("is-open");
        m.hidden = true;
        document.body.classList.remove("sidebar-locked");
        var err = m.querySelector("[data-modal-error]");
        if (err) { err.classList.remove("is-visible"); err.textContent = ""; }
        if (opener) opener.focus();
    }

    function openModalEl() { return document.querySelector(".ed-modal.is-open"); }

    document.addEventListener("click", function (e) {
        var o = e.target.closest("[data-open-modal]");
        if (o) { openModal(o.dataset.openModal, o); return; }
        var c = e.target.closest("[data-close-modal]");
        if (c) { closeModal(c.closest(".ed-modal")); return; }
        if (e.target.classList && e.target.classList.contains("ed-modal")) closeModal(e.target);
    });

    document.addEventListener("keydown", function (e) {
        var m = openModalEl();
        if (!m) return;
        if (e.key === "Escape") { e.preventDefault(); closeModal(m); return; }
        if (e.key === "Tab") {
            var items = Array.prototype.filter.call(m.querySelectorAll(FOCUSABLE), function (n) { return n.offsetParent !== null; });
            if (!items.length) return;
            var first = items[0], last = items[items.length - 1];
            if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
            else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
        }
    });

    function modalError(m, msg) {
        var err = m.querySelector("[data-modal-error]");
        err.textContent = msg;
        err.classList.add("is-visible");
    }

    function submitModal(modalId, btnId, build, validate) {
        var m = document.getElementById(modalId);
        if (!m) return;
        var btn = document.getElementById(btnId);
        m.querySelector("form").addEventListener("submit", function (e) {
            e.preventDefault();
            var problem = validate ? validate() : "";
            if (problem) { modalError(m, problem); return; }
            btn.disabled = true;
            post(build.url, build.data()).then(function (res) {
                if (res.success) { window.location.reload(); return; }
                modalError(m, res.message || tr("Something went wrong."));
                btn.disabled = false;
            });
        });
    }

    /* ---------- acknowledge ---------- */
    var ack = document.getElementById("edAckBtn");
    if (ack) {
        ack.addEventListener("click", function () {
            ack.disabled = true;
            post(root.dataset.ackUrl, new FormData()).then(function (res) {
                if (res.success) { window.location.reload(); return; }
                showToast(res.message || tr("Something went wrong."));
                ack.disabled = false;
            });
        });
    }

    /* ---------- send ---------- */
    var employees = null, selected = {};
    var sendSearch = document.getElementById("edSendSearch");
    var sendList = document.getElementById("edSendList");
    var sendPicked = document.getElementById("edSendPicked");

    function renderEmployees() {
        if (!sendList) return;
        var q = sendSearch.value.trim().toLowerCase();
        sendList.innerHTML = "";
        var shown = 0;
        (employees || []).forEach(function (p) {
            if (q && (p.name + " " + p.branch).toLowerCase().indexOf(q) === -1) return;
            shown++;
            var label = document.createElement("label");
            label.className = "ed-pick";
            var cb = document.createElement("input");
            cb.type = "checkbox";
            cb.checked = !!selected[p.id];
            cb.addEventListener("change", function () {
                if (cb.checked) selected[p.id] = true; else delete selected[p.id];
                var n = Object.keys(selected).length;
                sendPicked.textContent = n ? tr("Selected:") + " " + n : "";
            });
            var name = document.createElement("span");
            name.textContent = p.name;
            label.appendChild(cb); label.appendChild(name);
            if (p.branch) {
                var br = document.createElement("small");
                br.textContent = p.branch;
                label.appendChild(br);
            }
            sendList.appendChild(label);
        });
        if (!shown) {
            var empty = document.createElement("div");
            empty.className = "ed-picker-empty";
            empty.textContent = employees === null ? tr("Loading...") : tr("Nothing found.");
            sendList.appendChild(empty);
        }
    }

    function ensureEmployees() {
        if (employees !== null || !sendList) return;
        renderEmployees();
        fetch(root.dataset.lookupsUrl, { credentials: "same-origin", headers: { Accept: "application/json" } })
            .then(function (r) { return r.json(); })
            .then(function (data) { employees = data.employees || []; renderEmployees(); })
            .catch(function () {
                employees = [];
                renderEmployees();
                modalError(document.getElementById("edSendModal"), tr("Could not load data."));
            });
    }

    if (sendSearch) sendSearch.addEventListener("input", renderEmployees);

    submitModal("edSendModal", "edSendSubmit", {
        url: root.dataset.sendUrl,
        data: function () {
            var fd = new FormData();
            Object.keys(selected).forEach(function (id) { fd.append("profiles", id); });
            fd.append("purpose", document.getElementById("edSendPurpose").value);
            return fd;
        }
    }, function () {
        return Object.keys(selected).length ? "" : tr("Choose at least one employee.");
    });

    /* ---------- add files ---------- */
    var addFiles = document.getElementById("edAddFiles");
    submitModal("edFilesModal", "edFilesSubmit", {
        url: root.dataset.filesUrl,
        data: function () {
            var fd = new FormData();
            Array.prototype.forEach.call(addFiles.files, function (f) { fd.append("files", f, f.name); });
            return fd;
        }
    }, function () {
        if (!addFiles.files.length) return tr("Choose a file.");
        for (var i = 0; i < addFiles.files.length; i++) {
            var f = addFiles.files[i];
            var dot = f.name.lastIndexOf(".");
            var ext = dot < 0 ? "" : f.name.slice(dot + 1).toLowerCase();
            if (!f.size) return f.name + ": " + tr("File is empty.");
            if (f.size > MAX_BYTES) return f.name + ": " + tr("File is too large. Maximum size: 20 MB.");
            if (ALLOWED.indexOf(ext) === -1) return f.name + ": " + tr("This file type is not allowed.");
        }
        return "";
    });

    /* ---------- shared helpers for other page scripts (resolutions) ---------- */
    window.EdoDetail = {
        root: root, tr: tr, post: post, openModal: openModal, closeModal: closeModal,
        modalError: modalError, showToast: showToast
    };

    /* ---------- cancel ---------- */
    submitModal("edCancelModal", "edCancelSubmit", {
        url: root.dataset.cancelUrl,
        data: function () {
            var fd = new FormData();
            fd.append("reason", document.getElementById("edCancelReason").value.trim());
            return fd;
        }
    });
})();
