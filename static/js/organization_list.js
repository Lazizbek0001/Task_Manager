function closeAllOrganizationMenus() {
    document.querySelectorAll(".organization-action-menu.open").forEach(menu => {
        menu.classList.remove("open");
    });

    document.querySelectorAll(".organization-dots-btn[aria-expanded='true']").forEach(button => {
        button.setAttribute("aria-expanded", "false");
    });
}

function toggleOrganizationMenu(button) {
    const wrap = button.closest(".organization-action-wrap");

    if (!wrap) {
        return;
    }

    const menu = wrap.querySelector("[data-menu]");

    if (!menu) {
        return;
    }

    const isOpen = menu.classList.contains("open");

    closeAllOrganizationMenus();

    if (!isOpen) {
        menu.classList.add("open");
        button.setAttribute("aria-expanded", "true");
    }
}

document.querySelectorAll("[data-menu-button]").forEach(button => {
    button.addEventListener("click", function (event) {
        event.stopPropagation();
        toggleOrganizationMenu(button);
    });
});

document.querySelectorAll("[data-menu]").forEach(menu => {
    menu.addEventListener("click", function (event) {
        event.stopPropagation();
    });
});

document.querySelectorAll(".organization-delete-form").forEach(form => {
    form.addEventListener("submit", function (event) {
        const confirmed = confirm(t("Delete this organization?"));

        if (!confirmed) {
            event.preventDefault();
        }

        closeAllOrganizationMenus();
    });
});

document.addEventListener("click", closeAllOrganizationMenus);

document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") {
        closeAllOrganizationMenus();
    }
});