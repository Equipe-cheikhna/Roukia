from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from pathlib import Path

from .models import (
    CommunityMessage,
    CommunityProfile,
    ContactRequest,
    ForumCategory,
    ForumReply,
    ForumReport,
    ForumTopic,
    Publication,
    PublicationComment,
)


class ContactRequestForm(forms.ModelForm):
    voice_message = forms.FileField(
        label="Joindre ou enregistrer un message vocal",
        required=False,
        validators=[],
        widget=forms.FileInput(attrs={"accept": "audio/*", "capture": "user"}),
    )

    class Meta:
        model = ContactRequest
        fields = ("name", "email", "phone", "subject", "message", "voice_message")
        widgets = {
            "name": forms.TextInput(attrs={"autocomplete": "name"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "phone": forms.TextInput(attrs={"autocomplete": "tel"}),
            "message": forms.Textarea(attrs={"rows": 5, "maxlength": "2000"}),
        }

    def clean(self):
        cleaned_data = super().clean()
        message = (cleaned_data.get("message") or "").strip()
        voice_message = cleaned_data.get("voice_message")
        if voice_message:
            extension = Path(voice_message.name).suffix.lower()
            if extension not in COMMUNITY_AUDIO_EXTENSIONS:
                raise forms.ValidationError(
                    "Choisissez un fichier audio MP3, M4A, OGG, WAV, WEBM ou AAC."
                )
            if voice_message.size > MAX_COMMUNITY_AUDIO_SIZE:
                raise forms.ValidationError(
                    "Un message vocal ne peut pas dépasser 15 Mo."
                )
        if not message and not voice_message:
            raise forms.ValidationError(
                "Choisissez Message pour écrire ou Vocal pour enregistrer une note."
            )
        cleaned_data["message"] = message
        return cleaned_data


PUBLICATION_FILE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".gif", ".webp",
    ".mp4", ".webm", ".mov",
    ".mp3", ".wav", ".ogg", ".m4a",
    ".pdf", ".doc", ".docx", ".odt", ".ppt", ".pptx",
    ".xls", ".xlsx", ".txt",
}
MAX_PUBLICATION_FILES = 8
MAX_PUBLICATION_FILE_SIZE = 100 * 1024 * 1024


def validate_publication_file(uploaded_file):
    extension = Path(uploaded_file.name).suffix.lower()
    if extension not in PUBLICATION_FILE_EXTENSIONS:
        raise forms.ValidationError(
            "Ce format de fichier n’est pas pris en charge."
        )
    if uploaded_file.size > MAX_PUBLICATION_FILE_SIZE:
        raise forms.ValidationError(
            "Chaque fichier doit peser au maximum 100 Mo."
        )


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    widget = MultipleFileInput

    def clean(self, data, initial=None):
        if data in self.empty_values:
            return []
        files = data if isinstance(data, (list, tuple)) else [data]
        if len(files) > MAX_PUBLICATION_FILES:
            raise forms.ValidationError(
                "Vous pouvez ajouter jusqu’à 8 fichiers par publication."
            )
        return [super().clean(uploaded_file, initial) for uploaded_file in files]


class PublicationForm(forms.ModelForm):
    media_files = MultipleFileField(
        label="Photos, vidéos, audios ou documents",
        required=False,
        validators=[validate_publication_file],
        help_text="Jusqu’à 8 fichiers, 100 Mo maximum chacun.",
    )

    class Meta:
        model = Publication
        fields = ("title", "category", "content", "is_published")
        labels = {
            "title": "Titre",
            "category": "Rubrique (facultatif)",
            "content": "Texte",
            "is_published": "Afficher cette publication sur le site",
        }
        widgets = {
            "title": forms.TextInput(attrs={"autocomplete": "off"}),
            "category": forms.TextInput(attrs={"autocomplete": "off"}),
            "content": forms.Textarea(attrs={"rows": 8}),
        }


class PublicationCommentForm(forms.ModelForm):
    website = forms.CharField(
        required=False,
        label="",
        widget=forms.TextInput(
            attrs={
                "class": "comment-honeypot",
                "tabindex": "-1",
                "autocomplete": "off",
                "aria-hidden": "true",
            }
        ),
    )

    class Meta:
        model = PublicationComment
        fields = ("author_name", "body", "website")
        labels = {
            "author_name": "Votre nom ou pseudonyme",
            "body": "Votre commentaire",
        }
        widgets = {
            "author_name": forms.TextInput(
                attrs={"autocomplete": "nickname", "maxlength": "80"}
            ),
            "body": forms.Textarea(attrs={"rows": 5, "maxlength": "2000"}),
        }

    def clean_website(self):
        if self.cleaned_data["website"]:
            raise forms.ValidationError(
                "Une erreur est survenue. Veuillez réessayer."
            )
        return ""


class CommunityNicknameForm(forms.Form):
    nickname = forms.CharField(
        label="Choisissez un pseudonyme",
        min_length=3,
        max_length=30,
        widget=forms.TextInput(
            attrs={
                "autocomplete": "nickname",
                "placeholder": "Ex. Amina",
                "maxlength": "30",
            }
        ),
    )

    def clean_nickname(self):
        nickname = self.cleaned_data["nickname"].strip()
        if not all(char.isalnum() or char in " _.-" for char in nickname):
            raise forms.ValidationError(
                "Utilisez des lettres, chiffres, espaces, points ou tirets."
            )
        if CommunityProfile.objects.filter(nickname__iexact=nickname).exists():
            raise forms.ValidationError("Ce pseudonyme est déjà utilisé.")
        return nickname


class CommunityRegistrationForm(UserCreationForm):
    nickname = forms.CharField(
        label="Pseudonyme dans la communauté",
        min_length=3,
        max_length=30,
        widget=forms.TextInput(
            attrs={"autocomplete": "nickname", "maxlength": "30"}
        ),
    )
    email = forms.EmailField(
        label="Adresse e-mail (facultative)",
        required=False,
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
    )

    def __init__(self, *args, guest_profile=None, **kwargs):
        self.guest_profile = guest_profile
        super().__init__(*args, **kwargs)
        self.order_fields(
            ("username", "nickname", "email", "password1", "password2")
        )
        self.fields["username"].label = "Nom de compte"
        self.fields["password1"].label = "Mot de passe"
        self.fields["password2"].label = "Confirmer le mot de passe"

    def clean_nickname(self):
        nickname = self.cleaned_data["nickname"].strip()
        if not all(char.isalnum() or char in " _.-" for char in nickname):
            raise forms.ValidationError(
                "Utilisez des lettres, chiffres, espaces, points ou tirets."
            )
        existing_profiles = CommunityProfile.objects.filter(
            nickname__iexact=nickname
        )
        if self.guest_profile:
            existing_profiles = existing_profiles.exclude(pk=self.guest_profile.pk)
        if existing_profiles.exists():
            raise forms.ValidationError("Ce pseudonyme est déjà utilisé.")
        return nickname

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username", "nickname", "email")


class CommunityLoginForm(AuthenticationForm):
    username = forms.CharField(
        label="Nom de compte",
        widget=forms.TextInput(attrs={"autofocus": True, "autocomplete": "username"}),
    )
    password = forms.CharField(
        label="Mot de passe",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )


class CommunityPrivateStartForm(forms.Form):
    nickname = forms.CharField(
        label="Pseudonyme du participant",
        min_length=3,
        max_length=30,
        widget=forms.TextInput(
            attrs={
                "autocomplete": "off",
                "placeholder": "Saisissez son pseudonyme",
                "maxlength": "30",
            }
        ),
    )


COMMUNITY_AUDIO_EXTENSIONS = {".mp3", ".m4a", ".ogg", ".wav", ".webm", ".aac"}
MAX_COMMUNITY_AUDIO_SIZE = 15 * 1024 * 1024


def validate_community_audio(uploaded_file):
    extension = Path(uploaded_file.name).suffix.lower()
    if extension not in COMMUNITY_AUDIO_EXTENSIONS:
        raise forms.ValidationError(
            "Choisissez un fichier audio MP3, M4A, OGG, WAV, WEBM ou AAC."
        )
    if uploaded_file.size > MAX_COMMUNITY_AUDIO_SIZE:
        raise forms.ValidationError(
            "Un message vocal ne peut pas dépasser 15 Mo."
        )


class CommunityMessageForm(forms.ModelForm):
    voice_message = forms.FileField(
        label="Joindre ou enregistrer un message vocal",
        required=False,
        validators=[validate_community_audio],
        widget=forms.FileInput(
            attrs={
                "accept": "audio/*",
                "capture": "user",
            }
        ),
    )

    class Meta:
        model = CommunityMessage
        fields = ("body", "voice_message")
        labels = {"body": "Votre message"}
        widgets = {
            "body": forms.Textarea(
                attrs={
                    "rows": 3,
                    "maxlength": "2000",
                    "placeholder": "Écrivez votre message...",
                }
            )
        }

    def clean(self):
        cleaned_data = super().clean()
        body = (cleaned_data.get("body") or "").strip()
        voice_message = cleaned_data.get("voice_message")
        if not body and not voice_message:
            raise forms.ValidationError(
                "Écrivez un message ou ajoutez un audio avant d’envoyer."
            )
        cleaned_data["body"] = body
        return cleaned_data


class ForumTopicForm(forms.ModelForm):
    voice_message = forms.FileField(
        label="Joindre ou enregistrer un message vocal",
        required=False,
        widget=forms.FileInput(attrs={"accept": "audio/*", "capture": "user"}),
    )

    class Meta:
        model = ForumTopic
        fields = ("category", "title", "body", "voice_message")
        labels = {
            "category": "Rubrique",
            "title": "Titre du sujet",
            "body": "Votre question ou votre sujet",
        }
        widgets = {
            "title": forms.TextInput(attrs={"maxlength": "180"}),
            "body": forms.Textarea(
                attrs={
                    "rows": 8,
                    "maxlength": "10000",
                    "placeholder": "Présentez votre question avec respect et, si possible, ses références.",
                }
            ),
        }

    def clean(self):
        cleaned_data = super().clean()
        body = (cleaned_data.get("body") or "").strip()
        voice_message = cleaned_data.get("voice_message")
        if voice_message:
            extension = Path(voice_message.name).suffix.lower()
            if extension not in COMMUNITY_AUDIO_EXTENSIONS:
                raise forms.ValidationError(
                    "Choisissez un fichier audio MP3, M4A, OGG, WAV, WEBM ou AAC."
                )
            if voice_message.size > MAX_COMMUNITY_AUDIO_SIZE:
                raise forms.ValidationError(
                    "Un message vocal ne peut pas dépasser 15 Mo."
                )
        if not body and not voice_message:
            raise forms.ValidationError(
                "Choisissez Message pour écrire ou Vocal pour enregistrer une note."
            )
        cleaned_data["body"] = body
        return cleaned_data

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = ForumCategory.objects.filter(
            is_active=True
        )

    def clean_title(self):
        return self.cleaned_data["title"].strip()

    def clean_body(self):
        return self.cleaned_data["body"].strip()


class ForumReplyForm(forms.ModelForm):
    class Meta:
        model = ForumReply
        fields = ("body",)
        labels = {"body": "Votre réponse"}
        widgets = {
            "body": forms.Textarea(
                attrs={
                    "rows": 5,
                    "maxlength": "5000",
                    "placeholder": "Restez courtois et apportez des références lorsque c’est possible.",
                }
            )
        }

    def clean_body(self):
        return self.cleaned_data["body"].strip()


class ForumReportForm(forms.ModelForm):
    class Meta:
        model = ForumReport
        fields = ("reason", "details")
        labels = {
            "reason": "Motif du signalement",
            "details": "Précisions (facultatif)",
        }
        widgets = {
            "details": forms.Textarea(
                attrs={"rows": 3, "maxlength": "1000"}
            )
        }
