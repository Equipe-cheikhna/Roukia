import logging

from django.contrib import messages
from django.contrib.auth import login as auth_login
from django.contrib.auth import logout as auth_logout
from django.contrib.auth.decorators import login_required
from django.contrib.admin.views.decorators import staff_member_required
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import (
    CommunityLoginForm,
    CommunityMessageForm,
    CommunityNicknameForm,
    CommunityPrivateStartForm,
    CommunityRegistrationForm,
    ContactRequestForm,
    ForumReplyForm,
    ForumReportForm,
    ForumTopicForm,
    PublicationCommentForm,
    PublicationForm,
)
from .models import (
    CommunityMessage,
    CommunityProfile,
    CommunityRoom,
    ContactRequest,
    ForumCategory,
    ForumNotification,
    ForumReply,
    ForumReport,
    ForumTopic,
    PrivateConversation,
    Publication,
    PublicationAttachment,
    PublicationComment,
)
from .notifications import WhatsAppNotificationError, send_new_contact_notification
from .translations import get_site_text

logger = logging.getLogger(__name__)


def _community_profile(request):
    if request.user.is_authenticated:
        profile_id = request.session.get("community_profile_id")
        if profile_id:
            profile = CommunityProfile.objects.filter(
                pk=profile_id,
                user=request.user,
            ).first()
            if profile:
                return profile
        account_profiles = CommunityProfile.objects.filter(user=request.user)
        if account_profiles.count() == 1:
            profile = account_profiles.first()
            request.session["community_profile_id"] = profile.pk
            return profile
        return None

    session_key = request.session.session_key
    if not session_key:
        return None
    return CommunityProfile.objects.filter(session_key=session_key).first()


def _guest_community_profile(request):
    session_key = request.session.session_key
    if not session_key:
        return None
    return CommunityProfile.objects.filter(
        session_key=session_key,
        user__isnull=True,
    ).first()


def _community_home_context(profile, private_form=None):
    conversations = (
        PrivateConversation.objects.filter(
            Q(participant_a=profile) | Q(participant_b=profile)
        )
        .select_related("participant_a", "participant_b")
        .order_by("-created_at")[:50]
    )
    account_profiles = (
        profile.user.community_profiles.all()
        if profile.user_id
        else ()
    )
    return {
        "profile": profile,
        "rooms": CommunityRoom.objects.filter(is_active=True),
        "forum_categories": ForumCategory.objects.filter(is_active=True),
        "forum_unread_count": profile.forum_notifications.filter(
            read_at__isnull=True
        ).count(),
        "conversations": conversations,
        "private_form": private_form or CommunityPrivateStartForm(),
        "account_profiles": account_profiles,
    }


def _serialize_community_messages(chat_messages):
    return [
        {
            "id": message.pk,
            "nickname": message.sender.nickname,
            "body": message.body,
            "sent_at": timezone.localtime(message.created_at).isoformat(),
            "display_time": timezone.localtime(message.created_at).strftime(
                "%Y-%m-%d %H:%M"
            ),
            "audio_url": (
                reverse("accueil:community_audio", args=[message.pk])
                if message.voice_message
                else None
            ),
        }
        for message in chat_messages
    ]


def _parse_after_id(request):
    try:
        after_id = int(request.GET.get("after", "0"))
    except ValueError:
        return None
    return after_id if after_id >= 0 else None


def home(request):
    if request.method == "POST":
        form = ContactRequestForm(request.POST, request.FILES)
        if form.is_valid():
            contact_request = form.save()
            try:
                send_new_contact_notification()
            except WhatsAppNotificationError:
                logger.exception(
                    "WhatsApp notification failed for contact request %s",
                    contact_request.pk,
                )
                messages.error(
                    request,
                    get_site_text(request.LANGUAGE_CODE)["home"]["notification_error"],
                )
            else:
                messages.success(request, get_site_text(request.LANGUAGE_CODE)["home"]["sent"])
            return redirect("accueil:home")
    else:
        form = ContactRequestForm()

    return render(request, "accueil/index.html", {"form": form})


def ruqya(request):
    return render(request, "accueil/ruqya.html")


def founder(request):
    return render(request, "accueil/founder.html")


def publications(request):
    publication_list = Publication.objects.filter(is_published=True).prefetch_related(
        "attachments",
        "comments",
    )
    page = Paginator(publication_list, 10).get_page(request.GET.get("page"))
    return render(request, "accueil/publications.html", {"page": page})


def publication_detail(request, pk):
    publication = get_object_or_404(
        Publication.objects.filter(is_published=True).prefetch_related(
            "attachments",
            "comments",
        ),
        pk=pk,
    )
    if request.method == "POST":
        comment_form = PublicationCommentForm(request.POST)
        if comment_form.is_valid():
            comment = comment_form.save(commit=False)
            comment.publication = publication
            comment.save()
            messages.success(
                request,
                "Votre commentaire est maintenant publié.",
            )
            return redirect("accueil:publication_detail", pk=publication.pk)
    else:
        comment_form = PublicationCommentForm()

    return render(
        request,
        "accueil/publication_detail.html",
        {"publication": publication, "comment_form": comment_form},
    )


def community_enter(request):
    profile = _community_profile(request)
    if profile:
        return redirect("accueil:community_home")
    if request.user.is_authenticated and request.user.community_profiles.exists():
        return redirect("accueil:community_home")

    form = CommunityNicknameForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                if request.user.is_authenticated:
                    profile = CommunityProfile.objects.create(
                        session_key=None,
                        user=request.user,
                        nickname=form.cleaned_data["nickname"],
                    )
                    request.session["community_profile_id"] = profile.pk
                else:
                    request.session.create()
                    request.session.set_expiry(60 * 60 * 24 * 30)
                    CommunityProfile.objects.create(
                        session_key=request.session.session_key,
                        nickname=form.cleaned_data["nickname"],
                    )
        except IntegrityError:
            form.add_error("nickname", "Ce pseudonyme est déjà utilisé.")
        else:
            return redirect("accueil:community_home")

    return render(request, "accueil/community_enter.html", {"form": form})


def community_register(request):
    if request.user.is_authenticated:
        return redirect("accueil:community_home")
    guest_profile = _guest_community_profile(request)
    form = CommunityRegistrationForm(
        request.POST or None,
        guest_profile=guest_profile,
    )
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                user = form.save(commit=False)
                user.email = form.cleaned_data["email"]
                user.save()
                if guest_profile:
                    guest_profile.nickname = form.cleaned_data["nickname"]
                    guest_profile.user = user
                    guest_profile.session_key = None
                    guest_profile.save(
                        update_fields=("nickname", "user", "session_key")
                    )
                    profile = guest_profile
                else:
                    profile = CommunityProfile.objects.create(
                        user=user,
                        nickname=form.cleaned_data["nickname"],
                    )
        except IntegrityError:
            form.add_error(
                "nickname",
                "Ce nom de compte ou ce pseudonyme est déjà utilisé.",
            )
        else:
            auth_login(request, user)
            request.session["community_profile_id"] = profile.pk
            messages.success(
                request,
                "Votre compte est créé; vos messages sont conservés avec votre profil.",
            )
            return redirect("accueil:community_home")
    return render(request, "accueil/community_register.html", {"form": form})


def community_login(request):
    if request.user.is_authenticated:
        return redirect("accueil:community_home")
    form = CommunityLoginForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.get_user()
        guest_profile = _guest_community_profile(request)
        if guest_profile:
            guest_profile.user = user
            guest_profile.session_key = None
            guest_profile.save(update_fields=("user", "session_key"))
        auth_login(request, user)
        if guest_profile:
            request.session["community_profile_id"] = guest_profile.pk
        return redirect("accueil:community_home")
    return render(request, "accueil/community_login.html", {"form": form})


@login_required(login_url="accueil:community_login")
@require_POST
def community_change_profile(request):
    profile = get_object_or_404(
        CommunityProfile,
        pk=request.POST.get("profile_id"),
        user=request.user,
    )
    request.session["community_profile_id"] = profile.pk
    return redirect("accueil:community_home")


@login_required(login_url="accueil:community_login")
@require_POST
def community_logout(request):
    auth_logout(request)
    return redirect("accueil:community_enter")


def community_home(request):
    profile = _community_profile(request)
    if profile is None:
        if (
            request.user.is_authenticated
            and request.user.community_profiles.exists()
        ):
            return render(
                request,
                "accueil/community_choose_profile.html",
                {"profiles": request.user.community_profiles.all()},
            )
        return redirect("accueil:community_enter")

    return render(request, "accueil/community_home.html", _community_home_context(profile))


def _forum_context(profile=None):
    if profile is None:
        return {
            "forum_categories": ForumCategory.objects.filter(is_active=True),
            "forum_unread_count": 0,
            "forum_notifications": (),
        }
    unread_notifications = profile.forum_notifications.filter(
        read_at__isnull=True
    ).select_related("reply__topic", "reply__author")
    return {
        "forum_categories": ForumCategory.objects.filter(is_active=True),
        "forum_unread_count": unread_notifications.count(),
        "forum_notifications": unread_notifications[:5],
    }


def _forum_profile_or_redirect(request):
    profile = _community_profile(request)
    if profile is None:
        return None, redirect("accueil:community_enter")
    return profile, None


def _forum_topic_listing(request, category=None):
    query = request.GET.get("q", "").strip()[:100]
    topics = ForumTopic.objects.filter(
        is_hidden=False,
        category__is_active=True,
    ).select_related("category", "author")
    if category:
        topics = topics.filter(category=category)
    if query:
        topics = topics.filter(
            Q(title__icontains=query)
            | Q(body__icontains=query)
            | Q(author__nickname__icontains=query)
            | Q(category__name_fr__icontains=query)
            | Q(category__name_ar__icontains=query)
        )
    topics = topics.annotate(
        visible_reply_count=Count(
            "replies",
            filter=Q(replies__is_hidden=False),
        )
    ).order_by("-created_at", "-pk")
    page = Paginator(topics, 15).get_page(request.GET.get("page"))
    profile = _community_profile(request)
    context = {
        **_forum_context(profile),
        "page": page,
        "query": query,
        "category": category,
        "profile": profile,
    }
    return render(request, "accueil/community_forum.html", context)


def community_forum(request):
    return _forum_topic_listing(request)


def community_forum_category(request, slug):
    category = get_object_or_404(ForumCategory, slug=slug, is_active=True)
    return _forum_topic_listing(request, category)


def community_forum_new_topic(request):
    profile, response = _forum_profile_or_redirect(request)
    if response:
        return response
    form = ForumTopicForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        topic = form.save(commit=False)
        topic.author = profile
        topic.save()
        messages.success(request, "Votre sujet a été publié.")
        return redirect("accueil:community_forum_topic", pk=topic.pk)
    return render(
        request,
        "accueil/community_forum_topic_form.html",
        {
            **_forum_context(profile),
            "profile": profile,
            "form": form,
            "is_editing": False,
        },
    )


def community_forum_topic(request, pk):
    topic = get_object_or_404(
        ForumTopic.objects.select_related("category", "author"),
        pk=pk,
        category__is_active=True,
    )
    profile = _community_profile(request)
    if topic.is_hidden and not request.user.is_staff:
        raise Http404

    reply_form = ForumReplyForm(request.POST or None)
    if request.method == "POST":
        if profile is None:
            return redirect("accueil:community_enter")
        if topic.is_hidden:
            raise Http404
        if reply_form.is_valid():
            reply = reply_form.save(commit=False)
            reply.topic = topic
            reply.author = profile
            reply.save()
            recipient_ids = set(
                topic.replies.filter(is_hidden=False).values_list(
                    "author_id",
                    flat=True,
                )
            )
            recipient_ids.add(topic.author_id)
            recipient_ids.discard(profile.pk)
            ForumNotification.objects.bulk_create(
                ForumNotification(recipient_id=recipient_id, reply=reply)
                for recipient_id in recipient_ids
            )
            messages.success(request, "Votre réponse a été publiée.")
            return redirect(
                f"{reverse('accueil:community_forum_topic', args=[topic.pk])}"
                f"#reponse-{reply.pk}"
            )

    replies = topic.replies.select_related("author", "verified_by")
    if not request.user.is_staff:
        replies = replies.filter(is_hidden=False)
    replies = list(replies)
    reported_reply_ids = set()
    topic_reported = False
    if profile:
        reported_reply_ids = set(
            ForumReport.objects.filter(
                reported_by=profile,
                reply__topic=topic,
            ).values_list("reply_id", flat=True)
        )
        topic_reported = topic.reports.filter(reported_by=profile).exists()
    return render(
        request,
        "accueil/community_forum_topic.html",
        {
            **_forum_context(profile),
            "profile": profile,
            "topic": topic,
            "replies": replies,
            "reply_form": reply_form,
            "reported_reply_ids": reported_reply_ids,
            "topic_reported": topic_reported,
        },
    )


def community_forum_edit_topic(request, pk):
    profile, response = _forum_profile_or_redirect(request)
    if response:
        return response
    topic = get_object_or_404(ForumTopic, pk=pk, author=profile)
    form = ForumTopicForm(request.POST or None, request.FILES or None, instance=topic)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Votre sujet a été modifié.")
        return redirect("accueil:community_forum_topic", pk=topic.pk)
    return render(
        request,
        "accueil/community_forum_topic_form.html",
        {
            **_forum_context(profile),
            "profile": profile,
            "form": form,
            "topic": topic,
            "is_editing": True,
        },
    )


@require_POST
def community_forum_delete_topic(request, pk):
    profile, response = _forum_profile_or_redirect(request)
    if response:
        return response
    topic = get_object_or_404(ForumTopic, pk=pk, author=profile)
    topic.delete()
    messages.success(request, "Votre sujet et ses réponses ont été supprimés.")
    return redirect("accueil:community_forum")


def community_forum_edit_reply(request, pk):
    profile, response = _forum_profile_or_redirect(request)
    if response:
        return response
    reply = get_object_or_404(
        ForumReply.objects.select_related("topic"),
        pk=pk,
        author=profile,
        is_hidden=False,
    )
    form = ForumReplyForm(request.POST or None, instance=reply)
    if request.method == "POST" and form.is_valid():
        reply = form.save(commit=False)
        if reply.is_verified:
            reply.is_verified = False
            reply.verified_by = None
            reply.verified_at = None
        reply.save()
        messages.success(
            request,
            "Votre réponse a été modifiée. Toute réponse modifiée doit être relue par l’équipe.",
        )
        return redirect(
            f"{reverse('accueil:community_forum_topic', args=[reply.topic_id])}"
            f"#reponse-{reply.pk}"
        )
    return render(
        request,
        "accueil/community_forum_reply_form.html",
        {
            **_forum_context(profile),
            "profile": profile,
            "form": form,
            "reply": reply,
        },
    )


@require_POST
def community_forum_delete_reply(request, pk):
    profile, response = _forum_profile_or_redirect(request)
    if response:
        return response
    reply = get_object_or_404(
        ForumReply.objects.select_related("topic"),
        pk=pk,
        author=profile,
    )
    topic_id = reply.topic_id
    reply.delete()
    messages.success(request, "Votre réponse a été supprimée.")
    return redirect("accueil:community_forum_topic", pk=topic_id)


@require_POST
def community_forum_report(request, *, topic_id=None, reply_id=None):
    profile, response = _forum_profile_or_redirect(request)
    if response:
        return response
    topic = None
    reply = None
    if topic_id is not None:
        topic = get_object_or_404(ForumTopic, pk=topic_id, is_hidden=False)
        author_id = topic.author_id
    else:
        reply = get_object_or_404(
            ForumReply.objects.select_related("topic"),
            pk=reply_id,
            is_hidden=False,
            topic__is_hidden=False,
        )
        author_id = reply.author_id
        topic = reply.topic
    if author_id == profile.pk:
        messages.error(request, "Vous ne pouvez pas signaler votre propre contenu.")
        return redirect("accueil:community_forum_topic", pk=topic.pk)

    form = ForumReportForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Le signalement n’a pas pu être envoyé.")
        return redirect("accueil:community_forum_topic", pk=topic.pk)
    report, created = ForumReport.objects.get_or_create(
        reported_by=profile,
        topic=topic if reply is None else None,
        reply=reply,
        defaults={
            "reason": form.cleaned_data["reason"],
            "details": form.cleaned_data["details"],
        },
    )
    if created:
        messages.success(
            request,
            "Merci. Votre signalement a été transmis à l’équipe de modération.",
        )
    else:
        messages.info(request, "Vous avez déjà signalé ce contenu.")
    return redirect("accueil:community_forum_topic", pk=topic.pk)


def community_forum_notifications(request):
    profile, response = _forum_profile_or_redirect(request)
    if response:
        return response
    notifications = profile.forum_notifications.select_related(
        "reply__topic__category",
        "reply__author",
    )[:100]
    return render(
        request,
        "accueil/community_forum_notifications.html",
        {
            **_forum_context(profile),
            "profile": profile,
            "notifications": notifications,
        },
    )


def community_forum_open_notification(request, pk):
    profile, response = _forum_profile_or_redirect(request)
    if response:
        return response
    notification = get_object_or_404(
        ForumNotification.objects.select_related("reply__topic"),
        pk=pk,
        recipient=profile,
    )
    if notification.read_at is None:
        notification.read_at = timezone.now()
        notification.save(update_fields=("read_at",))
    topic = notification.reply.topic
    if notification.reply.is_hidden or topic.is_hidden:
        return redirect("accueil:community_forum")
    return redirect(
        f"{reverse('accueil:community_forum_topic', args=[topic.pk])}"
        f"#reponse-{notification.reply_id}"
    )


def community_forum_member(request, pk):
    member = get_object_or_404(CommunityProfile, pk=pk)
    profile = _community_profile(request)
    topics = member.forum_topics.filter(
        is_hidden=False,
        category__is_active=True,
    ).select_related("category")
    replies = member.forum_replies.filter(
        is_hidden=False,
        topic__is_hidden=False,
        topic__category__is_active=True,
    ).select_related("topic", "topic__category")[:20]
    return render(
        request,
        "accueil/community_forum_member.html",
        {
            **_forum_context(profile),
            "profile": profile,
            "member": member,
            "topics": topics[:20],
            "replies": replies,
        },
    )


@staff_member_required(login_url="admin:login")
def community_forum_moderation(request):
    if request.method == "POST":
        action = request.POST.get("action")
        reply_id = request.POST.get("reply_id")
        report_id = request.POST.get("report_id")
        if action in {"verify_reply", "unverify_reply"} and reply_id:
            reply = get_object_or_404(ForumReply, pk=reply_id)
            reply.is_verified = action == "verify_reply"
            reply.verified_by = request.user if reply.is_verified else None
            reply.verified_at = timezone.now() if reply.is_verified else None
            reply.save(
                update_fields=("is_verified", "verified_by", "verified_at")
            )
            messages.success(
                request,
                "La réponse est maintenant vérifiée par l’équipe."
                if reply.is_verified
                else "La vérification de la réponse a été retirée.",
            )
        elif action in {"hide", "dismiss", "review"} and report_id:
            report = get_object_or_404(
                ForumReport.objects.select_related("topic", "reply"),
                pk=report_id,
                status=ForumReport.Status.OPEN,
            )
            if action == "hide":
                if report.topic_id:
                    report.topic.is_hidden = True
                    report.topic.save(update_fields=("is_hidden",))
                else:
                    report.reply.is_hidden = True
                    report.reply.save(update_fields=("is_hidden",))
                report.status = ForumReport.Status.REVIEWED
            elif action == "dismiss":
                report.status = ForumReport.Status.DISMISSED
            else:
                report.status = ForumReport.Status.REVIEWED
            report.resolved_by = request.user
            report.resolved_at = timezone.now()
            report.save(
                update_fields=("status", "resolved_by", "resolved_at")
            )
            messages.success(request, "Le signalement a été traité.")
        else:
            messages.error(request, "Action de modération invalide.")
        return redirect("accueil:community_forum_moderation")

    reports = ForumReport.objects.filter(
        status=ForumReport.Status.OPEN
    ).select_related(
        "reported_by",
        "topic__author",
        "topic__category",
        "reply__author",
        "reply__topic",
    )
    replies_to_review = ForumReply.objects.filter(
        is_verified=False,
        is_hidden=False,
        topic__is_hidden=False,
        topic__category__is_active=True,
    ).select_related("author", "topic", "topic__category")[:50]
    return render(
        request,
        "accueil/community_forum_moderation.html",
        {
            "reports": reports,
            "replies_to_review": replies_to_review,
        },
    )


def _community_chat(request, destination, profile, *, room=None, conversation=None):
    chat_messages = destination.messages.select_related("sender").order_by("-pk")[:50]
    chat_messages = list(reversed(chat_messages))
    form = CommunityMessageForm(
        request.POST or None,
        request.FILES or None,
    )

    if request.method == "POST" and form.is_valid():
        now = timezone.now().timestamp()
        last_sent = request.session.get("community_last_message_at")
        if last_sent is not None and now - float(last_sent) < 1:
            form.add_error(None, "Patientez un instant avant d’envoyer un autre message.")
        else:
            CommunityMessage.objects.create(
                sender=profile,
                room=room,
                conversation=conversation,
                body=form.cleaned_data["body"],
                voice_message=form.cleaned_data["voice_message"],
            )
            request.session["community_last_message_at"] = now
            return redirect(request.path)

    return render(
        request,
        "accueil/community_chat.html",
        {
            "profile": profile,
            "partner": (
                conversation.participant_b
                if conversation.participant_a_id == profile.pk
                else conversation.participant_a
            )
            if conversation
            else None,
            "destination": destination,
            "chat_messages": chat_messages,
            "last_message_id": chat_messages[-1].pk if chat_messages else 0,
            "message_form": form,
            "poll_url": (
                reverse("accueil:community_room_poll", args=[room.slug])
                if room
                else reverse(
                    "accueil:community_private_poll",
                    args=[conversation.pk],
                )
            ),
            "back_url": reverse("accueil:community_home"),
        },
    )


def community_room(request, slug):
    profile = _community_profile(request)
    if profile is None:
        return redirect("accueil:community_enter")
    room = get_object_or_404(CommunityRoom, slug=slug, is_active=True)
    return _community_chat(request, room, profile, room=room)


def community_start_private(request):
    profile = _community_profile(request)
    if profile is None:
        return redirect("accueil:community_enter")
    form = CommunityPrivateStartForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        target = CommunityProfile.objects.filter(
            nickname__iexact=form.cleaned_data["nickname"].strip()
        ).exclude(pk=profile.pk).first()
        if target is None:
            form.add_error("nickname", "Aucun participant ne porte ce pseudonyme.")
        else:
            participant_a, participant_b = sorted(
                (profile, target),
                key=lambda participant: participant.pk,
            )
            conversation, _ = PrivateConversation.objects.get_or_create(
                participant_a=participant_a,
                participant_b=participant_b,
            )
            return redirect(
                "accueil:community_private",
                pk=conversation.pk,
            )
    return render(
        request,
        "accueil/community_home.html",
        _community_home_context(profile, private_form=form),
    )


def community_private(request, pk):
    profile = _community_profile(request)
    if profile is None:
        return redirect("accueil:community_enter")
    conversation = get_object_or_404(
        PrivateConversation.objects.select_related("participant_a", "participant_b"),
        pk=pk,
    )
    if profile.pk not in (conversation.participant_a_id, conversation.participant_b_id):
        raise Http404
    return _community_chat(
        request,
        conversation,
        profile,
        conversation=conversation,
        room=None,
    )


def community_room_poll(request, slug):
    profile = _community_profile(request)
    if profile is None:
        return JsonResponse({"error": "Connexion à la communauté requise."}, status=401)
    room = get_object_or_404(CommunityRoom, slug=slug, is_active=True)
    after_id = _parse_after_id(request)
    if after_id is None:
        return HttpResponseBadRequest("Identifiant de message invalide.")
    chat_messages = (
        CommunityMessage.objects.filter(room=room, pk__gt=after_id)
        .select_related("sender")
        .order_by("pk")[:50]
    )
    return JsonResponse(
        {"messages": _serialize_community_messages(chat_messages)}
    )


def community_private_poll(request, pk):
    profile = _community_profile(request)
    if profile is None:
        return JsonResponse({"error": "Connexion à la communauté requise."}, status=401)
    conversation = get_object_or_404(PrivateConversation, pk=pk)
    if profile.pk not in (conversation.participant_a_id, conversation.participant_b_id):
        return JsonResponse({"error": "Conversation introuvable."}, status=404)
    after_id = _parse_after_id(request)
    if after_id is None:
        return HttpResponseBadRequest("Identifiant de message invalide.")
    chat_messages = (
        CommunityMessage.objects.filter(conversation=conversation, pk__gt=after_id)
        .select_related("sender")
        .order_by("pk")[:50]
    )
    return JsonResponse(
        {"messages": _serialize_community_messages(chat_messages)}
    )


def forum_topic_audio(request, pk):
    profile = _community_profile(request)
    if profile is None:
        return JsonResponse({"error": "Connexion à la communauté requise."}, status=401)
    topic = get_object_or_404(ForumTopic, pk=pk, is_hidden=False)
    if not topic.voice_message:
        return JsonResponse({"error": "Fichier introuvable."}, status=404)

    extension = topic.voice_message.name.rsplit(".", 1)[-1].lower()
    content_type = {
        "aac": "audio/aac",
        "m4a": "audio/mp4",
        "mp3": "audio/mpeg",
        "ogg": "audio/ogg",
        "wav": "audio/wav",
        "webm": "audio/webm",
    }.get(extension)
    response = FileResponse(
        topic.voice_message.open("rb"),
        content_type=content_type or "application/octet-stream",
    )
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    return response


def community_audio(request, pk):
    profile = _community_profile(request)
    if profile is None:
        return JsonResponse({"error": "Connexion à la communauté requise."}, status=401)
    message = get_object_or_404(
        CommunityMessage.objects.select_related(
            "room",
            "conversation__participant_a",
            "conversation__participant_b",
        ),
        pk=pk,
    )
    if message.room_id:
        if not message.room.is_active:
            return JsonResponse({"error": "Fichier introuvable."}, status=404)
    elif profile.pk not in (
        message.conversation.participant_a_id,
        message.conversation.participant_b_id,
    ):
        return JsonResponse({"error": "Fichier introuvable."}, status=404)
    if not message.voice_message:
        return JsonResponse({"error": "Fichier introuvable."}, status=404)

    extension = message.voice_message.name.rsplit(".", 1)[-1].lower()
    content_type = {
        "aac": "audio/aac",
        "m4a": "audio/mp4",
        "mp3": "audio/mpeg",
        "ogg": "audio/ogg",
        "wav": "audio/wav",
        "webm": "audio/webm",
    }.get(extension)
    response = FileResponse(
        message.voice_message.open("rb"),
        content_type=content_type or "application/octet-stream",
    )
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    return response


@staff_member_required(login_url="admin:login")
def manage_publications(request, pk=None):
    publication = get_object_or_404(Publication, pk=pk) if pk is not None else None
    form = PublicationForm(
        request.POST or None,
        request.FILES or None,
        instance=publication,
    )

    if request.method == "POST" and form.is_valid():
        uploaded_files = form.cleaned_data["media_files"]
        with transaction.atomic():
            saved_publication = form.save()
            for uploaded_file in uploaded_files:
                PublicationAttachment.objects.create(
                    publication=saved_publication,
                    file=uploaded_file,
                )
        messages.success(
            request,
            "Publication enregistrée." if publication else "Publication ajoutée.",
        )
        return redirect("accueil:manage_publications")

    search_query = request.GET.get("q", "").strip()[:100]
    status_filter = request.GET.get("status", "all")
    if status_filter not in {"all", "published", "draft"}:
        status_filter = "all"

    publication_list = Publication.objects.all().prefetch_related("attachments")
    if search_query:
        publication_list = publication_list.filter(
            Q(title__icontains=search_query)
            | Q(category__icontains=search_query)
            | Q(content__icontains=search_query)
        )
    if status_filter == "published":
        publication_list = publication_list.filter(is_published=True)
    elif status_filter == "draft":
        publication_list = publication_list.filter(is_published=False)

    query_params = request.GET.copy()
    query_params.pop("page", None)
    publication_page = Paginator(publication_list, 8).get_page(
        request.GET.get("page")
    )

    return render(
        request,
        "accueil/manage_publications.html",
        {
            "form": form,
            "publication": publication,
            "publications": publication_page,
            "query_params": query_params.urlencode(),
            "search_query": search_query,
            "status_filter": status_filter,
            "publication_stats": Publication.objects.aggregate(
                total=Count("pk"),
                published=Count("pk", filter=Q(is_published=True)),
                drafts=Count("pk", filter=Q(is_published=False)),
            ),
            "comment_count": PublicationComment.objects.count(),
            "contact_request_count": ContactRequest.objects.count(),
            "recent_comments": PublicationComment.objects.select_related(
                "publication"
            )[:5],
        },
    )


@staff_member_required(login_url="admin:login")
@require_POST
def toggle_publication_status(request, pk):
    publication = get_object_or_404(Publication, pk=pk)
    publication.is_published = not publication.is_published
    publication.save(update_fields=("is_published", "updated_at"))
    messages.success(
        request,
        "Publication publiée."
        if publication.is_published
        else "Publication déplacée dans les brouillons.",
    )
    redirect_url = reverse("accueil:manage_publications")
    if request.META.get("QUERY_STRING"):
        redirect_url += "?" + request.META["QUERY_STRING"]
    return redirect(redirect_url)


@staff_member_required(login_url="admin:login")
def delete_publication(request, pk):
    publication = get_object_or_404(Publication, pk=pk)
    if request.method == "POST":
        for attachment in publication.attachments.all():
            attachment.file.delete(save=False)
        publication.delete()
        messages.success(request, "Publication supprimée.")
        return redirect("accueil:manage_publications")
    return render(
        request,
        "accueil/delete_publication.html",
        {"publication": publication},
    )


@staff_member_required(login_url="admin:login")
@require_POST
def delete_publication_attachment(request, pk, attachment_pk):
    attachment = get_object_or_404(
        PublicationAttachment,
        pk=attachment_pk,
        publication_id=pk,
    )
    attachment.file.delete(save=False)
    attachment.delete()
    messages.success(request, "Fichier supprimé.")
    return redirect("accueil:edit_publication", pk=pk)
