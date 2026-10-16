from django.db import IntegrityError, transaction
from django.db.models import Count, F, OuterRef, Q, Subquery
from django.utils import timezone
from django.utils.translation import gettext as _

from chat.models import Conversation, ConversationMember, Message
from documents.search import normalize
from documents.services.errors import ServiceError
from documents.validators import clean_filename, validate_upload
from notifications.services import create_notification
from profiles.models import Profile

MAX_BODY = 4000
PAGE = 50


def direct_key(a, b):
    low, high = sorted([a.pk, b.pk])
    return f"{low}-{high}"


def get_or_create_direct(me, other):
    if other.pk == me.pk:
        raise ServiceError(_("You cannot start a chat with yourself."))
    key = direct_key(me, other)
    existing = Conversation.objects.filter(kind="direct", direct_key=key).first()
    if existing:
        return existing
    try:
        with transaction.atomic():
            conversation = Conversation.objects.create(kind="direct", direct_key=key, created_by=me)
            ConversationMember.objects.bulk_create([
                ConversationMember(conversation=conversation, profile=me),
                ConversationMember(conversation=conversation, profile=other),
            ])
            return conversation
    except IntegrityError:
        return Conversation.objects.get(kind="direct", direct_key=key)


def membership(profile, conversation_id):
    member = (
        ConversationMember.objects.select_related("conversation")
        .filter(profile=profile, conversation_id=conversation_id).first()
    )
    if member is None:
        raise ServiceError(_("Chat not found."), status=404)
    return member


def conversations_for(profile):
    """The profile's conversations with the other member, unread count and last message."""
    last = Message.objects.filter(conversation=OuterRef("conversation")).order_by("-id")
    members = (
        ConversationMember.objects.filter(profile=profile)
        .select_related("conversation")
        .annotate(
            unread=Count(
                "conversation__messages",
                filter=Q(conversation__messages__id__gt=F("last_read_message_id"))
                & ~Q(conversation__messages__author=profile),
                distinct=True,
            ),
            last_body=Subquery(last.values("body")[:1]),
            last_file=Subquery(last.values("original_name")[:1]),
            last_author=Subquery(last.values("author_id")[:1]),
        )
        .order_by("-conversation__last_message_at", "-conversation_id")
    )
    rows = list(members)
    others = {
        m.conversation_id: m.profile
        for m in ConversationMember.objects.filter(conversation_id__in=[r.conversation_id for r in rows])
        .exclude(profile=profile).select_related("profile", "profile__organization", "profile__branch")
    }
    return rows, others


def unread_total(profile):
    return Message.objects.filter(
        conversation__members__profile=profile,
        id__gt=F("conversation__members__last_read_message_id"),
    ).exclude(author=profile).count()


def send_message(profile, conversation_id, body="", upload=None):
    member = membership(profile, conversation_id)
    body = (body or "").strip()
    if not body and not upload:
        raise ServiceError(_("Write a message or attach a file."))
    if len(body) > MAX_BODY:
        raise ServiceError(_("Message is too long."))
    if upload:
        validate_upload(upload)

    conversation = member.conversation
    with transaction.atomic():
        message = Message(conversation=conversation, author=profile, body=body)
        if upload:
            name = clean_filename(upload.name)
            message.original_name = name
            message.size = upload.size
            message.file.save(name, upload, save=False)
        message.save()
        Conversation.objects.filter(pk=conversation.pk).update(last_message_at=message.created)
        ConversationMember.objects.filter(pk=member.pk).update(last_read_message_id=message.pk)

        for other in conversation.members.exclude(profile=profile).select_related("profile"):
            # Notify only about the first unread message, not every one.
            already_unread = Message.objects.filter(
                conversation=conversation, id__gt=other.last_read_message_id, id__lt=message.pk,
            ).exclude(author=other.profile).exists()
            if not already_unread:
                preview = body[:200] or message.original_name
                transaction.on_commit(lambda p=other.profile, t=preview: create_notification(
                    profile=p, title=_("New message from %(name)s") % {"name": profile.full_name},
                    body=t, kind="chat",
                ))
    return message


def messages_page(profile, conversation_id, after=None, before=None):
    """Messages newer than `after` (polling) or older than `before` (history); marks them read."""
    member = membership(profile, conversation_id)
    qs = Message.objects.filter(conversation_id=conversation_id).select_related("author")
    if after:
        rows = list(qs.filter(id__gt=after).order_by("id")[:PAGE])
    else:
        if before:
            qs = qs.filter(id__lt=before)
        rows = list(qs.order_by("-id")[:PAGE])[::-1]
    if rows and rows[-1].id > member.last_read_message_id:
        ConversationMember.objects.filter(pk=member.pk, last_read_message_id__lt=rows[-1].id).update(
            last_read_message_id=rows[-1].id,
        )
    return member, rows


def search_people(profile, query, limit=20):
    query = normalize(query)
    if len(query) < 2:
        return []
    people = Profile.objects.exclude(pk=profile.pk).select_related("organization", "branch", "user")
    words = query.split()
    found = []
    for person in people.iterator():
        haystack = normalize(f"{person.full_name} {person.user.username} {person.organization or ''}")
        if all(w in haystack for w in words):
            found.append(person)
            if len(found) >= limit:
                break
    return found
