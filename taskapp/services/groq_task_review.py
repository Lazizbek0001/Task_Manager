import json
import time
from typing import Any

from django.conf import settings
from groq import Groq


GROQ_REVIEW_MODELS = [
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
    "gemma2-9b-it",
]


VALID_ACTIONS = {"complete", "reject", "needs_more_info"}


def normalize_confidence(value: Any) -> int:
    """
    Converts AI confidence into a safe integer from 1 to 100.
    Uses 0 only for real internal errors outside this function.
    """
    if value is None:
        return 50

    if isinstance(value, int):
        return max(1, min(value, 100))

    if isinstance(value, float):
        return max(1, min(int(value), 100))

    if isinstance(value, str):
        cleaned = value.strip().replace("%", "")

        try:
            number = int(float(cleaned))
            return max(1, min(number, 100))
        except ValueError:
            lowered = cleaned.lower()

            if lowered in ["very high", "high", "strong"]:
                return 85

            if lowered in ["medium", "moderate", "normal"]:
                return 60

            if lowered in ["low", "weak"]:
                return 35

    return 50


def normalize_action(value: Any) -> str:
    if not value:
        return "needs_more_info"

    action = str(value).strip().lower()

    action = action.replace(" ", "_").replace("-", "_")

    if action in VALID_ACTIONS:
        return action

    if "complete" in action or "approve" in action:
        return "complete"

    if "reject" in action or "deny" in action:
        return "reject"

    return "needs_more_info"


def normalize_list(value: Any) -> list[str]:
    if value is None:
        return []

    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]

    if isinstance(value, str):
        if not value.strip():
            return []

        return [value.strip()]

    return [str(value).strip()]


def normalize_ai_response(data: dict) -> dict:
    return {
        "recommended_action": normalize_action(data.get("recommended_action")),
        "confidence": normalize_confidence(data.get("confidence")),
        "summary": str(data.get("summary") or "No summary returned.").strip(),
        "reasons": normalize_list(data.get("reasons")),
        "risks": normalize_list(data.get("risks")),
        "suggested_admin_comment": str(
            data.get("suggested_admin_comment")
            or "Please review the submitted evidence manually."
        ).strip(),
        "raw_response": data,
    }


def safe_json_loads(text: str) -> dict:
    """
    Groq should return pure JSON, but sometimes models wrap it with text.
    This function tries direct JSON first, then extracts the first {...} block.
    """
    try:
        return normalize_ai_response(json.loads(text))
    except Exception:
        start = text.find("{")
        end = text.rfind("}")

        if start != -1 and end != -1 and end > start:
            try:
                return normalize_ai_response(json.loads(text[start:end + 1]))
            except Exception:
                pass

    return {
        "recommended_action": "needs_more_info",
        "confidence": 50,
        "summary": "AI response could not be parsed as valid JSON.",
        "reasons": [
            "The AI response format was invalid.",
        ],
        "risks": [
            "The task should be reviewed manually because AI parsing failed.",
        ],
        "suggested_admin_comment": "Please review the submitted comments and attachments manually.",
        "raw_text": text,
    }


def get_profile_name(profile) -> str:
    if not profile:
        return "-"

    full_name = getattr(profile, "full_name", None)

    if full_name:
        return str(full_name)

    name = getattr(profile, "name", "") or ""
    surname = getattr(profile, "surname", "") or ""
    middle_name = getattr(profile, "middle_name", "") or ""

    result = f"{surname} {name} {middle_name}".strip()

    return result or "-"


def get_username(profile) -> str:
    if profile and getattr(profile, "user", None):
        return profile.user.username

    return "-"


def get_attachment_name(attachment) -> str:
    if hasattr(attachment, "name") and attachment.name:
        return attachment.name

    if getattr(attachment, "file", None):
        return attachment.file.name.split("/")[-1]

    return "attachment"


def get_comment_body(comment) -> str:
    if hasattr(comment, "body"):
        return comment.body or "-"

    if hasattr(comment, "content"):
        return comment.content or "-"

    return "-"


def build_task_review_prompt(task) -> str:
    assignments = task.assignments.select_related(
        "profile",
        "profile__user",
    ).all()

    comments = task.comments.select_related(
        "author",
        "author__user",
    ).order_by("-created")[:30]

    attachments = task.attachments.select_related(
        "uploaded_by",
        "uploaded_by__user",
    ).all()

    assignment_lines = []

    for assignment in assignments:
        profile = assignment.profile
        full_name = get_profile_name(profile)
        username = get_username(profile)

        assignment_lines.append(
            f"- {full_name} (@{username}) | assignment_status={assignment.status}"
        )

    comment_lines = []

    for comment in comments:
        author = get_profile_name(comment.author) if comment.author else "System"
        body = get_comment_body(comment)

        comment_lines.append(
            f"- {author}: {body}"
        )

    attachment_lines = []

    for attachment in attachments:
        filename = get_attachment_name(attachment)
        uploaded_by = get_profile_name(attachment.uploaded_by) if attachment.uploaded_by else "Unknown"

        attachment_lines.append(
            f"- {filename} uploaded by {uploaded_by}"
        )

    return f"""
You are an AI assistant inside a Django task management system.

Your job is to help an admin decide whether a task that is already in REVIEW status should be completed, rejected, or needs more information.

VERY IMPORTANT BUSINESS RULES:
- The task is already in status="review". This means the task was submitted for admin review.
- Do NOT reject only because assignment_status is "assigned", "accepted", or "in_progress".
- Assignment statuses are secondary information only.
- Your main evaluation must be based on evidence:
  1. task title,
  2. task description,
  3. comments,
  4. uploaded attachments,
  5. whether the submitted evidence appears to match the task goal.
- If there is at least one meaningful attachment or comment showing work/result, you may recommend "complete".
- If evidence is weak, missing, unrelated, or unclear, recommend "needs_more_info" or "reject".
- If the task has attachments but you cannot inspect their actual image/file contents, say that the admin should manually verify the attachment quality.
- Never say that the task cannot be completed only because done_count is 0.
- Never require every assignee to be marked done unless the task description specifically requires every assignee to submit separate evidence.
- Admin always makes the final decision. You only recommend.

Recommendation meanings:
- "complete": evidence is enough for admin to approve, but admin should still verify attachments manually.
- "reject": submitted evidence clearly does not satisfy the task or evidence is missing.
- "needs_more_info": evidence exists but is not enough to confidently approve.

Confidence rules:
- confidence must be an integer from 1 to 100.
- Use 80-95 if evidence is strong.
- Use 55-79 if evidence exists but still needs manual verification.
- Use 25-54 if evidence is weak.
- Use 1-24 if almost no evidence exists.
- Never return 0 unless there is an internal error.

Return valid JSON only.
No markdown.
No explanation outside JSON.

Task data:
Title: {task.title}
Description: {task.description or "-"}
Task status: {task.status}
Priority: {task.priority}
Organization: {task.organization.name if task.organization else "-"}
Branch: {task.branch.name if task.branch else "-"}
Leader: {get_profile_name(task.task_leader) if task.task_leader else "-"}
Start date: {task.start_date or "-"}
Due date: {task.due_date or "-"}
Extended date: {getattr(task, "extended_date", None) or "-"}

Assignments:
{chr(10).join(assignment_lines) if assignment_lines else "No assignments."}

Attachments:
{chr(10).join(attachment_lines) if attachment_lines else "No attachments."}

Comments:
{chr(10).join(comment_lines) if comment_lines else "No comments."}

Return exactly this JSON shape:
{{
  "recommended_action": "complete",
  "confidence": 75,
  "summary": "short practical summary for admin",
  "reasons": ["reason 1", "reason 2"],
  "risks": ["risk 1", "risk 2"],
  "suggested_admin_comment": "short comment admin can use"
}}

Allowed recommended_action values:
- complete
- reject
- needs_more_info
"""


def call_groq_task_review(task) -> dict:
    if not settings.GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY is missing.")

    client = Groq(api_key=settings.GROQ_API_KEY)

    prompt = build_task_review_prompt(task)
    last_error = None

    for model in GROQ_REVIEW_MODELS:
        for attempt in range(2):
            try:
                completion = client.chat.completions.create(
                    model=model,
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                "You are an AI review assistant for a Django task management system. "
                                "You only recommend whether a task in review should be completed, rejected, or needs more information. "
                                "Do not make the final decision. "
                                "Do not reject only because assignment statuses are not done. "
                                "Focus on task evidence: comments, attachments, and task description. "
                                "Return valid JSON only. "
                                "Confidence must be an integer from 1 to 100, never 0 unless there is an internal error."
                            ),
                        },
                        {
                            "role": "user",
                            "content": prompt,
                        },
                    ],
                    temperature=0.2,
                    max_completion_tokens=900,
                )

                text = completion.choices[0].message.content or ""
                data = safe_json_loads(text)

                data["confidence"] = normalize_confidence(data.get("confidence"))
                data["recommended_action"] = normalize_action(data.get("recommended_action"))
                data["model_used"] = model

                return data

            except Exception as error:
                last_error = error
                error_text = str(error).lower()

                if "rate" in error_text or "429" in error_text:
                    time.sleep(1.5 * (attempt + 1))
                    continue

                break

    raise RuntimeError(f"All Groq models failed. Last error: {last_error}")