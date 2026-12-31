import smtplib
from email.message import EmailMessage

from sqlalchemy import select

from app.config import get_settings
from app.engine.definition import DraftEmailStep, SendEmailStep
from app.engine.errors import StepError, TransientError
from app.engine.template import render
from app.llm import get_llm
from app.llm.base import Draft
from app.models import OutboundEmail


def draft(step: DraftEmailStep, ctx):
    example = Draft(
        subject=render(step.subject, ctx.values), body=str(render(step.body, ctx.values))
    )
    result, usage = get_llm().draft(step.brief, render(step.facts, ctx.values), example)
    return result.model_dump(), usage


def send(step: SendEmailStep, ctx):
    recipient = str(render(step.to, ctx.values) or "").strip()
    subject = " ".join(str(render(step.subject, ctx.values)).split())
    if "@" not in recipient or any(c in recipient for c in "\r\n,;"):
        raise StepError(f"'{recipient}' is not a single email address")

    message = ctx.db.scalar(
        select(OutboundEmail).where(
            OutboundEmail.run_id == ctx.run_id, OutboundEmail.step_key == step.key
        )
    )
    if message and message.status == "sending":
        raise StepError(
            "The worker stopped while sending this email, so it may have gone out. "
            "Check the mailbox before sending it again"
        )
    if message is None:
        message = OutboundEmail(
            run_id=ctx.run_id,
            step_key=step.key,
            recipient=recipient,
            subject=subject,
            body=str(render(step.body, ctx.values)),
        )
        ctx.db.add(message)
        if get_settings().smtp_host:
            _deliver(ctx.db, message)
    return {"to": recipient, "subject": subject, "status": message.status}, None


def _deliver(db, message: OutboundEmail) -> None:
    settings = get_settings()
    # Saved before the send: if the process dies mid-send, the row shows it.
    message.status = "sending"
    db.commit()

    mail = EmailMessage()
    mail["From"], mail["To"] = settings.smtp_from, message.recipient
    mail["Subject"] = message.subject
    mail.set_content(message.body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as server:
            server.starttls()
            if settings.smtp_username:
                server.login(settings.smtp_username, settings.smtp_password or "")
            server.send_message(mail)
    except (OSError, smtplib.SMTPException) as error:
        db.delete(message)
        db.commit()
        raise TransientError(f"The mail server refused the message: {error}") from error
    message.status = "sent"
