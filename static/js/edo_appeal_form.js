(function () {
    "use strict";

    var root = document.getElementById("edoForm");
    var form = document.getElementById("edoAppealForm");
    if (!root || !form) return;

    var MAX_BYTES = (parseInt(root.dataset.maxMb, 10) || 20) * 1024 * 1024;
    var ALLOWED = ["pdf", "doc", "docx", "xls", "xlsx", "odt", "ods", "rtf", "txt", "jpg", "jpeg", "png"];
    var tr = window.t || function (s) { return s; };
    var el = function (id) { return document.getElementById(id); };

    var dropEl = el("edDrop"), filesInput = el("edFiles"), fileListEl = el("edFileList");
    var submitBtn = el("edSubmit"), errBox = el("edoFormError"), errText = el("edoFormErrorText");
    var pinEl = el("apPin");
    var files = [];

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
    function pad(n) { return (n < 10 ? "0" : "") + n; }

    /* ---------- answer deadline ---------- */
    (function () {
        var days = parseInt(root.dataset.dueDays, 10) || 0;
        var d = new Date();
        d.setDate(d.getDate() + days);
        el("apDeadlineDate").textContent = pad(d.getDate()) + "." + pad(d.getMonth() + 1) + "." + d.getFullYear();
    })();

    /* ---------- PINFL mask: digits only, grouped 3-3-4-4, max 14 ---------- */
    pinEl.addEventListener("input", function () {
        var digits = pinEl.value.replace(/\D/g, "").slice(0, 14);
        var parts = [digits.slice(0, 3), digits.slice(3, 6), digits.slice(6, 10), digits.slice(10, 14)];
        pinEl.value = parts.filter(Boolean).join(" ");
    });

    /* ---------- files ---------- */
    function fileProblem(f) {
        if (!f.size) return tr("File is empty.");
        if (f.size > MAX_BYTES) return tr("File is too large. Maximum size: 20 MB.");
        if (ALLOWED.indexOf(ext(f.name)) === -1) return tr("This file type is not allowed.");
        return "";
    }
    function addFiles(list) {
        Array.prototype.forEach.call(list, function (f) {
            var dup = files.some(function (x) { return x.name === f.name && x.size === f.size && x.lastModified === f.lastModified; });
            if (!dup) files.push(f);
        });
        renderFiles();
    }
    function renderFiles() {
        fileListEl.innerHTML = "";
        files.forEach(function (f, index) {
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
                files.splice(index, 1);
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
        if (!el("apName").value.trim()) { el("apName").focus(); return tr("Applicant name is required."); }
        var pin = pinEl.value.replace(/\s/g, "");
        if (pin && !/^\d{14}$/.test(pin)) { pinEl.focus(); return tr("PINFL must contain 14 digits."); }
        var mail = el("apEmail").value.trim();
        if (mail && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(mail)) { el("apEmail").focus(); return tr("Invalid e-mail."); }
        if (!el("apSummary").value.trim()) { el("apSummary").focus(); return tr("Summary is required."); }
        for (var i = 0; i < files.length; i++) {
            var p = fileProblem(files[i]);
            if (p) return files[i].name + ": " + p;
        }
        return "";
    }

    function done() { submitBtn.disabled = false; submitBtn.removeAttribute("aria-busy"); }

    form.addEventListener("submit", function (e) {
        e.preventDefault();
        clearError();
        var problem = validate();
        if (problem) { showError(problem); return; }

        var fd = new FormData();
        fd.append("applicant_full_name", el("apName").value.trim());
        fd.append("applicant_pin", pinEl.value.replace(/\s/g, ""));
        fd.append("phone", el("apPhone").value.trim());
        fd.append("email", el("apEmail").value.trim());
        fd.append("address", el("apAddress").value.trim());
        fd.append("appeal_type", el("apType").value);
        fd.append("channel", el("apChannel").value);
        fd.append("summary", el("apSummary").value.trim());
        fd.append("body", el("apBody").value);
        files.forEach(function (f) { fd.append("files", f, f.name); });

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
                if (data.success && data.url) { window.location.href = data.url; return; }
                showError(data.message || tr("Something went wrong."));
                done();
            })
            .catch(function () { showError(tr("Something went wrong.")); done(); });
    });
})();
