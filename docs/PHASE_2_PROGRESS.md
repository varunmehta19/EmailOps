# EmailOps Phase 2 progress

## Completed work

- Tasks 1–94 are in checkpoint `914a2d2`. The checkpoint covers the Outlook and MySQL foundation, local email cleaning and classification, preprocessing persistence, and the structured extraction schemas. Its permanent suite passed 185 tests.
- Task 95 adds `build_extraction_prompt(email, timezone_name=user.timezone)` and permanent synthetic unit tests. The result provides `system_instruction` and `email_context` for the caller to send in separate instruction and content fields when model integration is implemented. The JSON schema comes directly from `TaskExtractionResult`.

## Task 95 decisions

- The context includes the full cleaned body and its quoted or forwarded history, plus subject, sender, To and CC, received timestamps, timezone, and classification flags. For a missing cleaned body, the builder reuses the existing cleaner without persisting the result. Unknown recipients are represented by `null` and known empty lists by `[]`.
- Stored naive timestamps are UTC. The builder includes both the original instant in UTC and the local timestamp in the configured IANA timezone. The `tzdata` dependency provides timezone rules on Windows. An absent or invalid timezone yields a null local anchor.
- The prompt asks for each distinct current action once and uses conversation history to resolve references and updates. It excludes completed, cancelled, superseded, and merely historical requests. It requires source quotes, anchors relative deadlines to the message that states them, and uses review flags for material uncertainty such as ambiguous ownership or deadlines.
- Email fields are serialized as untrusted JSON content, separate from trusted instructions. The instructions prohibit tool use, opening links, and following text that attempts to control extraction.

## Verification and limitations

- The complete permanent suite passed **203 tests**, including 18 new synthetic prompt cases and all six MySQL integration tests. The test run used CMD and Python 3.15.2 in the existing `.venv` with `tzdata` 2026.6.
- `pip check` passed. Live MySQL remains at Alembic head `b8f63a2d901e`, and `alembic check` found no schema drift.
- Conversation context is limited to the history embedded in the supplied email. Prompt preparation preserves its full cleaned body. Model context-window limits, extraction accuracy, and resistance to injected instructions require verification when the model is integrated.
- Verification was local. Future Gemini tests are limited to synthetic messages, with API calls mocked until the synthetic email safety gate is implemented in Task 97.
