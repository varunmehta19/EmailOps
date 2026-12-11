
"""EmailOps application entry point."""

import logging

from app.sync_service import SyncService


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("msal").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)


def main() -> int:
    """Execute an Outlook Inbox synchronization cycle."""

    logger.info("Starting EmailOps synchronization.")

    try:
        service = SyncService()
        result = service.sync_inbox()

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

        return 0

    except Exception as error:
        logger.error(
            "Synchronization failed. Error type: %s",
            type(error).__name__,
        )

        return 1


if __name__ == "__main__":
    raise SystemExit(main())
