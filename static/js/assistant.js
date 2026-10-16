(function () {
    const panel = document.getElementById('assistantPanel');
    if (!panel) {
        return;
    }

    const list = document.getElementById('assistantMessages');
    const form = document.getElementById('assistantForm');
    const input = document.getElementById('assistantInput');
    const sendBtn = form.querySelector('button[type="submit"]');
    const suggestions = document.getElementById('assistantSuggestions');
    const fab = document.querySelector('.assistant-fab');
    const history = [];
    let busy = false;

    function getCookie(name) {
        const match = document.cookie.match(new RegExp('(?:^|; )' + name + '=([^;]*)'));
        return match ? decodeURIComponent(match[1]) : '';
    }

    function open() {
        panel.hidden = false;
        if (fab) fab.hidden = true;
        input.focus();
    }

    function close() {
        panel.hidden = true;
        if (fab) fab.hidden = false;
    }

    function addMessage(text, kind) {
        const el = document.createElement('div');
        el.className = 'assistant-msg assistant-msg-' + kind;
        el.textContent = text;
        list.appendChild(el);
        list.scrollTop = list.scrollHeight;
        return el;
    }

    async function ask(question) {
        question = question.trim();
        if (!question || busy) {
            return;
        }

        busy = true;
        sendBtn.disabled = true;
        if (suggestions) suggestions.remove();

        addMessage(question, 'user');
        history.push({ role: 'user', content: question });
        input.value = '';

        const typing = addMessage(t('Thinking…'), 'bot');
        typing.classList.add('assistant-typing');

        try {
            const response = await fetch(panel.dataset.url, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': getCookie('csrftoken'),
                },
                body: JSON.stringify({ messages: history }),
            });
            const data = await response.json().catch(function () { return {}; });

            if (!response.ok || !data.success) {
                throw new Error(data.message || t('Something went wrong. Please try again.'));
            }

            typing.remove();
            addMessage(data.answer, 'bot');
            history.push({ role: 'assistant', content: data.answer });
        } catch (error) {
            typing.remove();
            history.pop();
            addMessage(error.message || t('Something went wrong. Please try again.'), 'bot').classList.add('assistant-msg-error');
        } finally {
            busy = false;
            sendBtn.disabled = false;
            input.focus();
        }
    }

    document.querySelectorAll('[data-assistant-open]').forEach(function (btn) {
        btn.addEventListener('click', open);
    });

    panel.querySelector('[data-assistant-close]').addEventListener('click', close);

    document.addEventListener('keydown', function (event) {
        if (event.key === 'Escape' && !panel.hidden) {
            close();
        }
    });

    form.addEventListener('submit', function (event) {
        event.preventDefault();
        ask(input.value);
    });

    if (suggestions) {
        suggestions.addEventListener('click', function (event) {
            if (event.target.tagName === 'BUTTON') {
                ask(event.target.textContent);
            }
        });
    }
})();
