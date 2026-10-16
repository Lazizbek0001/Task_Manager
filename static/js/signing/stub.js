/* Front-end signing adapter for the development "stub" backend.

   Contract used by edo_approvals.js (a future eimzo.js must define the same object):
     EdoSigner.client                     backend client id, matches challenge.client
     EdoSigner.mount(slot, challenge, ui) optional; render the backend UI (key picker, password...) into `slot`
     EdoSigner.sign(challenge, ui)        Promise -> object/FormData with the fields POSTed to the sign endpoint
                                          (stub: {password}; E-IMZO would resolve {pkcs7, ...} built from challenge.sha256)
     EdoSigner.reset(ui)                  optional; called after a failed attempt
   `ui` is {modal, slot}. Reject with an Error whose message is shown to the user. */
(function () {
    "use strict";

    var tr = window.t || function (s) { return s; };

    function field(ui) {
        return ui.slot.querySelector('input[name="password"]');
    }

    window.EdoSigner = {
        client: "stub",

        mount: function (slot) {
            slot.innerHTML = "";
            var wrap = document.createElement("div");
            wrap.className = "ed-field";
            var label = document.createElement("label");
            label.className = "ed-label";
            label.setAttribute("for", "edSignPassword");
            label.textContent = tr("Your account password");
            var input = document.createElement("input");
            input.className = "input-liquid";
            input.type = "password";
            input.id = "edSignPassword";
            input.name = "password";
            input.autocomplete = "current-password";
            input.required = true;
            wrap.appendChild(label);
            wrap.appendChild(input);
            slot.appendChild(wrap);
        },

        sign: function (challenge, ui) {
            var input = field(ui);
            if (!input || !input.value) {
                return Promise.reject(new Error(tr("Enter your password.")));
            }
            return Promise.resolve({ password: input.value });
        },

        reset: function (ui) {
            var input = field(ui);
            if (input) { input.value = ""; input.focus(); }
        }
    };
})();
