import json
import tempfile
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.files.storage import FileSystemStorage
from django.test import TestCase
from django.test import override_settings

from .forms import CommunityMessageForm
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


class HomePageTests(TestCase):
    def join_community(self, client, nickname):
        response = client.post(
            "/communaute/entrer/",
            {"nickname": nickname},
        )
        self.assertRedirects(
            response,
            "/communaute/",
            fetch_redirect_response=False,
        )
        return CommunityProfile.objects.get(nickname=nickname)

    def test_homepage_renders_in_french_with_contact_form(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Centre Roukia")
        self.assertContains(response, 'name="csrfmiddlewaretoken"')
        self.assertContains(response, 'id="contact"')

    def test_homepage_shows_all_five_illustrated_site_sections(self):
        response = self.client.get("/")

        self.assertContains(response, "Les grandes sections du site")
        for title in (
            "Accueil",
            "Forum de discussion islamique",
            "Bibliothèque islamique",
            "Formations",
            "Questions et réponses",
        ):
            self.assertContains(response, title)
        self.assertContains(response, "/communaute/forum/")
        self.assertContains(response, "/publications/")
        self.assertContains(response, "/ruqya/#formation")
        self.assertContains(response, "accueil/site-home.svg")
        self.assertContains(response, "accueil/site-questions.svg")

    def test_contact_numbers_whatsapp_links_and_team_locations_are_shown(self):
        response = self.client.get("/")

        self.assertContains(response, "N’Djamena")
        self.assertContains(response, "Zafaya")
        self.assertContains(response, "https://wa.me/23594928608")
        self.assertContains(response, "https://wa.me/23585070196")

    def test_homepage_links_to_the_centre_cheikhna_ruqya_page(self):
        response = self.client.get("/")

        self.assertContains(response, 'href="/ruqya/"')
        self.assertContains(response, "Centre Cheikhna")

    def test_publications_page_shows_only_published_content_and_escapes_text(self):
        Publication.objects.create(
            title="Conseil du jour",
            content="<script>alert('x')</script>\nPrenez soin de vous.",
        )
        Publication.objects.create(title="Brouillon interne", is_published=False)

        response = self.client.get("/publications/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Conseil du jour")
        self.assertContains(response, "&lt;script&gt;alert(&#x27;x&#x27;)&lt;/script&gt;")
        self.assertNotContains(response, "Brouillon interne")

    def test_visitors_can_post_comments_that_appear_immediately_and_safely(self):
        publication = Publication.objects.create(title="Conseil du jour")

        response = self.client.post(
            f"/publications/{publication.pk}/",
            {
                "author_name": "Amina",
                "body": "<script>alert('x')</script>\nMerci pour ce rappel.",
                "website": "",
            },
        )

        self.assertRedirects(
            response,
            f"/publications/{publication.pk}/",
            fetch_redirect_response=False,
        )
        self.assertEqual(PublicationComment.objects.count(), 1)
        detail = self.client.get(f"/publications/{publication.pk}/")
        self.assertContains(detail, "Amina")
        self.assertContains(detail, "&lt;script&gt;alert(&#x27;x&#x27;)&lt;/script&gt;")

    def test_comment_honeypot_rejects_automated_submission(self):
        publication = Publication.objects.create(title="Conseil du jour")
        page = self.client.get(f"/publications/{publication.pk}/")
        self.assertContains(page, 'name="website"')

        response = self.client.post(
            f"/publications/{publication.pk}/",
            {
                "author_name": "Robot",
                "body": "Message automatique",
                "website": "spam.example",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(PublicationComment.objects.count(), 0)
        self.assertContains(response, "Une erreur est survenue. Veuillez réessayer.")

    def test_draft_publications_do_not_accept_public_comments(self):
        publication = Publication.objects.create(
            title="Brouillon",
            is_published=False,
        )

        response = self.client.get(f"/publications/{publication.pk}/")

        self.assertEqual(response.status_code, 404)

    def test_guest_can_join_with_nickname_and_see_default_public_rooms(self):
        response = self.client.get("/communaute/")
        self.assertRedirects(
            response,
            "/communaute/entrer/",
            fetch_redirect_response=False,
        )

        self.join_community(self.client, "Amina")
        response = self.client.get("/communaute/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Bienvenue, Amina")
        self.assertContains(response, "Général")
        self.assertContains(response, "Questions et conseils")
        self.assertEqual(CommunityRoom.objects.count(), 2)

    def test_guest_can_register_and_keep_profile_and_messages_after_relogin(self):
        profile = self.join_community(self.client, "Amina")
        room = CommunityRoom.objects.get(slug="general")
        CommunityMessage.objects.create(
            sender=profile,
            room=room,
            body="Mon premier message",
        )
        password = "R7!mQ_3vZ#94"

        registered = self.client.post(
            "/communaute/inscription/",
            {
                "username": "amina_account",
                "nickname": "Amina",
                "email": "amina@example.com",
                "password1": password,
                "password2": password,
            },
        )

        self.assertRedirects(
            registered,
            "/communaute/",
            fetch_redirect_response=False,
        )
        profile.refresh_from_db()
        self.assertIsNotNone(profile.user_id)
        self.assertIsNone(profile.session_key)
        self.assertEqual(profile.sent_messages.count(), 1)

        self.client.post("/communaute/deconnexion/")
        login = self.client.post(
            "/communaute/connexion/",
            {"username": "amina_account", "password": password},
        )
        self.assertRedirects(
            login,
            "/communaute/",
            fetch_redirect_response=False,
        )
        community = self.client.get("/communaute/")
        self.assertContains(community, "Bienvenue, Amina")
        room_page = self.client.get("/communaute/salon/general/")
        self.assertContains(room_page, "Mon premier message")

    def test_login_links_existing_guest_profile_to_registered_account(self):
        user = get_user_model().objects.create_user(
            username="regular_account",
            password="R7!mQ_3vZ#94",
        )
        account_profile = CommunityProfile.objects.create(
            user=user,
            nickname="Regular",
        )
        guest_profile = self.join_community(self.client, "Invite")

        response = self.client.post(
            "/communaute/connexion/",
            {"username": "regular_account", "password": "R7!mQ_3vZ#94"},
        )

        self.assertRedirects(
            response,
            "/communaute/",
            fetch_redirect_response=False,
        )
        guest_profile.refresh_from_db()
        self.assertEqual(guest_profile.user_id, user.pk)
        self.assertIsNone(guest_profile.session_key)
        self.assertEqual(user.community_profiles.count(), 2)
        self.assertEqual(
            self.client.get("/communaute/").context["profile"].pk,
            guest_profile.pk,
        )
        switch = self.client.post(
            "/communaute/profil/",
            {"profile_id": account_profile.pk},
        )
        self.assertRedirects(
            switch,
            "/communaute/",
            fetch_redirect_response=False,
        )
        self.assertEqual(
            self.client.get("/communaute/").context["profile"].pk,
            account_profile.pk,
        )

    def test_existing_logged_in_user_can_create_a_database_backed_profile(self):
        user = get_user_model().objects.create_user(
            username="existing_account",
            password="R7!mQ_3vZ#94",
        )
        self.client.force_login(user)

        response = self.client.post(
            "/communaute/entrer/",
            {"nickname": "Existing"},
        )

        self.assertRedirects(
            response,
            "/communaute/",
            fetch_redirect_response=False,
        )
        profile = CommunityProfile.objects.get(user=user)
        self.assertEqual(profile.nickname, "Existing")
        self.assertIsNone(profile.session_key)

    def test_public_room_messages_are_persisted_and_available_to_poll(self):
        self.join_community(self.client, "Amina")
        room = CommunityRoom.objects.get(slug="general")

        response = self.client.post(
            f"/communaute/salon/{room.slug}/",
            {"body": "Salam à tous", "voice_message": ""},
        )

        self.assertRedirects(
            response,
            f"/communaute/salon/{room.slug}/",
            fetch_redirect_response=False,
        )
        message = CommunityMessage.objects.get()
        self.assertEqual(message.room, room)
        self.assertEqual(message.body, "Salam à tous")
        room_page = self.client.get(f"/communaute/salon/{room.slug}/")
        self.assertEqual(room_page.status_code, 200)
        self.assertContains(room_page, "Salam à tous")
        self.assertContains(room_page, "Enregistrer une note vocale")
        self.assertContains(room_page, "Terminer et écouter")
        self.assertContains(room_page, "community-record-cancel")
        self.assertContains(room_page, "community-audio-remove")
        self.assertEqual(room_page.context["last_message_id"], message.pk)
        poll = self.client.get(
            f"/communaute/salon/{room.slug}/messages/?after={message.pk}"
        )
        self.assertEqual(poll.status_code, 200)
        self.assertEqual(poll.json()["messages"], [])

    def test_public_voice_message_can_be_sent_and_played_from_poll(self):
        self.join_community(self.client, "Amina")
        room = CommunityRoom.objects.get(slug="general")

        with tempfile.TemporaryDirectory() as audio_root:
            audio_storage = FileSystemStorage(location=audio_root)
            voice_field = CommunityMessage._meta.get_field("voice_message")
            with patch.object(voice_field, "storage", audio_storage):
                upload = SimpleUploadedFile(
                    "voice-note.webm",
                    b"public voice message",
                    content_type="audio/webm",
                )
                response = self.client.post(
                    f"/communaute/salon/{room.slug}/",
                    {"body": "", "voice_message": upload},
                )
                self.assertRedirects(
                    response,
                    f"/communaute/salon/{room.slug}/",
                    fetch_redirect_response=False,
                )
                message = CommunityMessage.objects.get(room=room)

                poll = self.client.get(
                    f"/communaute/salon/{room.slug}/messages/?after=0"
                )
                self.assertEqual(poll.status_code, 200)
                self.assertEqual(
                    poll.json()["messages"][0]["audio_url"],
                    f"/communaute/audio/{message.pk}/",
                )

                audio_response = self.client.get(
                    f"/communaute/audio/{message.pk}/"
                )
                self.assertEqual(audio_response.status_code, 200)
                self.assertEqual(audio_response["Content-Type"], "audio/webm")
                self.assertEqual(
                    b"".join(audio_response.streaming_content),
                    b"public voice message",
                )

    def test_private_messages_are_visible_only_to_conversation_participants(self):
        self.join_community(self.client, "Amina")
        second_client = self.client_class()
        self.join_community(second_client, "Bashir")

        response = self.client.post(
            "/communaute/prive/demarrer/",
            {"nickname": "Bashir"},
        )
        conversation = PrivateConversation.objects.get()
        self.assertRedirects(
            response,
            f"/communaute/prive/{conversation.pk}/",
            fetch_redirect_response=False,
        )
        private_page = second_client.get(f"/communaute/prive/{conversation.pk}/")
        self.assertEqual(private_page.status_code, 200)
        self.assertContains(private_page, "Amina")
        sent = self.client.post(
            f"/communaute/prive/{conversation.pk}/",
            {"body": "Message privé", "voice_message": ""},
        )
        self.assertRedirects(
            sent,
            f"/communaute/prive/{conversation.pk}/",
            fetch_redirect_response=False,
        )

        second_poll = second_client.get(
            f"/communaute/prive/{conversation.pk}/messages/?after=0"
        )
        self.assertEqual(second_poll.status_code, 200)
        self.assertEqual(second_poll.json()["messages"][0]["body"], "Message privé")

        outsider = self.client_class()
        self.join_community(outsider, "Khadija")
        self.assertEqual(
            outsider.get(f"/communaute/prive/{conversation.pk}/").status_code,
            404,
        )
        self.assertEqual(
            outsider.get(
                f"/communaute/prive/{conversation.pk}/messages/?after=0"
            ).status_code,
            404,
        )

    def test_private_voice_files_are_served_only_to_conversation_participants(self):
        first_profile = self.join_community(self.client, "Amina")
        second_client = self.client_class()
        second_profile = self.join_community(second_client, "Bashir")
        conversation = PrivateConversation.objects.create(
            participant_a=first_profile,
            participant_b=second_profile,
        )
        outsider = self.client_class()
        self.join_community(outsider, "Khadija")

        with tempfile.TemporaryDirectory() as private_audio_root:
            audio_storage = FileSystemStorage(location=private_audio_root)
            voice_field = CommunityMessage._meta.get_field("voice_message")
            with patch.object(voice_field, "storage", audio_storage):
                upload = SimpleUploadedFile(
                    "private-note.webm",
                    b"private audio data",
                    content_type="audio/webm",
                )
                self.client.post(
                    f"/communaute/prive/{conversation.pk}/",
                    {"body": "", "voice_message": upload},
                )
                message = CommunityMessage.objects.get(conversation=conversation)

                authorized = self.client.get(f"/communaute/audio/{message.pk}/")
                self.assertEqual(authorized.status_code, 200)
                self.assertEqual(authorized["Content-Type"], "audio/webm")
                self.assertEqual(
                    authorized["Cache-Control"],
                    "private, no-store",
                )
                self.assertEqual(b"".join(authorized.streaming_content), b"private audio data")

                unauthorized = outsider.get(
                    f"/communaute/audio/{message.pk}/"
                )
                self.assertEqual(unauthorized.status_code, 404)

    def test_publication_manager_requires_staff_login(self):
        response = self.client.get("/gestion/publications/")

        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response["Location"])

    def test_staff_dashboard_searches_and_filters_publications(self):
        user = get_user_model().objects.create_user(
            username="editor",
            password="safe-test-password",
            is_staff=True,
        )
        self.client.force_login(user)
        Publication.objects.create(title="FAQ brouillon", is_published=False)
        Publication.objects.create(title="FAQ publiée", is_published=True)
        Publication.objects.create(title="Autre sujet", is_published=False)

        response = self.client.get(
            "/gestion/publications/",
            {"q": "FAQ", "status": "draft"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "FAQ brouillon")
        self.assertNotContains(response, "FAQ publiée")
        self.assertNotContains(response, "Autre sujet")
        self.assertEqual(response.context["publication_stats"]["total"], 3)
        self.assertEqual(response.context["publication_stats"]["published"], 1)
        self.assertEqual(response.context["publication_stats"]["drafts"], 2)

    def test_staff_can_quickly_publish_or_unpublish_a_post(self):
        user = get_user_model().objects.create_user(
            username="editor",
            password="safe-test-password",
            is_staff=True,
        )
        self.client.force_login(user)
        publication = Publication.objects.create(title="Conseil du jour")

        response = self.client.post(
            f"/gestion/publications/{publication.pk}/statut/?status=published"
        )

        self.assertRedirects(
            response,
            "/gestion/publications/?status=published",
            fetch_redirect_response=False,
        )
        publication.refresh_from_db()
        self.assertFalse(publication.is_published)

    def test_staff_can_create_publication_with_multiple_media_files(self):
        user = get_user_model().objects.create_user(
            username="editor",
            password="safe-test-password",
            is_staff=True,
        )
        self.client.force_login(user)
        image = SimpleUploadedFile("lesson.jpg", b"image content", content_type="image/jpeg")
        audio = SimpleUploadedFile("lesson.mp3", b"audio content", content_type="audio/mpeg")

        with tempfile.TemporaryDirectory() as media_root, override_settings(
            MEDIA_ROOT=media_root
        ):
            response = self.client.post(
                "/gestion/publications/nouvelle/",
                {
                    "title": "Nouvelle leçon",
                    "category": "Formation",
                    "content": "Texte partagé.",
                    "is_published": "on",
                    "media_files": [image, audio],
                },
            )

        self.assertRedirects(
            response,
            "/gestion/publications/",
            fetch_redirect_response=False,
        )
        publication = Publication.objects.get(title="Nouvelle leçon")
        self.assertEqual(publication.attachments.count(), 2)
        self.assertEqual(
            {attachment.kind for attachment in publication.attachments.all()},
            {"image", "audio"},
        )

    def test_publication_file_extension_is_validated(self):
        user = get_user_model().objects.create_user(
            username="editor",
            password="safe-test-password",
            is_staff=True,
        )
        self.client.force_login(user)
        executable = SimpleUploadedFile("script.exe", b"not allowed")

        response = self.client.post(
            "/gestion/publications/nouvelle/",
            {
                "title": "Fichier incorrect",
                "content": "",
                "media_files": [executable],
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Publication.objects.filter(title="Fichier incorrect").exists())
        self.assertContains(response, "Ce format de fichier n’est pas pris en charge.")

    def test_ruqya_page_has_centre_cheikhna_brand_and_safety_note(self):
        response = self.client.get("/ruqya/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Rouqya Chariya — Centre Cheikhna")
        self.assertContains(response, "La Roqya Charia authentique")
        self.assertContains(response, "Assalâmou alaykoum wa rahmatoullâhi wa barakâtouh.")
        self.assertContains(response, "بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ")
        self.assertContains(response, 'src="/static/accueil/centre-cheikhna-logo.png"')
        self.assertContains(response, 'src="/static/accueil/ruqya-cover.webp"')
        self.assertContains(response, "Programme complet de")
        self.assertContains(response, "Première partie — Fondements de la Roqya")
        self.assertContains(response, "Huitième partie — Éthique du raqi")
        self.assertContains(response, "Demander des renseignements")
        self.assertContains(response, "Mal Seïni")
        self.assertContains(response, "7 années d’expérience déclarée")
        self.assertContains(response, 'href="/ruqya/fondateur/"')
        self.assertContains(response, "ne remplacent pas l’avis d’un professionnel de santé")

    def test_founder_page_presents_the_complete_bilingual_biography_content(self):
        response = self.client.get("/ruqya/fondateur/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Biographie officielle de Mal Seïni")
        self.assertEqual(
            len(response.context["site_text"]["ruqya"]["founder_page"]["contents"]),
            10,
        )
        self.assertEqual(
            len(response.context["site_text"]["ruqya"]["founder_page"]["works"]),
            2,
        )
        self.assertContains(response, 'src="/static/accueil/founder-portrait.jpg"')
        self.assertContains(response, 'alt="Portrait de Mal Seïni"')
        self.assertContains(response, "2016–2017")
        self.assertContains(response, "études universitaires en sciences")
        self.assertContains(response, "a exercé les fonctions d’imam et de khatib")
        self.assertContains(response, "Actuellement à N’Djamena")
        self.assertContains(response, "Sept années d’expérience déclarée")
        self.assertContains(response, "sept années d’expérience")
        self.assertContains(response, "non encore publié.")
        self.assertContains(response, "ne constituent pas une qualification médicale")
        self.assertContains(response, 'href="#sciences-islamiques"')
        self.assertContains(response, 'id="predication"')

    def test_language_switcher_translates_pages_and_sets_arabic_direction(self):
        response = self.client.post(
            "/i18n/setlang/",
            {"language": "ar", "next": "/ruqya/"},
        )

        self.assertRedirects(response, "/ruqya/", fetch_redirect_response=False)
        arabic_response = self.client.get("/ruqya/")
        self.assertIn('<html lang="ar" dir="rtl">', arabic_response.content.decode())
        self.assertContains(arabic_response, "الرقية الشرعية الصحيحة،")
        self.assertContains(arabic_response, "مواردنا")
        self.assertContains(arabic_response, "البرنامج الشامل")
        self.assertContains(arabic_response, "الجزء الثامن — أخلاق الراقي")
        self.assertContains(arabic_response, "الرقية الشرعية لا تغني عن العلاج الطبي")
        self.assertContains(arabic_response, "مؤسس المنصة")
        self.assertContains(arabic_response, "مال سيني")
        self.assertContains(arabic_response, "خبرة مُعلنة لسبع سنوات")
        self.assertContains(arabic_response, 'href="/ruqya/fondateur/"')
        arabic_founder = self.client.get("/ruqya/fondateur/")
        self.assertIn('<html lang="ar" dir="rtl">', arabic_founder.content.decode())
        self.assertContains(arabic_founder, "المسار الجامعي والتعليمي")
        self.assertContains(arabic_founder, "مهام الإمامة والخطابة")
        self.assertContains(arabic_founder, "الأمن السيبراني")
        self.assertContains(arabic_founder, "سبع سنوات من الخبرة")
        self.assertContains(arabic_founder, "لم يُنشر بعد")
        self.assertContains(arabic_founder, 'alt="صورة شخصية لمال سيني"')
        arabic_home = self.client.get("/")
        self.assertContains(arabic_home, "مكان صُمم")
        self.assertContains(arabic_home, "إرسال الرسالة")
        self.assertContains(arabic_home, "الأقسام الرئيسية للموقع")
        self.assertContains(arabic_home, "منتدى النقاش الإسلامي")

        response = self.client.post(
            "/i18n/setlang/",
            {"language": "fr", "next": "/"},
        )
        self.assertRedirects(response, "/", fetch_redirect_response=False)
        french_response = self.client.get("/")
        self.assertIn('<html lang="fr" dir="ltr">', french_response.content.decode())
        self.assertContains(french_response, "BIENVENUE AU CENTRE ROUKIA")

    @patch("accueil.views.send_new_contact_notification")
    def test_contact_form_saves_request_and_confirms_submission(self, send_notification):
        response = self.client.post(
            "/",
            {
                "name": "Samira",
                "email": "samira@example.com",
                "phone": "",
                "subject": "Renseignements",
                "message": "Bonjour, je souhaite en savoir plus.",
            },
        )

        self.assertRedirects(response, "/", fetch_redirect_response=False)
        self.assertEqual(ContactRequest.objects.count(), 1)
        self.assertEqual(ContactRequest.objects.get().email, "samira@example.com")
        send_notification.assert_called_once_with()
        follow_response = self.client.get("/")
        self.assertContains(follow_response, "Une notification a été envoyée à l’équipe")

    @patch(
        "accueil.views.send_new_contact_notification",
        side_effect=WhatsAppNotificationError("configuration absente"),
    )
    def test_contact_form_keeps_request_and_reports_notification_failure(
        self, send_notification
    ):
        with self.assertLogs("accueil.views", level="ERROR"):
            response = self.client.post(
                "/",
                {
                    "name": "Samira",
                    "email": "samira@example.com",
                    "phone": "",
                    "subject": "Renseignements",
                    "message": "Bonjour.",
                },
            )

        self.assertRedirects(response, "/", fetch_redirect_response=False)
        self.assertEqual(ContactRequest.objects.count(), 1)
        follow_response = self.client.get("/")
        self.assertContains(follow_response, "l’alerte WhatsApp n’a pas pu être envoyée")
        send_notification.assert_called_once_with()

    def test_invalid_email_does_not_save_contact_request(self):
        response = self.client.post(
            "/",
            {
                "name": "Samira",
                "email": "adresse-invalide",
                "phone": "",
                "subject": "Renseignements",
                "message": "Bonjour.",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(ContactRequest.objects.count(), 0)
        self.assertContains(response, "adresse de courriel valide")


class CommunityForumTests(TestCase):
    def join_forum(self, client, nickname):
        response = client.post(
            "/communaute/entrer/",
            {"nickname": nickname},
        )
        self.assertRedirects(
            response,
            "/communaute/",
            fetch_redirect_response=False,
        )
        return CommunityProfile.objects.get(nickname=nickname)

    def test_member_can_publish_a_voice_topic(self):
        self.join_forum(self.client, "Amina Vocal")
        category = ForumCategory.objects.get(slug="fiqh")

        with tempfile.TemporaryDirectory() as audio_root:
            audio_storage = FileSystemStorage(location=audio_root)
            voice_field = ForumTopic._meta.get_field("voice_message")
            with patch.object(voice_field, "storage", audio_storage):
                upload = SimpleUploadedFile(
                    "topic-note.webm",
                    b"forum voice topic",
                    content_type="audio/webm",
                )
                response = self.client.post(
                    "/communaute/forum/nouveau/",
                    {
                        "category": category.pk,
                        "title": "Question enregistrée",
                        "body": "",
                        "voice_message": upload,
                    },
                )

        topic = ForumTopic.objects.get(title="Question enregistrée")
        self.assertRedirects(
            response,
            f"/communaute/forum/sujet/{topic.pk}/",
            fetch_redirect_response=False,
        )
        self.assertTrue(topic.voice_message)
        self.assertEqual(topic.body, "")

    def create_topic(self, client, category, title="Question sur le tawhid"):
        response = client.post(
            "/communaute/forum/nouveau/",
            {
                "category": category.pk,
                "title": title,
                "body": "Pouvez-vous partager les références utiles ?",
            },
        )
        topic = ForumTopic.objects.get(title=title)
        self.assertRedirects(
            response,
            f"/communaute/forum/sujet/{topic.pk}/",
            fetch_redirect_response=False,
        )
        return topic

    def test_forum_is_public_and_has_seven_seeded_bilingual_categories(self):
        response = self.client.get("/communaute/forum/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(ForumCategory.objects.count(), 7)
        homepage = self.client.get("/")
        self.assertContains(homepage, 'href="/communaute/forum/"')
        for category_name in (
            "Tawhid et Aqida",
            "Fiqh",
            "Hadith et Tafsir",
            "Roqya Chariya",
            "Sira Nabawiyya",
            "Jeunesse et éducation",
            "Débats et échanges",
        ):
            self.assertContains(response, category_name)
        self.assertContains(response, "Lire la charte du forum")
        self.assertContains(response, "Créer un compte")

    def test_members_can_publish_search_and_open_a_profile(self):
        author = self.join_forum(self.client, "Amina Forum")
        category = ForumCategory.objects.get(slug="fiqh")
        topic = self.create_topic(
            self.client,
            category,
            "Question sur la prière",
        )

        search = self.client.get("/communaute/forum/", {"q": "prière"})
        self.assertContains(search, "Question sur la prière")
        self.assertContains(search, "Amina Forum")

        profile = self.client.get(
            f"/communaute/forum/membre/{author.pk}/"
        )
        self.assertContains(profile, "Amina Forum")
        self.assertContains(profile, "Question sur la prière")
        self.assertContains(
            self.client.get(f"/communaute/forum/sujet/{topic.pk}/"),
            "Pouvez-vous partager les références utiles ?",
        )

    def test_replies_notify_topic_author_and_notifications_are_private(self):
        author = self.join_forum(self.client, "Amina")
        topic = self.create_topic(
            self.client,
            ForumCategory.objects.get(slug="hadith-tafsir"),
        )
        responder_client = self.client_class()
        responder = self.join_forum(responder_client, "Bashir")

        response = responder_client.post(
            f"/communaute/forum/sujet/{topic.pk}/",
            {"body": "Voici une référence pour commencer."},
        )

        reply = ForumReply.objects.get(topic=topic)
        self.assertRedirects(
            response,
            f"/communaute/forum/sujet/{topic.pk}/#reponse-{reply.pk}",
            fetch_redirect_response=False,
        )
        notification = ForumNotification.objects.get(recipient=author)
        self.assertEqual(notification.reply_id, reply.pk)
        notifications_page = self.client.get(
            "/communaute/forum/notifications/"
        )
        self.assertContains(notifications_page, "Bashir")
        self.assertContains(notifications_page, topic.title)
        self.assertEqual(
            responder_client.get(
                "/communaute/forum/notifications/"
            ).status_code,
            200,
        )
        notification_target = self.client.get(
            f"/communaute/forum/notifications/{notification.pk}/"
        )
        self.assertRedirects(
            notification_target,
            f"/communaute/forum/sujet/{topic.pk}/#reponse-{reply.pk}",
            fetch_redirect_response=False,
        )
        notification.refresh_from_db()
        self.assertIsNotNone(notification.read_at)

    def test_only_owners_can_edit_or_delete_and_edits_clear_verification(self):
        author = self.join_forum(self.client, "Amina")
        category = ForumCategory.objects.get(slug="tawhid-aqida")
        topic = self.create_topic(self.client, category)
        reply = ForumReply.objects.create(
            topic=topic,
            author=author,
            body="Première réponse.",
            is_verified=True,
        )
        other_client = self.client_class()
        self.join_forum(other_client, "Bashir")

        self.assertEqual(
            other_client.post(
                f"/communaute/forum/sujet/{topic.pk}/modifier/",
                {
                    "category": category.pk,
                    "title": "Tentative de modification",
                    "body": "Ce contenu ne m’appartient pas.",
                },
            ).status_code,
            404,
        )
        self.assertEqual(
            other_client.post(
                f"/communaute/forum/reponse/{reply.pk}/supprimer/"
            ).status_code,
            404,
        )

        edited = self.client.post(
            f"/communaute/forum/reponse/{reply.pk}/modifier/",
            {"body": "Réponse corrigée."},
        )
        self.assertRedirects(
            edited,
            f"/communaute/forum/sujet/{topic.pk}/#reponse-{reply.pk}",
            fetch_redirect_response=False,
        )
        reply.refresh_from_db()
        self.assertEqual(reply.body, "Réponse corrigée.")
        self.assertFalse(reply.is_verified)
        self.assertIsNone(reply.verified_by_id)
        self.assertRedirects(
            self.client.post(
                f"/communaute/forum/sujet/{topic.pk}/supprimer/"
            ),
            "/communaute/forum/",
            fetch_redirect_response=False,
        )
        self.assertFalse(ForumTopic.objects.filter(pk=topic.pk).exists())
        self.assertFalse(ForumReply.objects.filter(pk=reply.pk).exists())

    def test_staff_can_verify_replies_and_resolve_reports_by_hiding_content(self):
        self.join_forum(self.client, "Amina")
        topic = self.create_topic(
            self.client,
            ForumCategory.objects.get(slug="roqya-chariya"),
        )
        reply = ForumReply.objects.create(
            topic=topic,
            author=CommunityProfile.objects.get(nickname="Amina"),
            body="Réponse à relire.",
        )
        reporter_client = self.client_class()
        reporter = self.join_forum(reporter_client, "Bashir")
        report_response = reporter_client.post(
            f"/communaute/forum/signaler/sujet/{topic.pk}/",
            {"reason": "religious", "details": "Merci de vérifier la référence."},
        )
        self.assertRedirects(
            report_response,
            f"/communaute/forum/sujet/{topic.pk}/",
            fetch_redirect_response=False,
        )
        report = ForumReport.objects.get(topic=topic, reported_by=reporter)
        reply_report_response = reporter_client.post(
            f"/communaute/forum/signaler/reponse/{reply.pk}/",
            {"reason": "other", "details": "Vérifier cette réponse."},
        )
        self.assertRedirects(
            reply_report_response,
            f"/communaute/forum/sujet/{topic.pk}/",
            fetch_redirect_response=False,
        )
        reply_report = ForumReport.objects.get(
            reply=reply,
            reported_by=reporter,
        )

        staff_user = get_user_model().objects.create_user(
            username="forum_moderator",
            password="safe-test-password",
            is_staff=True,
        )
        moderator_client = self.client_class()
        moderator_client.force_login(staff_user)
        verification = moderator_client.post(
            "/communaute/forum/moderation/",
            {"action": "verify_reply", "reply_id": reply.pk},
        )
        self.assertRedirects(
            verification,
            "/communaute/forum/moderation/",
            fetch_redirect_response=False,
        )
        reply.refresh_from_db()
        self.assertTrue(reply.is_verified)
        self.assertEqual(reply.verified_by_id, staff_user.pk)
        self.assertContains(
            moderator_client.get(f"/communaute/forum/sujet/{topic.pk}/"),
            "Réponse vérifiée par l’équipe",
        )

        hide_reply = moderator_client.post(
            "/communaute/forum/moderation/",
            {"action": "hide", "report_id": reply_report.pk},
        )
        self.assertRedirects(
            hide_reply,
            "/communaute/forum/moderation/",
            fetch_redirect_response=False,
        )
        reply.refresh_from_db()
        self.assertTrue(reply.is_hidden)
        self.assertNotContains(
            self.client.get(f"/communaute/forum/sujet/{topic.pk}/"),
            "Réponse à relire.",
        )

        moderation = moderator_client.post(
            "/communaute/forum/moderation/",
            {"action": "hide", "report_id": report.pk},
        )
        self.assertRedirects(
            moderation,
            "/communaute/forum/moderation/",
            fetch_redirect_response=False,
        )
        report.refresh_from_db()
        topic.refresh_from_db()
        self.assertEqual(report.status, ForumReport.Status.REVIEWED)
        self.assertEqual(report.resolved_by_id, staff_user.pk)
        self.assertTrue(topic.is_hidden)
        self.assertEqual(
            self.client.get(f"/communaute/forum/sujet/{topic.pk}/").status_code,
            404,
        )

    def test_non_staff_cannot_access_moderation_and_duplicate_reports_are_blocked(self):
        self.join_forum(self.client, "Amina")
        topic = self.create_topic(
            self.client,
            ForumCategory.objects.get(slug="fiqh"),
        )
        reporter = self.client_class()
        self.join_forum(reporter, "Bashir")
        payload = {"reason": "other", "details": ""}

        first = reporter.post(
            f"/communaute/forum/signaler/sujet/{topic.pk}/",
            payload,
        )
        second = reporter.post(
            f"/communaute/forum/signaler/sujet/{topic.pk}/",
            payload,
        )

        self.assertEqual(ForumReport.objects.count(), 1)
        self.assertRedirects(
            second,
            f"/communaute/forum/sujet/{topic.pk}/",
            fetch_redirect_response=False,
        )
        self.assertEqual(
            self.client.get("/communaute/forum/moderation/").status_code,
            302,
        )
        self.assertRedirects(
            first,
            f"/communaute/forum/sujet/{topic.pk}/",
            fetch_redirect_response=False,
        )


class CommunityAudioFormTests(TestCase):
    def test_mobile_audio_container_extensions_are_accepted(self):
        for filename, content_type in (
            ("voice-note.m4a", "audio/mp4"),
            ("voice-note.aac", "audio/aac"),
        ):
            with self.subTest(filename=filename):
                form = CommunityMessageForm(
                    data={"body": ""},
                    files={
                        "voice_message": SimpleUploadedFile(
                            filename,
                            b"audio data",
                            content_type=content_type,
                        )
                    },
                )
                self.assertTrue(form.is_valid(), form.errors)


class WhatsAppNotificationTests(TestCase):
    @override_settings(
        WHATSAPP_ACCESS_TOKEN="test-token",
        WHATSAPP_PHONE_NUMBER_ID="123456789",
        WHATSAPP_API_VERSION="v23.0",
        WHATSAPP_RECIPIENTS=("23594928608", "23585070196"),
        WHATSAPP_TEMPLATE_NAME="website_contact_notification",
        WHATSAPP_TEMPLATE_LANGUAGE="fr",
    )
    @patch("accueil.notifications.urlopen")
    def test_sends_privacy_safe_template_alert_to_each_recipient(self, mock_urlopen):
        mock_response = MagicMock()
        mock_response.status = 200
        mock_urlopen.return_value.__enter__.return_value = mock_response

        send_new_contact_notification()

        self.assertEqual(mock_urlopen.call_count, 2)
        payload = json.loads(mock_urlopen.call_args_list[0].args[0].data)
        self.assertEqual(payload["to"], "23594928608")
        self.assertEqual(payload["type"], "template")
        self.assertNotIn("message", payload)
        self.assertNotIn("email", payload)

    @override_settings(
        WHATSAPP_ACCESS_TOKEN="",
        WHATSAPP_PHONE_NUMBER_ID="",
        WHATSAPP_API_VERSION="",
        WHATSAPP_RECIPIENTS=(),
        WHATSAPP_TEMPLATE_NAME="website_contact_notification",
        WHATSAPP_TEMPLATE_LANGUAGE="fr",
    )
    def test_missing_whatsapp_configuration_is_reported(self):
        with self.assertRaises(WhatsAppNotificationError):
            send_new_contact_notification()
