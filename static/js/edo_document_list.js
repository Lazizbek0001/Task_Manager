(function () {
    const root = document.getElementById('edoList');
    if (!root) return;

    const box = root.dataset.box;
    const apiUrl = root.dataset.apiUrl;
    const lookupsUrl = root.dataset.lookupsUrl;

    const EXEC = {
        in_progress: { label: t('In progress') },
        overdue: { label: t('Overdue'), tone: 'danger' },
        on_review: { label: t('On review'), tone: 'warning' },
        completed: { label: t('Completed'), tone: 'success' },
        completed_late: { label: t('Completed late'), tone: 'warning' },
        rework: { label: t('Sent for rework'), tone: 'warning' },
    };
    function build(keys, extra) {
        return keys.map(function (key) {
            const def = EXEC[key] || extra[key];
            return { key: key, label: def.label, tone: def.tone };
        });
    }
    const EXTRA = {
        all: { label: t('All') },
        unseen: { label: t('Unseen'), tone: 'warning' },
        execution: { label: t('For execution') },
        co_execution: { label: t('Co-execution') },
        info: { label: t('For information') },
        acknowledged: { label: t('Acknowledged'), tone: 'success' },
        cancelled: { label: t('Cancelled') },
        incoming: { label: t('Incoming') },
        outgoing: { label: t('Outgoing') },
        internal: { label: t('Internal') },
        awaiting_resolution: { label: t('Awaiting resolution'), tone: 'warning' },
        pending: { label: t('Pending'), tone: 'warning' },
        approved: { label: t('Approved'), tone: 'success' },
        approved_with_remarks: { label: t('Approved with remarks'), tone: 'warning' },
        rejected: { label: t('Rejected'), tone: 'danger' },
        strict: { label: t('Strict') },
        signed: { label: t('Signed'), tone: 'success' },
        draft: { label: t('Draft') },
        on_approval: { label: t('On approval'), tone: 'warning' },
        on_signing: { label: t('On signing'), tone: 'warning' },
        sent: { label: t('Sent'), tone: 'success' },
        due_1: { label: t('Due in 1 day'), tone: 'danger' },
        due_2: { label: t('Due in 2 days'), tone: 'warning' },
        due_3: { label: t('Due in 3 days'), tone: 'warning' },
    };
    const STEP_TONES = {
        pending: 'is-warning', approved: 'is-success', signed: 'is-success',
        approved_with_remarks: 'is-warning', rejected: 'is-danger', cancelled: '',
    };
    const DEFAULT_TAB = { approvals: 'pending', signing: 'pending' };
    const TAB_KEYS = {
        incoming: ['all', 'unseen', 'in_progress', 'overdue', 'on_review', 'completed', 'completed_late', 'rework', 'execution', 'co_execution', 'info', 'acknowledged', 'cancelled'],
        control: ['all', 'in_progress', 'overdue', 'on_review', 'completed', 'completed_late', 'rework'],
        approvals: ['pending', 'approved', 'approved_with_remarks', 'rejected', 'strict', 'cancelled', 'all'],
        signing: ['pending', 'signed', 'rejected', 'all'],
        outgoing: ['all', 'draft', 'on_approval', 'on_signing', 'sent', 'cancelled'],
        awaiting: ['all'],
        appeals: ['all', 'awaiting_resolution', 'due_1', 'due_2', 'due_3', 'in_progress', 'overdue', 'on_review', 'completed', 'completed_late', 'rework'],
        documents: ['all', 'incoming', 'outgoing', 'internal', 'awaiting_resolution', 'in_progress', 'overdue', 'on_review', 'completed', 'completed_late', 'rework', 'cancelled'],
    };
    const tabs = build(TAB_KEYS[box] || TAB_KEYS.documents, EXTRA);
    const FILTERS = ['reg', 'out', 'q', 'doc_type', 'correspondent', 'hashtag', 'date_from', 'date_to'];

    const tabsEl = document.getElementById('edoTabs');
    const itemsEl = document.getElementById('edoItems');
    const messageEl = document.getElementById('edoMessage');
    const pagerEl = document.getElementById('edoPager');
    const pagerInfo = document.getElementById('edoPagerInfo');
    const perPageEl = document.getElementById('edoPerPage');
    const prevBtn = document.getElementById('edoPrev');
    const nextBtn = document.getElementById('edoNext');
    const form = document.getElementById('edoSearchForm');
    const panel = document.getElementById('edoSearchPanel');
    const toggle = document.getElementById('edoSearchToggle');

    const defaultTab = DEFAULT_TAB[box] || 'all';
    const state = { tab: defaultTab, page: 1, perPage: '20', filters: {} };
    let counts = {};
    let requestId = 0;

    function esc(v) {
        return String(v == null ? '' : v)
            .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
            .replaceAll('"', '&quot;').replaceAll("'", '&#039;');
    }

    function readUrl() {
        const p = new URLSearchParams(window.location.search);
        const tab = p.get('tab');
        if (tab && tabs.some(function (x) { return x.key === tab; })) state.tab = tab;
        state.page = Math.max(1, parseInt(p.get('page'), 10) || 1);
        if (['10', '20', '50'].indexOf(p.get('per_page')) !== -1) state.perPage = p.get('per_page');
        FILTERS.forEach(function (k) { if (p.get(k)) state.filters[k] = p.get(k); });
    }

    function writeUrl() {
        const p = new URLSearchParams();
        if (state.tab !== defaultTab) p.set('tab', state.tab);
        if (state.page > 1) p.set('page', state.page);
        if (state.perPage !== '20') p.set('per_page', state.perPage);
        Object.keys(state.filters).forEach(function (k) { if (state.filters[k]) p.set(k, state.filters[k]); });
        const qs = p.toString();
        history.replaceState(null, '', window.location.pathname + (qs ? '?' + qs : ''));
    }

    function fillForm() {
        FILTERS.forEach(function (k) {
            const el = form.elements[k];
            if (el) el.value = state.filters[k] || '';
        });
        perPageEl.value = state.perPage;
    }

    function readForm() {
        state.filters = {};
        FILTERS.forEach(function (k) {
            const el = form.elements[k];
            if (el && el.value.trim()) state.filters[k] = el.value.trim();
        });
    }

    function renderTabs() {
        window.renderStatusTabs(tabsEl, tabs, counts, state.tab, function (key) {
            state.tab = key;
            state.page = 1;
            load();
        });
    }

    function showMessage(text, isError) {
        messageEl.textContent = text;
        messageEl.classList.toggle('is-error', !!isError);
        messageEl.hidden = false;
    }

    function card(item) {
        const cancelled = item.status === 'cancelled';
        const classes = ['edo-card'];
        if (item.unseen) classes.push('is-unseen');
        if (cancelled) classes.push('is-cancelled');

        const badges = [];
        if (item.doc_type) badges.push('<span class="badge">' + esc(item.doc_type) + '</span>');
        if (item.purpose_display) badges.push('<span class="badge">' + esc(item.purpose_display) + '</span>');
        if (item.execution_status && item.execution_status !== 'none') {
            badges.push('<span class="badge is-warning">' + esc(item.execution_display) + '</span>');
        }
        const stepBox = box === 'approvals' || box === 'signing';
        if (stepBox && item.step_status) {
            badges.unshift('<span class="badge ' + (STEP_TONES[item.step_status] || '') + '">' + esc(item.step_status_display) + '</span>');
            if (item.is_strict) {
                badges.push('<span class="badge is-danger"><i class="fa-solid fa-lock"></i> ' + esc(t('Strict')) + '</span>');
            }
        }
        if ((box === 'outgoing' && item.reg_code) || (cancelled && !stepBox)) {
            const tone = { on_approval: 'is-warning', on_signing: 'is-warning', sent: 'is-success', registered: 'is-success' }[item.status] || '';
            badges.push('<span class="badge ' + tone + '">' + esc(item.status_display) + '</span>');
        }
        if (item.control_due_date) {
            badges.push('<span class="edo-deadline"><i class="fa-regular fa-clock"></i> ' +
                esc(t('Deadline')) + ': ' + esc(item.control_due_date) + '</span>');
        }

        const isAppeal = box === 'appeals' && item.applicant !== undefined;
        if (isAppeal) {
            if (item.appeal_type_display) badges.unshift('<span class="badge">' + esc(item.appeal_type_display) + '</span>');
            if (item.channel_display) badges.splice(1, 0, '<span class="badge">' + esc(item.channel_display) + '</span>');
            if (item.legal_due_date) {
                badges.push('<span class="edo-deadline"><i class="fa-regular fa-clock"></i> ' +
                    esc(t('Answer due')) + ': ' + esc(item.legal_due_date) + '</span>');
            }
        }
        const dates = [];
        if (stepBox && item.activated_at) dates.push('<span class="edo-deadline">' + esc(t('Received')) + ': ' + esc(item.activated_at) + '</span>');
        if (stepBox && item.decided_at) dates.push('<span class="edo-deadline">' + esc(t('Decided')) + ': ' + esc(item.decided_at) + '</span>');
        const regLabel = item.reg_code
            ? esc(item.reg_code)
            : '<span class="edo-draft">' + esc(item.status_display || t('Draft')) + '</span>';

        return '<a class="' + classes.join(' ') + '" href="' + esc(item.url) + '">' +
            '<div class="edo-card-top">' +
                '<span class="edo-reg">' + (item.unseen ? '<span class="edo-dot"></span>' : '') +
                    regLabel +
                    (item.acknowledged ? ' <i class="fa-solid fa-check edo-ack"></i>' : '') + '</span>' +
                '<span class="edo-date">' + esc(item.reg_date) + '</span>' +
            '</div>' +
            (isAppeal
                ? '<div class="edo-applicant">' + esc(item.applicant) +
                    (item.applicant_pin ? ' <span class="edo-pin">' + esc(item.applicant_pin) + '</span>' : '') + '</div>'
                : '<div class="edo-who">' + esc(item.correspondent || item.direction_display) + '</div>') +
            (item.summary ? '<p class="edo-summary">' + esc(item.summary) + '</p>' : '') +
            '<div class="edo-meta">' + badges.join('') + dates.join('') + '</div>' +
        '</a>';
    }

    function renderPager(p) {
        if (!p || !p.total_items) { pagerEl.hidden = true; return; }
        pagerEl.hidden = false;
        pagerInfo.textContent = t('Showing') + ' ' + p.start + '–' + p.end + ' ' + t('of') + ' ' + p.total_items;
        prevBtn.disabled = !p.has_prev;
        nextBtn.disabled = !p.has_next;
    }

    async function load() {
        const id = ++requestId;
        writeUrl();
        renderTabs();
        itemsEl.innerHTML = '';
        pagerEl.hidden = true;
        showMessage(t('Loading...'), false);

        const params = new URLSearchParams({ box: box, tab: state.tab, page: state.page, per_page: state.perPage });
        Object.keys(state.filters).forEach(function (k) { params.set(k, state.filters[k]); });

        try {
            const response = await fetch(apiUrl + '?' + params.toString(), { headers: { 'X-Requested-With': 'XMLHttpRequest' } });
            let data = null;
            try { data = await response.json(); } catch (e) { data = null; }
            if (id !== requestId) return;
            if (!response.ok || !data || !data.success) {
                showMessage((data && data.message) || t('Failed to load documents.'), true);
                return;
            }
            counts = data.tab_counts || {};
            renderTabs();
            if (!data.items.length) {
                showMessage(t('No documents found.'), false);
                return;
            }
            messageEl.hidden = true;
            itemsEl.innerHTML = data.items.map(card).join('');
            renderPager(data.pagination);
        } catch (e) {
            if (id !== requestId) return;
            showMessage(t('Failed to load documents.'), true);
        }
    }

    function fillSelect(name, rows) {
        const el = form.elements[name];
        if (!el) return;
        (rows || []).forEach(function (r) {
            const o = document.createElement('option');
            o.value = r.id;
            o.textContent = r.name;
            el.appendChild(o);
        });
        el.value = state.filters[name] || '';
    }

    async function loadLookups() {
        try {
            const response = await fetch(lookupsUrl);
            const data = await response.json();
            if (!data || data.success === false) return;
            fillSelect('doc_type', data.doc_types);
            fillSelect('correspondent', data.correspondents);
            fillSelect('hashtag', data.hashtags);
        } catch (e) { /* filters just stay empty */ }
    }

    form.addEventListener('submit', function (e) {
        e.preventDefault();
        readForm();
        state.page = 1;
        load();
    });
    document.getElementById('edoClear').addEventListener('click', function () {
        form.reset();
        state.filters = {};
        state.page = 1;
        load();
    });
    perPageEl.addEventListener('change', function () {
        state.perPage = perPageEl.value;
        state.page = 1;
        load();
    });
    prevBtn.addEventListener('click', function () { if (state.page > 1) { state.page--; load(); } });
    nextBtn.addEventListener('click', function () { state.page++; load(); });
    toggle.addEventListener('click', function () {
        const open = panel.classList.toggle('is-open');
        toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    });

    readUrl();
    fillForm();
    if (Object.keys(state.filters).length) {
        panel.classList.add('is-open');
        toggle.setAttribute('aria-expanded', 'true');
    }
    loadLookups();
    load();
})();
