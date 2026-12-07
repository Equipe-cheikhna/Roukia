from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone

from .storage import PrivateAudioStorage


class Publication(models.Model):
    title = models.CharField("titre", max_length=180)
    category = models.CharField("catégorie", max_length=80, blank=True)
    content = models.TextField("texte", blank=True)
    is_published = models.BooleanField("publiée", default=True)
    created_at = models.DateTimeField("créée le", auto_now_add=True)
    updated_at = models.DateTimeField("modifiée le", auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "publication"
        verbose_name_plural = "publications"

    def __str__(self):
        return self.title


class PublicationAttachment(models.Model):
    publication = models.ForeignKey(
        Publication,
        on_delete=models.CASCADE,
        related_name="attachments",
        verbose_name="publication",
    )
    file = models.FileField("fichier", upload_to="publications/%Y/%m/")
    uploaded_at = models.DateTimeField("ajouté le", auto_now_add=True)

    class Meta:
        ordering = ["id"]
        verbose_name = "fichier de publication"
        verbose_name_plural = "fichiers de publication"

    def __str__(self):
        return Path(self.file.name).name

    @property
    def kind(self):
        extension = Path(self.file.name).suffix.lower()
        if extension in {".jpg", ".jpeg", ".png", ".gif", ".webp"}:
            return "image"
        if extension in {".mp4", ".webm", ".mov"}:
            return "video"
        if extension in {".mp3", ".wav", ".ogg", ".m4a", ".webm"}:
            return "audio"
        return "document"


class PublicationComment(models.Model):
    publication = models.ForeignKey(
        Publication,
        on_delete=models.CASCADE,
        related_name="comments",
        verbose_name="publication",
    )
    author_name = models.CharField("nom ou pseudonyme", max_length=80)
    body = models.TextField("commentaire", max_length=2000)
    created_at = models.DateTimeField("envoyé le", auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "commentaire"
        verbose_name_plural = "commentaires"

    def __str__(self):
        return f"{self.author_name} — {self.publication}"


class CommunityProfile(models.Model):
    session_key = models.CharField(
        "session du navigateur",
        max_length=40,
        unique=True,
        null=True,
        blank=True,
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="community_profiles",
        verbose_name="compte",
        null=True,
        blank=True,
    )
    nickname = models.CharField("pseudonyme", max_length=30, unique=True)
    created_at = models.DateTimeField("inscrit le", auto_now_add=True)

    class Meta:
        ordering = ["nickname"]
        verbose_name = "participant"
        verbose_name_plural = "participants"

    def __str__(self):
        return self.nickname


class CommunityRoom(models.Model):
    name = models.CharField("nom du salon", max_length=80)
    slug = models.SlugField("adresse", max_length=90, unique=True)
    description = models.CharField("description", max_length=240, blank=True)
    is_active = models.BooleanField("ouvert", default=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "salon public"
        verbose_name_plural = "salons publics"

    def __str__(self):
        return self.name


class PrivateConversation(models.Model):
    participant_a = models.ForeignKey(
        CommunityProfile,
        on_delete=models.CASCADE,
        related_name="conversations_as_a",
        verbose_name="participant",
    )
    participant_b = models.ForeignKey(
        CommunityProfile,
        on_delete=models.CASCADE,
        related_name="conversations_as_b",
        verbose_name="participant",
    )
    created_at = models.DateTimeField("créée le", auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=("participant_a", "participant_b"),
                name="unique_community_private_pair",
            ),
            models.CheckConstraint(
                condition=~Q(participant_a=models.F("participant_b")),
                name="community_private_pair_is_distinct",
            ),
        ]
        verbose_name = "conversation privée"
        verbose_name_plural = "conversations privées"

    def __str__(self):
        return f"{self.participant_a} — {self.participant_b}"


def community_audio_upload_path(instance, filename):
    extension = Path(filename).suffix.lower()
    return (
        f"community-audio/{timezone.now():%Y/%m}/"
        f"{uuid4().hex}{extension}"
    )


class CommunityMessage(models.Model):
    sender = models.ForeignKey(
        CommunityProfile,
        on_delete=models.CASCADE,
        related_name="sent_messages",
        verbose_name="expéditeur",
    )
    room = models.ForeignKey(
        CommunityRoom,
        on_delete=models.CASCADE,
        related_name="messages",
        verbose_name="salon public",
        null=True,
        blank=True,
    )
    conversation = models.ForeignKey(
        PrivateConversation,
        on_delete=models.CASCADE,
        related_name="messages",
        verbose_name="conversation privée",
        null=True,
        blank=True,
    )
    body = models.TextField("message", max_length=2000, blank=True)
    voice_message = models.FileField(
        "message vocal",
        upload_to=community_audio_upload_path,
        storage=PrivateAudioStorage(),
        blank=True,
    )
    created_at = models.DateTimeField("envoyé le", auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(room__isnull=False, conversation__isnull=True)
                    | Q(room__isnull=True, conversation__isnull=False)
                ),
                name="community_message_has_one_destination",
            ),
        ]
        verbose_name = "message communautaire"
        verbose_name_plural = "messages communautaires"

    def __str__(self):
        destination = self.room or self.conversation
        return f"{self.sender} — {destination} — {self.created_at:%Y-%m-%d %H:%M}"


class ForumCategory(models.Model):
    name_fr = models.CharField("nom en français", max_length=100)
    name_ar = models.CharField("nom en arabe", max_length=100)
    slug = models.SlugField("adresse", max_length=110, unique=True)
    description_fr = models.CharField("description en français", max_length=240)
    description_ar = models.CharField("description en arabe", max_length=240)
    position = models.PositiveSmallIntegerField("ordre", default=0)
    is_active = models.BooleanField("ouverte", default=True)

    class Meta:
        ordering = ["position", "name_fr"]
        verbose_name = "catégorie du forum"
        verbose_name_plural = "catégories du forum"

    def __str__(self):
        return self.name_fr


class ForumTopic(models.Model):
    category = models.ForeignKey(
        ForumCategory,
        on_delete=models.PROTECT,
        related_name="topics",
        verbose_name="catégorie",
    )
    author = models.ForeignKey(
        CommunityProfile,
        on_delete=models.CASCADE,
        related_name="forum_topics",
        verbose_name="auteur",
    )
    title = models.CharField("titre", max_length=180)
    body = models.TextField("question ou sujet", max_length=10000, blank=True)
    voice_message = models.FileField(
        "message vocal",
        upload_to="forum-audio/%Y/%m/",
        storage=PrivateAudioStorage(),
        blank=True,
    )
    created_at = models.DateTimeField("créé le", auto_now_add=True)
    updated_at = models.DateTimeField("modifié le", auto_now=True)
    is_hidden = models.BooleanField("masqué par la modération", default=False)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = "sujet du forum"
        verbose_name_plural = "sujets du forum"

    def __str__(self):
        return self.title


@receiver(post_delete, sender=ForumTopic)
def remove_forum_topic_voice_file(sender, instance, **kwargs):
    if instance.voice_message:
        instance.voice_message.delete(save=False)


class ForumReply(models.Model):
    topic = models.ForeignKey(
        ForumTopic,
        on_delete=models.CASCADE,
        related_name="replies",
        verbose_name="sujet",
    )
    author = models.ForeignKey(
        CommunityProfile,
        on_delete=models.CASCADE,
        related_name="forum_replies",
        verbose_name="auteur",
    )
    body = models.TextField("réponse", max_length=5000)
    created_at = models.DateTimeField("créée le", auto_now_add=True)
    updated_at = models.DateTimeField("modifiée le", auto_now=True)
    is_verified = models.BooleanField("vérifiée par l’équipe", default=False)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="verified_forum_replies",
        verbose_name="vérifiée par",
        null=True,
        blank=True,
    )
    verified_at = models.DateTimeField("vérifiée le", null=True, blank=True)
    is_hidden = models.BooleanField("masquée par la modération", default=False)

    class Meta:
        ordering = ["created_at", "pk"]
        verbose_name = "réponse du forum"
        verbose_name_plural = "réponses du forum"

    def __str__(self):
        return f"{self.author} — {self.topic}"


class ForumReport(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "À examiner"
        REVIEWED = "reviewed", "Examiné"
        DISMISSED = "dismissed", "Classé sans suite"

    class Reason(models.TextChoices):
        INSULT = "insult", "Insulte ou harcèlement"
        PRIVACY = "privacy", "Atteinte à la vie privée"
        RELIGIOUS = "religious", "Affirmation religieuse à vérifier"
        OTHER = "other", "Autre motif"

    reported_by = models.ForeignKey(
        CommunityProfile,
        on_delete=models.CASCADE,
        related_name="forum_reports",
        verbose_name="signalé par",
    )
    topic = models.ForeignKey(
        ForumTopic,
        on_delete=models.CASCADE,
        related_name="reports",
        verbose_name="sujet signalé",
        null=True,
        blank=True,
    )
    reply = models.ForeignKey(
        ForumReply,
        on_delete=models.CASCADE,
        related_name="reports",
        verbose_name="réponse signalée",
        null=True,
        blank=True,
    )
    reason = models.CharField(
        "motif",
        max_length=16,
        choices=Reason.choices,
        default=Reason.OTHER,
    )
    details = models.CharField("précisions", max_length=1000, blank=True)
    status = models.CharField(
        "état",
        max_length=12,
        choices=Status.choices,
        default=Status.OPEN,
    )
    created_at = models.DateTimeField("signalé le", auto_now_add=True)
    resolved_at = models.DateTimeField("traité le", null=True, blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="resolved_forum_reports",
        verbose_name="traité par",
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["status", "-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(topic__isnull=False, reply__isnull=True)
                    | Q(topic__isnull=True, reply__isnull=False)
                ),
                name="forum_report_has_one_target",
            ),
            models.UniqueConstraint(
                fields=("reported_by", "topic"),
                condition=Q(topic__isnull=False),
                name="forum_reporter_topic_unique",
            ),
            models.UniqueConstraint(
                fields=("reported_by", "reply"),
                condition=Q(reply__isnull=False),
                name="forum_reporter_reply_unique",
            ),
        ]
        verbose_name = "signalement du forum"
        verbose_name_plural = "signalements du forum"

    def __str__(self):
        target = self.topic or self.reply
        return f"{self.get_status_display()} — {target}"


class ForumNotification(models.Model):
    recipient = models.ForeignKey(
        CommunityProfile,
        on_delete=models.CASCADE,
        related_name="forum_notifications",
        verbose_name="destinataire",
    )
    reply = models.ForeignKey(
        ForumReply,
        on_delete=models.CASCADE,
        related_name="notifications",
        verbose_name="réponse",
    )
    created_at = models.DateTimeField("créée le", auto_now_add=True)
    read_at = models.DateTimeField("lue le", null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=("recipient", "reply"),
                name="forum_notification_recipient_reply_unique",
            ),
        ]
        verbose_name = "notification du forum"
        verbose_name_plural = "notifications du forum"

    def __str__(self):
        return f"Réponse à « {self.reply.topic.title} » pour {self.recipient}"


@receiver(post_delete, sender=CommunityMessage)
def remove_community_voice_file(sender, instance, **kwargs):
    if instance.voice_message:
        instance.voice_message.delete(save=False)


class ContactRequest(models.Model):
    name = models.CharField("nom", max_length=120)
    email = models.EmailField("adresse e-mail")
    phone = models.CharField("téléphone", max_length=30, blank=True)
    subject = models.CharField("objet", max_length=160)
    message = models.TextField("message", blank=True)
    voice_message = models.FileField(
        "message vocal",
        upload_to="contact-audio/%Y/%m/",
        storage=PrivateAudioStorage(),
        blank=True,
    )
    created_at = models.DateTimeField("reçu le", auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "demande de contact"
        verbose_name_plural = "demandes de contact"

    def __str__(self):
        return f"{self.name} — {self.subject}"
