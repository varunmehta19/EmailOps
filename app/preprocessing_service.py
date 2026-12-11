"""Clean and classify persisted emails using local preprocessing."""

import logging

from sqlalchemy import select

from app.cleaner import clean_email_body
from app.database import SessionLocal
from app.email_filter import filter_email
from app.models import Email, EmailStatus, User


logger = logging.getLogger(__name__)

DEFAULT_BATCH_SIZE = 100


class PreprocessingService:
    """Manage local email cleaning and classification."""

    @staticmethod
    def convert_filter_headers(
        headers: dict | None,
    ) -> list[dict[str, str]]:
        """Convert persisted headers to the filter's input format."""

        converted_headers = []

        for name, values in (headers or {}).items():
            for value in values:
                converted_headers.append({
                    "name": name,
                    "value": value,
                })

        return converted_headers

    @staticmethod
    def preprocess_email(email: Email) -> None:
        """Clean and classify an email without external API calls."""

        content_type = email.body_content_type or "text"

        cleaned_body = clean_email_body(
            email.body_raw,
            content_type,
        )

        headers = (
            PreprocessingService.convert_filter_headers(
                email.filter_headers
            )
        )

        result = filter_email(
            sender_email=email.sender_email,
            subject=email.subject,
            cleaned_body=cleaned_body,
            headers=headers,
            message_type=email.graph_message_type,
            has_attachments=email.has_attachments is True,
        )

        flags = list(result.flags)

        if email.has_attachments is None:
            flags.append("attachment_status_unknown")

        if email.subject is None:
            flags.append("subject_unavailable")

        if email.body_raw is None:
            flags.append("raw_body_unavailable")

        if email.body_raw and not email.body_content_type:
            flags.append("body_content_type_unknown")

        if (
            email.body_raw
            and email.body_raw.strip()
            and not cleaned_body
        ):
            flags.append("body_content_unrepresented")

        # Skip only when enough information is available
        # to establish that the email is genuinely empty.
        should_skip = (
            result.should_skip
            and email.has_attachments is False
            and email.subject is not None
            and email.body_raw is not None
            and "body_content_unrepresented" not in flags
        )

        email.body_clean = cleaned_body
        email.classification_flags = flags

        if email.status == EmailStatus.PENDING:
            email.status = (
                EmailStatus.SKIPPED
                if should_skip
                else EmailStatus.PENDING
            )

            email.skip_reason = (
                result.skip_reason
                if should_skip
                else None
            )

        elif (
            email.status == EmailStatus.SKIPPED
            and email.skip_reason == "empty_email"
            and not should_skip
        ):
            email.status = EmailStatus.PENDING
            email.skip_reason = None

    @staticmethod
    def preprocess_user(
        user_id: int,
        batch_size: int = DEFAULT_BATCH_SIZE,
    ) -> dict[str, int]:
        """Preprocess all unclassified emails for a database user."""

        if user_id <= 0:
            raise ValueError("User ID must be positive.")

        if batch_size <= 0:
            raise ValueError("Batch size must be positive.")

        with SessionLocal() as session:
            existing_user_id = session.scalar(
                select(User.id).where(User.id == user_id)
            )

            if existing_user_id is None:
                raise ValueError("Database user does not exist.")

        last_email_id = 0
        preprocessed_count = 0
        skipped_count = 0
        failed_count = 0

        while True:
            with SessionLocal() as session:
                email_ids = session.scalars(
                    select(Email.id)
                    .where(
                        Email.user_id == user_id,
                        Email.id > last_email_id,
                        Email.classification_flags.is_(None),
                    )
                    .order_by(Email.id)
                    .limit(batch_size)
                ).all()

            if not email_ids:
                break

            for email_id in email_ids:
                last_email_id = email_id

                try:
                    with SessionLocal.begin() as session:
                        email = session.scalar(
                            select(Email)
                            .where(
                                Email.id == email_id,
                                Email.user_id == user_id,
                                Email.classification_flags.is_(None),
                            )
                            .with_for_update()
                        )

                        if email is None:
                            continue

                        PreprocessingService.preprocess_email(
                            email
                        )

                        was_skipped = (
                            email.status == EmailStatus.SKIPPED
                        )

                    preprocessed_count += 1

                    if was_skipped:
                        skipped_count += 1

                except Exception as error:
                    failed_count += 1

                    logger.error(
                        "Email preprocessing failed. "
                        "Email ID: %d | Error type: %s",
                        email_id,
                        type(error).__name__,
                    )

        return {
            "user_id": user_id,
            "preprocessed_count": preprocessed_count,
            "skipped_count": skipped_count,
            "failed_count": failed_count,
        }