"""EmailOps application entry point."""

import argparse
import logging
from collections import Counter
from time import perf_counter

from app.database import engine
from app.database_lease import database_lease
from app.preprocessing_service import PreprocessingService
from app.real_email_gate import real_email_extraction_enabled
from app.real_email_service import display_extraction, extraction_counts, run_real_email_extraction
from app.sync_service import SyncService
from app.sync_jobs import MAILBOX_LEASE


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
for dependency in ("httpx", "httpx2", "httpcore", "msal"):
    logging.getLogger(dependency).setLevel(logging.WARNING)

logger = logging.getLogger(__name__)


def parse_arguments() -> argparse.Namespace:
    """Parse EmailOps command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Synchronize, preprocess and optionally extract tasks from Outlook emails."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--preprocess-only", type=int, metavar="USER_ID",
                      help="Preprocess stored emails without contacting Graph or Gemini.")
    mode.add_argument("--extraction-status", action="store_true",
                      help="Show the effective real-email setting without provider calls.")
    parser.add_argument("--extract-limit", type=int, metavar="COUNT",
                        help="Optional diagnostic cap; omit to process all eligible email. 0 runs sync only.")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--include-history", action="store_true",
                           help="Deliberately retry non-automatic failures as well as normal eligible work.")
    selection.add_argument("--email-id", type=int, help="Process one eligible stored email from this mailbox.")
    parser.add_argument("--show-extraction-details", action="store_true",
                        help="Print private source content and raw/parsed model results to the console.")
    arguments = parser.parse_args()
    if arguments.extract_limit is not None and arguments.extract_limit < 0:
        parser.error("--extract-limit must be zero or greater.")
    return arguments


def main() -> int:
    """Execute one Outlook sync, preprocessing and extraction cycle."""
    arguments = parse_arguments()
    if arguments.extraction_status:
        print(f"ENABLE_REAL_EMAIL_EXTRACTION={str(real_email_extraction_enabled()).lower()}")
        return 0

    if arguments.preprocess_only is not None:
        return _run(arguments)
    try:
        with database_lease(engine, MAILBOX_LEASE) as lease:
            if not lease:
                logger.warning("A mailbox synchronization is already running.")
                return 1
            return _run(arguments, lease.require)
    except Exception as error:
        logger.error("Mailbox coordination failed (%s).", type(error).__name__)
        return 1


def _run(arguments, ensure_active=None) -> int:
    if arguments.preprocess_only is not None:
        user_id = arguments.preprocess_only
        logger.info("Running local preprocessing for user ID: %d", user_id)
    else:
        logger.info("Starting EmailOps synchronization.")
        try:
            started = perf_counter()
            sync_service = SyncService()
            synced = sync_service.sync_inbox(ensure_active=ensure_active)
            user_id = synced["user_id"]
            logger.info("Outlook authentication and Graph sync succeeded (%s).", synced["sync_mode"])
            logger.info(
                "Graph pages: %s | Changes received: %d | Inserted: %d | Existing IDs upserted: %d | Removal notices: %d",
                synced["graph_pages"], synced["received_count"], synced["inserted_count"],
                synced["updated_count"], synced["removed_count"],
            )
            logger.info("Confirmed deletions purged: %d | Deleted delta messages excluded before storage: %d"
                        " | Mailbox locations deferred: %d",
                        synced["deleted_count"], synced["excluded_deleted_count"], len(synced["deferred_ids"]))
            if synced["checkpoint_saved"]:
                logger.info("Checkpoint saved at %s | Sync seconds: %.3f", synced["synced_at"], perf_counter() - started)
            else:
                logger.warning("Previous checkpoint retained for unresolved Inbox changes.")
        except Exception as error:
            logger.error("Synchronization failed. Error type: %s", type(error).__name__)
            return 1

    logger.info("Starting local email preprocessing.")
    try:
        result = PreprocessingService.preprocess_user(user_id)
        logger.info("Preprocessed: %d | Skipped: %d | Failed: %d",
                    result["preprocessed_count"], result["skipped_count"], result["failed_count"])
        preprocessing_failed = bool(result["failed_count"])
        if preprocessing_failed:
            logger.warning("Preprocessing failures remain eligible for retry.")
    except Exception as error:
        logger.error("Preprocessing failed. Error type: %s", type(error).__name__)
        return 1

    if arguments.preprocess_only is not None:
        return int(preprocessing_failed)
    sync_deferred = bool(synced["deferred_ids"])
    if not real_email_extraction_enabled():
        logger.info("Real-email extraction disabled. Outlook data remains available locally.")
        return int(preprocessing_failed or sync_deferred)
    if arguments.extract_limit == 0:
        logger.info("No outbound extraction requested for this run.")
        return int(preprocessing_failed or sync_deferred)
    try:
        counts = extraction_counts(user_id, synced["inserted_ids"])
        logger.info("Eligible: %d | Previously pending: %d | Retryable failures: %d | Other failures excluded: %d",
                    counts["eligible"], counts["previously_pending"], counts["retryable"],
                    counts["ineligible_failures"])
        if not counts["eligible"] and not (arguments.include_history or arguments.email_id is not None):
            logger.info("No eligible emails selected for extraction.")
            return int(preprocessing_failed or sync_deferred)
        started = perf_counter()
        outcomes: Counter[str] = Counter()
        tokens: Counter[str] = Counter()
        submitted = 0
        persisted_tasks = 0
        reconciled_tasks = 0
        provider_stop = None
        results = run_real_email_extraction(
            user_id, limit=arguments.extract_limit, include_history=arguments.include_history,
            email_id=arguments.email_id, capture_details=arguments.show_extraction_details,
            mailbox=sync_service.mailbox, deferred_ids=synced["deferred_ids"],
            ensure_active=ensure_active,
        )
        for item in results:
            display_extraction(item, details=arguments.show_extraction_details)
            outcomes[item["outcome"]] += 1
            persisted_tasks += item.get("persisted_tasks", 0)
            reconciled_tasks += item.get("reconciled_tasks", 0)
            trace = item["trace"]
            attempts = trace.get("attempts", [])
            submitted += bool(attempts)
            tokens.update({key: count for key, count in trace.get("usage", {}).items() if count is not None})
            if item["outcome"] == "temporary_failure":
                provider_stop = (item["error"], attempts[-1].get("http_status") if attempts else None)
        remaining = extraction_counts(user_id)
        deferred = outcomes["outlook_deferred"]
        deleted = outcomes["deleted"]
        failed = outcomes.total() - outcomes["tasks_found"] - outcomes["no_tasks"] - deferred - deleted
        logger.info("Submitted to Gemini: %d | Tasks found: %d | Successful empty: %d | Failed: %d",
                    submitted, outcomes["tasks_found"], outcomes["no_tasks"], failed)
        logger.info("Pre-request Outlook checks: %d deleted | %d deferred", deleted, deferred)
        logger.info("Personal tasks persisted: %d | Existing tasks updated: %d",
                    persisted_tasks, reconciled_tasks)
        logger.info("Remaining eligible: %d (%d pending, %d retryable) | Reported tokens: %s | Extraction seconds: %.3f",
                    remaining["eligible"], remaining["pending"], remaining["retryable"],
                    dict(tokens), perf_counter() - started)
        if provider_stop:
            logger.warning("Provider stopped processing for this run: %s | HTTP status: %s", *provider_stop)
        elif remaining["eligible"]:
            logger.info("Deferred, unselected, locked or newly arrived records remain eligible for a later run.")
        return int(bool(preprocessing_failed or failed or deferred or sync_deferred))
    except Exception as error:
        logger.error("Extraction stopped. Error type: %s", type(error).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
