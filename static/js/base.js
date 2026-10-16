(function () {
    const body = document.body;
    const sidebar = document.getElementById('sidebar');
    const backdrop = document.getElementById('mobileBackdrop');
    const hamburger = document.getElementById('hamburgerBtn');
    const collapseBtn = document.getElementById('collapseBtn');
    const dropdownBtn = document.getElementById('dropdownBtn');
    const dropdownMenu = document.getElementById('dropdownMenu');

    const SIDEBAR_KEY = 'taskManagerSidebarCollapsed';

    function isDesktop() {
        return window.matchMedia('(min-width: 1180px)').matches;
    }

    function openSidebar() {
        sidebar && sidebar.classList.add('open');
        backdrop && backdrop.classList.add('open');
        body.classList.add('sidebar-locked');
        hamburger && hamburger.setAttribute('aria-expanded', 'true');
    }

    function closeSidebar() {
        sidebar && sidebar.classList.remove('open');
        backdrop && backdrop.classList.remove('open');
        body.classList.remove('sidebar-locked');
        hamburger && hamburger.setAttribute('aria-expanded', 'false');
    }

    function closeDropdown() {
        dropdownMenu && dropdownMenu.classList.remove('open');
        dropdownBtn && dropdownBtn.setAttribute('aria-expanded', 'false');
    }

    function toggleDropdown(event) {
        event.stopPropagation();

        if (!dropdownMenu || !dropdownBtn) {
            return;
        }

        const isOpen = dropdownMenu.classList.toggle('open');
        dropdownBtn.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
    }

    function applyStoredSidebarState() {
        if (!isDesktop()) {
            body.classList.remove('sidebar-collapsed');
            return;
        }

        if (localStorage.getItem(SIDEBAR_KEY) === '1') {
            body.classList.add('sidebar-collapsed');
        }
    }

    if (hamburger) {
        hamburger.addEventListener('click', function () {
            if (sidebar && sidebar.classList.contains('open')) {
                closeSidebar();
            } else {
                openSidebar();
            }
        });
    }

    if (backdrop) {
        backdrop.addEventListener('click', closeSidebar);
    }

    if (collapseBtn) {
        collapseBtn.addEventListener('click', function () {
            if (!isDesktop()) {
                if (sidebar && sidebar.classList.contains('open')) {
                    closeSidebar();
                } else {
                    openSidebar();
                }

                return;
            }

            body.classList.toggle('sidebar-collapsed');
            localStorage.setItem(
                SIDEBAR_KEY,
                body.classList.contains('sidebar-collapsed') ? '1' : '0'
            );
        });
    }

    if (dropdownBtn && dropdownMenu) {
        dropdownBtn.addEventListener('click', toggleDropdown);

        dropdownMenu.addEventListener('click', function (event) {
            event.stopPropagation();
        });
    }

    document.addEventListener('click', closeDropdown);

    document.addEventListener('keydown', function (event) {
        if (event.key === 'Escape') {
            closeDropdown();
            closeSidebar();
        }
    });

    document.querySelectorAll('.sidebar-link').forEach(function (link) {
        try {
            const linkUrl = new URL(link.href, window.location.origin);
            const currentPath = window.location.pathname.replace(/\/$/, '');
            const linkPath = linkUrl.pathname.replace(/\/$/, '');

            if (
                linkPath === currentPath ||
                (linkPath !== '' && currentPath.startsWith(linkPath + '/'))
            ) {
                link.classList.add('active');
            }
        } catch (error) {
            // Ignore invalid URLs.
        }
    });

    document.querySelectorAll('.sidebar-link').forEach(function (link) {
        link.addEventListener('click', function () {
            if (!isDesktop()) {
                closeSidebar();
            }
        });
    });

    document.querySelectorAll('input[type="password"]').forEach(function (input) {
        const wrap = document.createElement('span');
        wrap.className = 'password-field';
        input.parentNode.insertBefore(wrap, input);
        wrap.appendChild(input);

        const toggle = document.createElement('button');
        toggle.type = 'button';
        toggle.className = 'password-toggle';
        toggle.innerHTML = '<i class="fa-solid fa-eye"></i>';
        toggle.setAttribute('aria-label', t('Show password'));
        toggle.setAttribute('aria-pressed', 'false');
        wrap.appendChild(toggle);

        toggle.addEventListener('click', function () {
            const show = input.type === 'password';
            input.type = show ? 'text' : 'password';
            toggle.innerHTML = show ? '<i class="fa-solid fa-eye-slash"></i>' : '<i class="fa-solid fa-eye"></i>';
            toggle.setAttribute('aria-label', show ? t('Hide password') : t('Show password'));
            toggle.setAttribute('aria-pressed', show ? 'true' : 'false');
            input.focus();
        });
    });

    applyStoredSidebarState();

    window.addEventListener('resize', function () {
        if (isDesktop()) {
            closeSidebar();
        }

        applyStoredSidebarState();
    });
})();