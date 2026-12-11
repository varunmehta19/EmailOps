"""EmailOps application entry point."""

import argparse
import logging

from app.preprocessing_service import PreprocessingService
from app.sync_service import SyncService


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("msal").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)


def parse_arguments() -> argparse.Namespace:
    """Parse EmailOps command-line arguments."""

    parser = argparse.ArgumentParser(
        description="Synchronize and preprocess Outlook emails."
    )

    parser.add_argument(
        "--preprocess-only",
        type=int,
        metavar="USER_ID",
        help=(
            "Preprocess existing emails for a database user "
            "without contacting Microsoft Graph."
        ),
    )

    return parser.parse_args()


def main() -> int:
    """Execute an EmailOps synchronization and preprocessing cycle."""

    arguments = parse_arguments()

    if arguments.preprocess_only is not None:
        user_id = arguments.preprocess_only

        logger.info(
            "Running local preprocessing for user ID: %d",
            user_id,
        )
    else:
        logger.info("Starting EmailOps synchronization.")

        try:
            service = SyncService()
            result = service.sync_inbox()

            user_id = result["user_id"]

            logger.info(
                "Synchronization mode: %s",
                result["sync_mode"],
            )

            logger.info(
                "Received change entries: %d",
                result["received_count"],
            )

            logger.info(
                "Persisted message entries: %d",
                result["processed_count"],
            )

            logger.info(
                "Removed message entries: %d",
                result["removed_count"],
            )

            logger.info(
                "Synchronization completed at: %s",
                result["synced_at"],
            )

            logger.info(
                "EmailOps synchronization completed successfully."
            )

        except Exception as error:
            logger.error(
                "Synchronization failed. Error type: %s",
                type(error).__name__,
            )

            return 1

    logger.info("Starting local email preprocessing.")

    try:
        preprocessing_result = (
            PreprocessingService.preprocess_user(user_id)
        )

        logger.info(
            "Preprocessed emails: %d",
            preprocessing_result["preprocessed_count"],
        )

        logger.info(
            "Skipped emails in preprocessing batch: %d",
            preprocessing_result["skipped_count"],
        )

        logger.info(
            "Preprocessing failures: %d",
            preprocessing_result["failed_count"],
        )

        if preprocessing_result["failed_count"]:
            logger.warning(
                "Preprocessing completed with failures. "
                "Failed emails remain eligible for retry."
            )

            return 1

        logger.info(
            "EmailOps preprocessing completed successfully."
        )

        return 0

    except Exception as error:
        logger.error(
            "Preprocessing failed. Error type: %s",
            type(error).__name__,
        )

        return 1


if __name__ == "__main__":
    raise SystemExit(main())