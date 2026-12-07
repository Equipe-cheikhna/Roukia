import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings


class WhatsAppNotificationError(Exception):
    pass


def send_new_contact_notification():
    access_token = settings.WHATSAPP_ACCESS_TOKEN
    phone_number_id = settings.WHATSAPP_PHONE_NUMBER_ID
    api_version = settings.WHATSAPP_API_VERSION
    recipients = settings.WHATSAPP_RECIPIENTS
    template_name = settings.WHATSAPP_TEMPLATE_NAME
    language = settings.WHATSAPP_TEMPLATE_LANGUAGE

    if not all((access_token, phone_number_id, api_version, recipients)):
        raise WhatsAppNotificationError("La configuration WhatsApp est incomplète.")
    if not phone_number_id.isdigit():
        raise WhatsAppNotificationError("L’identifiant du numéro WhatsApp est invalide.")
    if not re.fullmatch(r"v\d+\.\d+", api_version):
        raise WhatsAppNotificationError("La version de l’API WhatsApp est invalide.")
    if not re.fullmatch(r"[a-z0-9_]+", template_name):
        raise WhatsAppNotificationError("Le nom du modèle WhatsApp est invalide.")
    if not re.fullmatch(r"[a-z]{2}(?:_[A-Z]{2})?", language):
        raise WhatsAppNotificationError("La langue du modèle WhatsApp est invalide.")

    url = (
        f"https://graph.facebook.com/{api_version}/"
        f"{phone_number_id}/messages"
    )
    failures = []

    for recipient in recipients:
        normalized_recipient = re.sub(r"\D", "", recipient)
        if not normalized_recipient:
            failures.append(WhatsAppNotificationError("Un destinataire est invalide."))
            continue

        payload = {
            "messaging_product": "whatsapp",
            "to": normalized_recipient,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {"code": language},
            },
        }
        request = Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            with urlopen(request, timeout=10) as response:
                if not 200 <= response.status < 300:
                    failures.append(
                        WhatsAppNotificationError(
                            "L’API WhatsApp a refusé la notification."
                        )
                    )
        except HTTPError as error:
            failures.append(
                WhatsAppNotificationError(
                    f"L’API WhatsApp a répondu avec le code HTTP {error.code}."
                )
            )
        except (URLError, TimeoutError):
            failures.append(
                WhatsAppNotificationError(
                    "L’API WhatsApp est momentanément inaccessible."
                )
            )

    if failures:
        raise WhatsAppNotificationError(
            "La notification WhatsApp n’a pas pu être envoyée à tous les destinataires."
        ) from failures[0]
