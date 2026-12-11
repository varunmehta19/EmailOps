# EmailOps workflow

The verified checkpoint at adoption was `ff63670`. Tasks 1–95 were complete, with 203 passing tests.

## Implementation workflow

1. Implement one task at a time according to the agreed Phase 2 roadmap.
2. Inspect the existing implementation before making changes.
3. Create permanent tests and resolve implementation errors.
4. Run the complete regression suite and relevant task-specific verification.
5. Update `docs/PHASE_2_PROGRESS.md` with actual results, decisions, limitations, and pending work.
6. After successful verification, automatically commit the reviewed task-related changes using a professional Git commit message.
7. Automatically push the commit to `origin/main`. The user authorizes these routine commits and pushes for successfully verified tasks without separate task-level approval.
8. Verify that local HEAD and remote main match and the working tree is clean.
9. Report a concise completion summary with the task number, test results, changed files, commit SHA, and progress.
10. Wait for the user's **Done** confirmation before beginning the next task.

## Safety and quality

- Use Windows CMD and the existing `.venv`.
- Never force-push or include unrelated changes.
- Never commit secrets, `.env` files, authentication caches, or real email data.
- Never transmit real Outlook emails to the free Gemini API.
- Use only approved synthetic email content for live Gemini testing, after the Task 97 safety gate is implemented.
- Stop and consult the user for significant architectural changes, destructive actions, unexpected security concerns, or unresolved verification failures.
- Respect operating-system and enterprise security policies.
- Do not bypass required execution approvals.
- Keep responses concise and implementation-focused.

Continue the agreed roadmap through Task 109. At the end of Phase 2, provide a comprehensive handover and stop before beginning Phase 3.



- Prioritize implementation quality and accuracy while minimizing unnecessary token consumption.
- Use Medium reasoning for routine coding, testing and debugging.
- Use Low reasoning for straightforward documentation and Git operations where supported.
- Recommend High reasoning only for complex architecture, security-critical implementation or difficult unresolved bugs.
- Notify me before a task when a higher reasoning setting is genuinely necessary.
- Avoid redundant analysis, repeated repository scans, unnecessary subagents and lengthy responses.
- Never compromise testing, security, accuracy or verification to save usage.