"""
Transport layer for the client validation email. Used by Agent6.

Composition (deciding what the email actually says) lives in
agents/agent6_client_validator.py, which uses an LLM (via
integrations/ollama_client.py) to write a context-aware subject/body.
This module only knows how to (a) build a safe static fallback email if
that LLM call fails, and (b) actually send whatever subject/body it's
given, via SendGrid.

Note: the client does NOT reply to the email itself -- it points them to
the desktop app, where the actual approve/reject/feedback action happens
(POST /posts/{post_id}/validate).
"""

from config import MOCK_MODE, SENDGRID_API_KEY, SENDER_EMAIL
from utils.logger import get_logger

logger = get_logger("EmailClient")


class EmailSendError(Exception):
    """Raised when SendGrid rejects or fails to send the email."""


def build_fallback_email(visual_url: str, caption: str, post_id: str) -> dict:
    """Plain, non-LLM email used only if Agent6's LLM-based composition
    fails outright (e.g. Ollama server unreachable). Keeps the pipeline
    able to still notify the client even when the local model is down."""
    subject = "Une nouvelle publication attend votre validation"
    body = (
        "Bonjour,\n\n"
        "Une nouvelle publication a ete preparee pour votre marque et est prete "
        "a etre revue.\n\n"
        f"Visuel : {visual_url}\n"
        f"Texte : {caption}\n\n"
        "Merci de vous rendre sur l'application pour l'approuver ou la rejeter.\n"
        "En cas de rejet, vous pourrez laisser un commentaire expliquant ce qui "
        "doit etre change -- nos agents s'en serviront pour ajuster automatiquement "
        "la publication avant de vous la soumettre a nouveau.\n\n"
        f"Reference de la publication : {post_id}"
    )
    return {"subject": subject, "body": body}


def send_validation_email(client_email: str, subject: str, body: str) -> bool:
    """Sends the (already-composed) validation email via SendGrid.

    Returns True on success. Raises EmailSendError on any failure (bad
    API key, unverified sender, network issue, non-2xx response) so the
    caller can decide how to handle it -- Agent6 lets this propagate,
    since a validation request that was never actually sent should not be
    silently treated as sent.
    """
    
    if MOCK_MODE or not SENDGRID_API_KEY:
        logger.info(f"MOCK_MODE: would email {client_email}\nSubject: {subject}\nBody:\n{body}")
        return True

    # Imported lazily: MOCK_MODE (the default, no-credentials-needed path)
    # shouldn't require sendgrid/python_http_client to even be installed.
    from python_http_client.exceptions import HTTPError
    from sendgrid import SendGridAPIClient
    from sendgrid.helpers.mail import Mail

    message = Mail(
        from_email=SENDER_EMAIL,
        to_emails=client_email,
        subject=subject,
        plain_text_content=body,
    )

    try:
        sg = SendGridAPIClient(SENDGRID_API_KEY)
        response = sg.send(message)
    except HTTPError as exc:
        # python_http_client raises this for any non-2xx response;
        # exc.body has SendGrid's error detail (bad sender, invalid
        # recipient, quota exceeded, etc.)
        raise EmailSendError(f"SendGrid rejected the email (status {exc.status_code}): {exc.body}") from exc
    except Exception as exc:
        raise EmailSendError(f"Failed to send validation email via SendGrid: {exc}") from exc

    if response.status_code >= 300:
        raise EmailSendError(f"SendGrid returned unexpected status {response.status_code}: {response.body}")

    logger.info(f"Validation email sent to {client_email} (SendGrid status {response.status_code})")
    return True