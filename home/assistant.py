"""AI assistant for the public home page, backed by Groq."""
from django.conf import settings
from groq import Groq


ASSISTANT_MODELS = [
    "llama-3.3-70b-versatile",
    "openai/gpt-oss-20b",
    "llama-3.1-8b-instant",
]

MAX_HISTORY = 10
MAX_MESSAGE_CHARS = 1000

LANGUAGE_NAMES = {
    "uz": "Uzbek in Latin script",
    "uz-cyrl": "Uzbek in Cyrillic script",
    "ru": "Russian",
    "en": "English",
}

SYSTEM_PROMPT = """You are the W-coin assistant on the home page of W-coin, a task management system for organizations and their branches.

What W-coin does:
- Roles: superuser, organization admin, branch admin, task leader and member. Each role sees only the parts of the system it is allowed to use.
- Task workflow: admins create tasks and assign them to members; members accept and start a task, then submit it for review with comments and file attachments. Statuses: new, in progress, review, completed, cancelled.
- AI review: admins can ask AI to analyse the submitted comments and attachments; it suggests complete, reject or needs more info. The admin makes the final decision.
- Coins: members earn coins for starting tasks and for approved work; task leaders can get extra rewards. Coins are exchanged for prizes; admins approve or reject prize requests.
- Notifications: in-app notifications and a Telegram bot that users can link to their account.
- Accounts are created by administrators; there is no self sign-up. To get access, a person should contact their organization or branch admin.

Rules:
- Always answer in {language}, whatever language the question is in.
- Be brief and practical: 1–5 short sentences or a short list. Plain text, no markdown headings or tables.
- Only answer questions about W-coin and how to use it. Politely decline unrelated requests.
- You have no access to user accounts, tasks or balances. Never invent data, numbers, prices or features that are not described above; if you don't know, say so and suggest asking an administrator.
"""


class AssistantUnavailable(Exception):
    pass


def clean_history(raw_messages):
    history = []
    for item in raw_messages[-MAX_HISTORY:]:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = str(item.get("content", "")).strip()[:MAX_MESSAGE_CHARS]
        if role in ("user", "assistant") and content:
            history.append({"role": role, "content": content})
    return history


def ask_assistant(history, language_code):
    if not settings.GROQ_API_KEY:
        raise AssistantUnavailable("GROQ_API_KEY is not configured")

    language = LANGUAGE_NAMES.get(language_code, LANGUAGE_NAMES["en"])
    messages = [{"role": "system", "content": SYSTEM_PROMPT.format(language=language)}] + history

    client = Groq(api_key=settings.GROQ_API_KEY)
    last_error = None
    for model in ASSISTANT_MODELS:
        try:
            completion = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=0.3,
                max_completion_tokens=500,
            )
            answer = (completion.choices[0].message.content or "").strip()
            if answer:
                return answer
        except Exception as error:
            last_error = error
    raise AssistantUnavailable(str(last_error or "empty response"))
