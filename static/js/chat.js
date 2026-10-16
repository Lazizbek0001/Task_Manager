(function () {
    'use strict';
    var root = document.getElementById('chat');
    if (!root) return;
    var tr = window.t || function (s) { return s; };
    var $ = function (id) { return document.getElementById(id); };
    var urls = {
        conversations: root.dataset.urlConversations,
        direct: root.dataset.urlDirect,
        people: root.dataset.urlPeople,
        messages: function (id) { return root.dataset.urlMessages.replace(/0\/$/, id + '/'); }
    };
    var el = {
        search: $('chatSearch'), people: $('chatPeople'), list: $('chatList'),
        empty: $('chatEmpty'), pane: $('chatPane'), back: $('chatBack'),
        headAvatar: $('chatHeadAvatar'), headName: $('chatHeadName'), headSub: $('chatHeadSub'),
        messages: $('chatMessages'), more: $('chatMore'), msgList: $('chatMessageList'),
        form: $('chatForm'), error: $('chatError'), file: $('chatFile'), fileName: $('chatFileName'),
        fileRemove: $('chatFileRemove'), fileInput: $('chatFileInput'), attach: $('chatAttach'),
        input: $('chatInput'), send: $('chatSend')
    };

    var state = { convs: [], activeId: null, ids: {}, firstId: null, lastId: 0, lastDate: null, sending: false, file: null, loadSeq: 0 };

    function csrf() {
        var m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
        return m ? decodeURIComponent(m[1]) : '';
    }
    function api(url, opts) {
        opts = opts || {};
        opts.credentials = 'same-origin';
        opts.headers = Object.assign({ 'X-Requested-With': 'XMLHttpRequest' }, opts.headers || {});
        if (opts.method && opts.method !== 'GET') opts.headers['X-CSRFToken'] = csrf();
        return fetch(url, opts).then(function (r) {
            return r.json().catch(function () { return { success: false }; }).then(function (d) {
                if (!r.ok && d.success !== false) d.success = false;
                return d;
            });
        });
    }
    function h(tag, cls, text) {
        var n = document.createElement(tag);
        if (cls) n.className = cls;
        if (text != null) n.textContent = text;
        return n;
    }
    function initials(name) {
        var parts = (name || '').trim().split(/\s+/).filter(Boolean);
        return ((parts[0] || '').charAt(0) + (parts[1] || '').charAt(0)).toUpperCase() || '?';
    }
    function avatar(person, name) {
        var a = h('div', 'chat-avatar');
        if (person && person.photo) {
            var img = document.createElement('img');
            img.src = person.photo; img.alt = '';
            a.appendChild(img);
        } else {
            a.textContent = initials(name || (person && person.name));
        }
        return a;
    }
    function sub(person) {
        if (!person) return '';
        return [person.organization, person.branch].filter(Boolean).join(' · ');
    }
    function fmtSize(n) {
        if (n >= 1048576) return (n / 1048576).toFixed(1) + ' MB';
        if (n >= 1024) return Math.round(n / 1024) + ' KB';
        return n + ' B';
    }
    function showError(msg) {
        el.error.textContent = msg || '';
        el.error.hidden = !msg;
    }

    /* ---------- conversation list ---------- */
    function renderList() {
        el.list.textContent = '';
        if (!state.convs.length) {
            el.list.appendChild(h('div', 'chat-note', tr('No chats yet — search for an employee above to start')));
            return;
        }
        state.convs.forEach(function (c) {
            var btn = h('button', 'chat-item' + (c.id === state.activeId ? ' is-active' : ''));
            btn.type = 'button';
            btn.appendChild(avatar(c.person, c.title));
            var body = h('div', 'chat-item-body');
            var top = h('div', 'chat-item-top');
            top.appendChild(h('span', 'chat-item-name', c.title));
            top.appendChild(h('span', 'chat-item-time', c.time));
            var bottom = h('div', 'chat-item-bottom');
            bottom.appendChild(h('span', 'chat-item-preview', (c.preview_mine ? tr('You: ') : '') + (c.preview || '')));
            if (c.unread > 0 && c.id !== state.activeId) bottom.appendChild(h('span', 'chat-badge', c.unread > 99 ? '99+' : String(c.unread)));
            body.appendChild(top); body.appendChild(bottom);
            btn.appendChild(body);
            btn.addEventListener('click', function () { openConversation(c.id, c.person, c.title); });
            el.list.appendChild(btn);
        });
    }
    function loadConversations() {
        return api(urls.conversations).then(function (d) {
            if (!d.success) {
                if (!state.convs.length) { el.list.textContent = ''; el.list.appendChild(h('div', 'chat-note', tr('Could not load chats.'))); }
                return;
            }
            state.convs = d.conversations;
            // the open chat is being read, so it never shows unread
            renderList();
        }).catch(function () {});
    }

    /* ---------- people search ---------- */
    var searchTimer = null, searchSeq = 0;
    function renderPeople(people) {
        el.people.textContent = '';
        if (!people.length) {
            el.people.appendChild(h('div', 'chat-note', tr('No employees found.')));
            return;
        }
        people.forEach(function (p) {
            var btn = h('button', 'chat-item');
            btn.type = 'button';
            btn.appendChild(avatar(p));
            var body = h('div', 'chat-item-body');
            body.appendChild(h('div', 'chat-item-name', p.name));
            body.appendChild(h('div', 'chat-item-sub', sub(p)));
            btn.appendChild(body);
            btn.addEventListener('click', function () { startDirect(p.id); });
            el.people.appendChild(btn);
        });
    }
    el.search.addEventListener('input', function () {
        var q = el.search.value.trim();
        clearTimeout(searchTimer);
        searchSeq++;
        if (q.length < 2) { el.people.hidden = true; el.people.textContent = ''; return; }
        var seq = searchSeq;
        searchTimer = setTimeout(function () {
            api(urls.people + '?q=' + encodeURIComponent(q)).then(function (d) {
                if (seq !== searchSeq || !d.people) return;
                el.people.hidden = false;
                renderPeople(d.people);
            }).catch(function () {});
        }, 250);
    });
    function startDirect(profileId) {
        var body = new FormData();
        body.append('profile', profileId);
        return api(urls.direct, { method: 'POST', body: body }).then(function (d) {
            if (!d.success) return;
            el.search.value = ''; el.people.hidden = true; el.people.textContent = '';
            return loadConversations().then(function () {
                openConversation(d.id, d.person, d.person && d.person.name);
            });
        }).catch(function () {});
    }

    /* ---------- messages ---------- */
    function pad(n) { return ('0' + n).slice(-2); }
    function fmtDate(d) { return pad(d.getDate()) + '.' + pad(d.getMonth() + 1) + '.' + d.getFullYear(); }
    function dateLabel(date) {
        var now = new Date();
        if (date === fmtDate(now)) return tr('Today');
        if (date === fmtDate(new Date(now.getTime() - 86400000))) return tr('Yesterday');
        return date;
    }
    function buildMessage(m) {
        var row = h('div', 'chat-msg' + (m.mine ? ' mine' : ''));
        row.dataset.id = m.id;
        var bubble = h('div', 'chat-bubble');
        if (m.file) {
            var a = h('a', 'chat-attach');
            a.href = m.file.url; a.setAttribute('download', m.file.name);
            a.appendChild(h('i', 'fa-solid fa-file-arrow-down'));
            var info = h('span', 'chat-attach-info');
            info.appendChild(h('span', 'chat-attach-name', m.file.name));
            info.appendChild(h('span', 'chat-attach-size', fmtSize(m.file.size)));
            a.appendChild(info);
            bubble.appendChild(a);
        }
        if (m.body) bubble.appendChild(h('div', 'chat-body', m.body));
        bubble.appendChild(h('div', 'chat-time', m.time));
        row.appendChild(bubble);
        return row;
    }
    function dateSep(date) {
        var s = h('div', 'chat-date');
        s.dataset.date = date;
        s.appendChild(h('span', null, dateLabel(date)));
        return s;
    }
    function nearBottom() {
        var m = el.messages;
        return m.scrollHeight - m.scrollTop - m.clientHeight < 80;
    }
    function appendMessages(list) {
        var stick = nearBottom();
        var added = false;
        list.forEach(function (m) {
            if (state.ids[m.id]) return;
            state.ids[m.id] = true;
            if (m.date !== state.lastDate) { el.msgList.appendChild(dateSep(m.date)); state.lastDate = m.date; }
            el.msgList.appendChild(buildMessage(m));
            if (state.firstId === null || m.id < state.firstId) state.firstId = m.id;
            if (m.id > state.lastId) state.lastId = m.id;
            added = true;
        });
        if (added && stick) el.messages.scrollTop = el.messages.scrollHeight;
        return added;
    }
    function prependMessages(list) {
        var fresh = list.filter(function (m) { return !state.ids[m.id]; });
        if (!fresh.length) return;
        var prevH = el.messages.scrollHeight, prevTop = el.messages.scrollTop;
        var frag = document.createDocumentFragment();
        var lastDate = null;
        fresh.forEach(function (m) {
            state.ids[m.id] = true;
            if (m.date !== lastDate) { frag.appendChild(dateSep(m.date)); lastDate = m.date; }
            frag.appendChild(buildMessage(m));
            if (state.firstId === null || m.id < state.firstId) state.firstId = m.id;
        });
        var first = el.msgList.firstChild;
        if (first && first.classList.contains('chat-date') && first.dataset.date === lastDate) el.msgList.removeChild(first);
        el.msgList.insertBefore(frag, el.msgList.firstChild);
        el.messages.scrollTop = prevTop + (el.messages.scrollHeight - prevH);
    }

    function setOpen(open) { root.classList.toggle('is-open', open); }
    function openConversation(id, person, title) {
        state.activeId = id;
        state.ids = {}; state.firstId = null; state.lastId = 0; state.lastDate = null;
        var seq = ++state.loadSeq;
        el.msgList.textContent = '';
        el.more.hidden = true;
        showError('');
        var av = avatar(person, title);
        av.id = 'chatHeadAvatar';
        el.headAvatar.replaceWith(av);
        el.headAvatar = av;
        el.headName.textContent = title || (person && person.name) || '';
        el.headSub.textContent = sub(person);
        el.empty.hidden = true; el.pane.hidden = false;
        setOpen(true);
        state.convs.forEach(function (c) { if (c.id === id) c.unread = 0; });
        renderList();
        api(urls.messages(id)).then(function (d) {
            if (seq !== state.loadSeq || !d.success) return;
            appendMessages(d.messages);
            el.messages.scrollTop = el.messages.scrollHeight;
            el.more.hidden = !d.has_more;
        }).catch(function () {});
        el.input.focus();
    }
    el.more.addEventListener('click', function () {
        if (!state.activeId || state.firstId === null) return;
        var seq = state.loadSeq;
        api(urls.messages(state.activeId) + '?before=' + state.firstId).then(function (d) {
            if (seq !== state.loadSeq || !d.success) return;
            prependMessages(d.messages);
            el.more.hidden = !d.has_more;
        }).catch(function () {});
    });
    el.back.addEventListener('click', function () {
        setOpen(false);
        state.activeId = null; state.loadSeq++;
        el.pane.hidden = true; el.empty.hidden = false;
        renderList();
    });

    function pollMessages() {
        if (!state.activeId) return;
        var id = state.activeId, seq = state.loadSeq;
        api(urls.messages(id) + '?after=' + state.lastId).then(function (d) {
            if (seq !== state.loadSeq || !d.success || !d.messages.length) return;
            appendMessages(d.messages);
        }).catch(function () {});
    }

    /* ---------- composer ---------- */
    function autoGrow() {
        el.input.style.height = 'auto';
        el.input.style.height = Math.min(el.input.scrollHeight, 140) + 'px';
    }
    el.input.addEventListener('input', autoGrow);
    el.input.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
            e.preventDefault();
            sendMessage();
        }
    });
    el.attach.addEventListener('click', function () { el.fileInput.click(); });
    el.fileInput.addEventListener('change', function () {
        state.file = el.fileInput.files[0] || null;
        el.file.hidden = !state.file;
        el.fileName.textContent = state.file ? state.file.name + ' (' + fmtSize(state.file.size) + ')' : '';
    });
    function clearFile() {
        state.file = null; el.fileInput.value = '';
        el.file.hidden = true; el.fileName.textContent = '';
    }
    el.fileRemove.addEventListener('click', clearFile);
    el.form.addEventListener('submit', function (e) { e.preventDefault(); sendMessage(); });
    function sendMessage() {
        if (state.sending || !state.activeId) return;
        var text = el.input.value.trim();
        if (!text && !state.file) return;
        state.sending = true; el.send.disabled = true; showError('');
        var body = new FormData();
        body.append('body', text);
        if (state.file) body.append('file', state.file);
        var id = state.activeId;
        api(urls.messages(id), { method: 'POST', body: body }).then(function (d) {
            state.sending = false; el.send.disabled = false;
            if (!d.success) { showError(d.message || tr('Could not send the message.')); return; }
            if (id !== state.activeId) return;
            el.input.value = ''; autoGrow(); clearFile();
            appendMessages([d.message]);
            el.messages.scrollTop = el.messages.scrollHeight;
            loadConversations();
        }).catch(function () {
            state.sending = false; el.send.disabled = false;
            showError(tr('Could not send the message.'));
        });
    }

    /* ---------- polling ---------- */
    var msgTimer = null, listTimer = null;
    function stopPolling() { clearInterval(msgTimer); clearInterval(listTimer); msgTimer = listTimer = null; }
    function startPolling() {
        stopPolling();
        msgTimer = setInterval(pollMessages, 5000);
        listTimer = setInterval(loadConversations, 15000);
    }
    document.addEventListener('visibilitychange', function () {
        if (document.hidden) stopPolling();
        else { pollMessages(); loadConversations(); startPolling(); }
    });

    /* ---------- init ---------- */
    loadConversations().then(function () {
        if (root.dataset.openProfile && /^\d+$/.test(root.dataset.openProfile)) startDirect(root.dataset.openProfile);
    });
    if (!document.hidden) startPolling();
})();
