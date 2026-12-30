# EmailOps: An AI-Assisted System for Automated Email-to-Task Extraction, Follow-up Tracking, and Smart Reminders

EmailOps is an AI-powered personal task management system that extracts actionable tasks from Microsoft Outlook emails and organizes them into a centralized dashboard.

The system combines natural language processing using Google Gemini with Python-based validation, automated email synchronization, database management, deadline tracking, reminders, and Outlook Calendar integration.

## Project Overview

Important tasks, deadlines, and responsibilities are often scattered across multiple emails. Manually identifying and tracking these obligations can be time-consuming and may result in missed deadlines.

EmailOps addresses this problem by analyzing incoming emails, identifying actionable responsibilities, and converting them into structured personal tasks that users can review, manage, and track.

## Key Features

### Microsoft Outlook Integration

- Microsoft account authentication using OAuth 2.0.
- Email retrieval through Microsoft Graph API.
- Incremental email synchronization using delta queries.
- Manual and automatic email synchronization.
- Detection and reconciliation of updated and deleted emails.
- Access to original Outlook messages.

### Email Preprocessing

- HTML-to-text conversion.
- Email cleaning and classification.
- Preservation of meaningful lists, links, tables, and conversation context.
- Identification of automated messages, newsletters, and calendar messages.
- Preparation of structured email context for AI-based extraction.

### AI-Powered Task Extraction

- Natural language understanding using Google Gemini.
- Extraction of multiple tasks from a single email.
- Identification of task ownership.
- Personal and third-party responsibility classification.
- Absolute and relative deadline recognition.
- Deadline time and timezone handling.
- Automatic priority classification.
- Structured JSON responses.
- Evidence-based validation using Python and Pydantic.
- Detection of uncertain tasks requiring manual review.
- Duplicate task prevention.
- Reconciliation of updated responsibilities within email threads.

### Task Management

- Centralized task management dashboard.
- Personal task organization.
- Task editing and manual priority selection.
- Search, filtering, and sorting.
- Deadline and overdue tracking.
- Task completion and dismissal.
- Review and confirmation of uncertain tasks.
- Preservation of original extraction evidence.

### Reminders and Calendar Integration

- Automatic deadline reminders.
- Overdue task notifications.
- Outlook Calendar integration.
- Automatic creation and reconciliation of managed calendar events.
- Support for date-only and timed deadlines.
- Previous-day reminder scheduling.
- Calendar event updates when associated tasks change.
- Protection of unrelated Outlook Calendar events.

### Dashboard and Settings

- Interactive Streamlit dashboard.
- Microsoft account sign-in and sign-out.
- Dashboard metrics and task summaries.
- Configurable automatic synchronization.
- Notification management.
- Calendar integration preferences.
- Light and dark appearance settings.

## System Architecture

EmailOps follows a modular architecture that separates email retrieval, preprocessing, AI extraction, validation, database operations, backend services, and the user interface.

```mermaid
flowchart TD
    A[Microsoft Outlook] --> B[Microsoft Graph API]
    B --> C[Email Synchronization]
    C --> D[MySQL Email Storage]
    D --> E[Email Cleaning and Classification]
    E --> F[Email Context Preparation]
    F --> G[Google Gemini API]
    G --> H[Structured Task Extraction]
    H --> I[Python and Pydantic Validation]
    I --> J[Ownership and Deadline Resolution]
    J --> K[Task Persistence and Reconciliation]
    K --> L[MySQL Database]
    L <--> M[FastAPI Backend]
    M <--> N[Streamlit Dashboard]
    O[Background Scheduler] --> C
    O --> P[Reminder Service]
    P --> L
    O --> Q[Calendar Synchronization]
    L --> Q
    Q --> R[Microsoft Graph Calendar API]
    R --> S[Outlook Calendar]
```

## Technology Stack

| Technology | Purpose |
| --- | --- |
| Python | Core application development and business logic |
| Streamlit | Interactive frontend dashboard |
| FastAPI | Backend REST API |
| Uvicorn | ASGI application server |
| MySQL | Relational database management |
| SQLAlchemy | Object-relational mapping and database operations |
| PyMySQL | MySQL database connectivity |
| Alembic | Database schema migration management |
| Google Gemini API | AI-powered task extraction |
| Microsoft Graph API | Outlook email and calendar integration |
| MSAL | Microsoft authentication and token management |
| Pydantic | Structured data validation |
| Beautiful Soup | HTML email parsing and cleaning |
| APScheduler | Background job scheduling |
| HTTPX | HTTP communication and API integration |
| HTTPX2 | Additional HTTP transport support |
| python-dotenv | Environment configuration management |
| PyJWT | Authentication token validation |
| Windows DPAPI | Local credential protection |
| pytest | Automated software testing |
| Git and GitHub | Version control and repository management |

## Project Structure

```text
EmailOps/
|
|-- app/
| |-- models/
| |-- __init__.py
| |-- api.py
| |-- api_dependencies.py
| |-- api_server.py
| |-- auth.py
| |-- calendar_api.py
| |-- calendar_events.py
| |-- calendar_graph.py
| |-- calendar_sync.py
| |-- calendar_wake.py
| |-- cleaner.py
| |-- dashboard.css
| |-- dashboard_auth.py
| |-- dashboard_cards.py
| |-- dashboard_client.py
| |-- dashboard_filters.py
| |-- dashboard_login.py
| |-- dashboard_panels.py
| |-- dashboard_sessions.py
| |-- database.py
| |-- database_lease.py
| |-- email_filter.py
| |-- email_service.py
| |-- extraction_deadlines.py
| |-- extraction_evaluation.py
| |-- extraction_ownership.py
| |-- extraction_prompt.py
| |-- extraction_retry.py
| |-- extraction_schemas.py
| |-- extraction_validation.py
| |-- gemini_extractor.py
| |-- graph_client.py
| |-- local_account.py
| |-- local_api_security.py
| |-- local_paths.py
| |-- notification_api.py
| |-- outlook_links.py
| |-- outlook_mailbox.py
| |-- preprocessing_service.py
| |-- real_email_gate.py
| |-- real_email_service.py
| |-- reminder_service.py
| |-- sync_jobs.py
| |-- sync_service.py
| |-- synthetic_email_gate.py
| |-- task_api.py
| |-- task_lifecycle.py
| |-- task_persistence.py
| |-- task_queries.py
| |-- task_reconciliation.py
| |-- task_timing.py
| |-- user_service.py
| |-- work_scheduler.py
| `-- workspace_api.py
|
|-- data/
| `-- synthetic_emails/
|
|-- migrations/
| |-- versions/
| |-- env.py
| |-- README
| `-- script.py.mako
|
|-- tests/
| |-- verification/
| `-- Automated test files
|
|-- .streamlit/
| `-- config.toml
|
|-- .env.example
|-- .gitignore
|-- alembic.ini
|-- dashboard.py
|-- main.py
|-- requirements.txt
`-- README.md
```

The structure above shows the principal application modules and supporting directories.

### Module Description

| Module | Responsibility |
| --- | --- |
| Authentication | Microsoft account authentication, token protection, and dashboard sessions |
| Email Synchronization | Retrieval and reconciliation of Outlook messages |
| Preprocessing | Email cleaning, classification, and context preparation |
| Task Extraction | Gemini API communication and structured task generation |
| Validation | Verification of extracted actions, ownership, deadlines, priority, and supporting evidence |
| Task Management | Task persistence, editing, reconciliation, and lifecycle management |
| Database | SQLAlchemy models, sessions, transactions, and database connectivity |
| Backend API | Communication between application services and the dashboard |
| Dashboard | User interface, task cards, filters, settings, and notifications |
| Scheduler | Automated synchronization and background processing |
| Reminder Service | Deadline and overdue notification management |
| Calendar Integration | Creation and reconciliation of managed Outlook Calendar events |
| Testing | Unit, integration, regression, concurrency, and browser verification |

## Application Workflow

### 1. Authentication

The user signs in using a Microsoft account. MSAL manages Microsoft authentication and authorization, while Microsoft Graph provides access to the authorized Outlook resources.

The dashboard maintains its own authenticated application session.

### 2. Email Synchronization

Microsoft Graph retrieves Outlook Inbox messages and subsequent mailbox changes.

EmailOps stores email information in MySQL and maintains synchronization checkpoints to avoid repeatedly retrieving unchanged messages.

### 3. Email Preprocessing

Retrieved emails are cleaned and classified before extraction.

The preprocessing stage preserves relevant information such as the email subject, sender, recipients, message body, receipt time, and conversation context.

### 4. Task Extraction

Eligible email content is submitted to Google Gemini when real-email extraction is explicitly enabled.

Gemini identifies actionable responsibilities and returns structured task information, including:

- Task title.
- Task owner.
- Deadline.
- Priority.
- Supporting evidence.
- Review requirement.

### 5. Task Validation

The extracted response is validated using Pydantic schemas and Python business logic.

Additional validation checks are performed for:

- Task ownership.
- Source evidence.
- Deadline accuracy.
- Priority classification.
- Duplicate responsibilities.
- Ambiguous or conditional obligations.

Uncertain tasks can be directed to Needs Review rather than being automatically confirmed.

### 6. Database Storage

Validated personal tasks and processing outcomes are stored in MySQL.

Database relationships associate tasks with their source emails and authenticated user.

### 7. Dashboard Management

The Streamlit dashboard communicates with the local FastAPI backend to display and manage tasks.

Users can search, filter, edit, confirm, complete, or dismiss tasks.

### 8. Background Automation

APScheduler coordinates automatic email synchronization, reminder processing, priority refresh, and calendar reconciliation.

When Outlook Calendar integration is authorized and enabled, eligible task deadlines are synchronized with managed calendar events.

## Database Design

EmailOps uses MySQL for persistent storage and SQLAlchemy ORM for database operations.

The principal database entities represent:

| Entity | Description |
| --- | --- |
| User | Microsoft account identity, application preferences, and synchronization state |
| Email | Source email content, metadata, and processing information |
| Task | Extracted responsibilities, ownership, deadlines, priority, and status |
| Reminder | Deadline and overdue notifications |
| Processing Log | Email extraction attempts and processing outcomes |
| Calendar State | Calendar integration preferences and managed event information |

Alembic maintains database schema revisions and supports controlled database upgrades.

## Task Priority Classification

EmailOps supports three priority levels.

| Priority | Description |
| --- | --- |
| High | Explicitly urgent tasks or tasks with reliably established overdue, same-day, or next-day deadlines |
| Normal | Standard tasks without overriding urgency or explicit low-priority instructions |
| Low | Explicitly non-urgent tasks without an overriding near deadline |

Automatic priority is refreshed according to the current date in Indian Standard Time.

Users can manually override task priority. Manual priority selections remain effective until automatic priority is selected again.

## Task Management Views

| View | Description |
| --- | --- |
| Dashboard | Task metrics, summaries, and responsibilities requiring attention |
| My Tasks | Confirmed personal tasks that remain pending |
| Needs Review | Tasks requiring clarification or user confirmation |
| Completed | Tasks marked as completed |
| Discarded | Tasks dismissed by the user |

## Installation and Setup

### Prerequisites

- Windows operating system.
- Python.
- MySQL Server.
- Git.
- Microsoft Outlook account.
- Microsoft Entra application registration.
- Google Gemini API key.

The application is designed for local execution on Windows.

### 1. Clone the Repository

```cmd
git clone https://github.com/varunmehta19/EmailOps.git
cd EmailOps
```

Repository access is required if the repository is private.

### 2. Create a Virtual Environment

```cmd
python -m venv .venv
```

Activate the virtual environment:

```cmd
.venv\Scripts\activate.bat
```

### 3. Install Dependencies

```cmd
python -m pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create a local environment configuration file using the provided template.

```cmd
if not exist .env copy .env.example .env
```

Configure the required values in `.env`.

| Environment Variable | Purpose |
| --- | --- |
| DB_HOST | MySQL server hostname |
| DB_PORT | MySQL server port |
| DB_NAME | Application database name |
| DB_USER | MySQL username |
| DB_PASSWORD | MySQL password |
| MICROSOFT_CLIENT_ID | Microsoft application client ID |
| MICROSOFT_AUTHORITY | Microsoft authentication authority |
| MICROSOFT_GRAPH_BASE_URL | Microsoft Graph API base URL |
| GEMINI_API_KEY | Google Gemini API key |
| GEMINI_MODEL | Gemini model used for extraction |
| LLM_CALL_PAUSE_SECONDS | Delay between extraction requests |
| ENABLE_REAL_EMAIL_EXTRACTION | Enables or disables real-email extraction |

Refer to `.env.example` for the complete configuration template.

Do not commit the local `.env` file, credentials, API keys, or authentication tokens to version control.

### 5. Configure Microsoft Authentication

Register or configure an application in Microsoft Entra ID with the authentication settings required by EmailOps.

The application uses delegated Microsoft Graph permissions for authorized account and email access.

Outlook Calendar permissions are required separately when calendar integration is enabled.

Configure the browser authentication redirect settings to match the application's local dashboard authentication workflow.

### 6. Prepare the Database

Create a dedicated MySQL database and configure its connection details in `.env`.

For a newly created and correctly configured application database, apply the database migrations:

```cmd
.venv\Scripts\python.exe -B -m alembic upgrade head
```

Verify the database revision:

```cmd
.venv\Scripts\python.exe -B -m alembic current
```

Check for database schema differences:

```cmd
.venv\Scripts\python.exe -B -m alembic check
```

For an existing database, verify the configured database target and create a backup before performing any migration.

## Running the Application

Open two separate Windows CMD terminals in the project directory.

### Terminal 1: Start the Backend

```cmd
.venv\Scripts\python.exe -B -m app.api_server
```

The local backend runs at:

```text
http://127.0.0.1:8765
```

### Terminal 2: Start the Dashboard

```cmd
.venv\Scripts\python.exe -B -m streamlit run dashboard.py
```

Open the dashboard in a web browser:

```text
http://localhost:8501/
```

Sign in using the authorized Microsoft account.

To stop either service, press `Ctrl+C` in its terminal.

### Backend Health Check

```cmd
curl http://127.0.0.1:8765/health
```

## Command-Line Interface

EmailOps also supports email processing through its command-line interface.

### Synchronize and Process Emails

```cmd
.venv\Scripts\python.exe -B main.py
```

### View Extraction Status

```cmd
.venv\Scripts\python.exe -B main.py --extraction-status
```

### Synchronize Without AI Extraction

```cmd
.venv\Scripts\python.exe -B main.py --extract-limit 0
```

### Limit Extraction Processing

```cmd
.venv\Scripts\python.exe -B main.py --extract-limit 5
```

### Reconsider Previously Failed Extraction Records

```cmd
.venv\Scripts\python.exe -B main.py --include-history
```

### Process a Specific Eligible Email

```cmd
.venv\Scripts\python.exe -B main.py --email-id EMAIL_ID
```

### View Extraction Evaluation Options

```cmd
.venv\Scripts\python.exe -B -m app.extraction_evaluation --help
```

Real-email extraction requires explicit enablement in the local configuration.

## Outlook Calendar Integration

EmailOps can synchronize eligible personal task deadlines with Outlook Calendar after the user grants the required permissions and enables the integration.

The calendar integration supports:

- Date-only task deadlines.
- Deadlines with specific times.
- Automatic creation of managed appointments.
- Updates following task deadline changes.
- Reconciliation following task completion or dismissal.
- Previous-day reminder scheduling with a 9:00 AM IST target.
- Independent background calendar reconciliation.

Calendar operations are restricted to events managed by EmailOps. Unrelated calendar events are not intended to be modified or removed.

Actual native reminder delivery depends on Outlook and the user's notification settings.

## Security and Privacy

EmailOps incorporates several security and privacy safeguards:

- Microsoft OAuth 2.0 authentication.
- Delegated Microsoft Graph permissions.
- Windows DPAPI protection for local authentication credentials.
- Authenticated dashboard sessions.
- Protected local backend API.
- Loopback-only backend access.
- Environment-based credential configuration.
- Account-scoped email and task operations.
- Structured AI response validation.
- Separation of trusted extraction instructions from untrusted email content.
- Credential-pattern checks before eligible email extraction.
- Restricted synthetic extraction using approved fixtures and integrity checks.
- Sanitized application logging.
- Explicit enablement of real-email extraction.
- Separate authorization for Outlook Calendar operations.

When real-email extraction is enabled, eligible email content and associated extraction metadata are transmitted to the Gemini API for processing.

Credential-pattern checks are safeguards and do not guarantee removal of all sensitive information.

Disabling real-email extraction prevents new real-email transmission through the extraction workflow while retaining local synchronization and preprocessing functionality.

## Error Handling and Reliability

The application includes mechanisms for handling:

- Microsoft Graph API failures.
- Network interruptions.
- Gemini API rate limits.
- Temporary provider unavailability.
- Invalid structured responses.
- Database transaction failures.
- Duplicate extraction attempts.
- Concurrent background operations.
- Interrupted processing and recovery.
- Expired dashboard sessions.
- Calendar synchronization failures.

Bounded retries, provider cooldown handling, database transactions, synchronization checkpoints, and processing-state tracking help maintain consistent application behavior.

## Testing and Verification

EmailOps uses pytest for automated testing and includes dedicated integration and verification utilities.

The test suite covers:

- Email cleaning and classification.
- Outlook synchronization.
- Email deletion handling.
- AI extraction and response validation.
- Task ownership resolution.
- Deadline and priority calculation.
- Duplicate prevention.
- Task lifecycle management.
- Authentication and session management.
- Backend API security.
- Dashboard interactions.
- Reminder generation.
- Outlook Calendar integration.
- Background scheduling.
- Database migrations.
- Concurrency and recovery.

### Verified Results

| Verification Area | Result |
| --- | --- |
| Automated regression tests | 826 passed |
| Database migration verification | Passed |
| Migration upgrade and downgrade rehearsals | Passed |
| Alembic schema consistency | No detected drift |

These results were recorded at the last verified functional baseline.

Automated verification includes synthetic data, mocked external providers, isolated database operations, and integration tests. These results do not imply that every possible real-world email or external service condition has been tested.

### Running the Test Suite

Database integration tests must use the dedicated disposable MySQL verification environment rather than the application database.

Prepare the isolated test schema:

```cmd
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run -m alembic upgrade head
```

Run the automated tests:

```cmd
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run -m pytest -q -ra -p no:cacheprovider --phase3-temp=pytest-readme-first-run
```

Use a fresh temporary verification name for subsequent runs.

### Browser Integration Testing

With the required optional browser testing dependencies installed, run:

```cmd
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run tests\run_browser_integration.py
```

Authentication browser verification:

```cmd
.venv\Scripts\python.exe -B tests\verification\disposable_mysql.py run tests\run_browser_auth.py
```

## AI Extraction Evaluation

The project includes labelled synthetic email datasets and offline evaluation utilities.

Evaluation scenarios include:

- Single-task emails.
- Multiple-task emails.
- Multiple task owners.
- Absolute and relative deadlines.
- Explicit urgency.
- Missing deadlines.
- Ambiguous ownership.
- Forwarded messages.
- Quoted email conversations.
- Conditional responsibilities.
- Duplicate requests.
- Non-actionable messages.

The synthetic datasets and saved evaluation results are available in:

```text
data/synthetic_emails/
```

Historical extraction experiments were conducted across multiple synthetic email cohorts. The original 50-email benchmark recorded a task-level F1 score of 95.45% under its strict evaluation method.

This is a historical benchmark result, not a guaranteed accuracy rate for all real-world emails or the current production workflow.

## Limitations

- AI-generated task extraction may occasionally miss or misinterpret responsibilities.
- Complex email threads and ambiguous language may require manual review.
- Extraction depends on Gemini API availability and usage limits.
- Email and calendar synchronization depend on Microsoft Graph availability.
- Attachment contents are not directly analyzed.
- Calendar integration requires appropriate Microsoft authorization.
- Background automation requires the local backend to remain running.
- The application is designed for local personal task management using one connected Outlook account.
- Automatic switching between AI models is not currently implemented.
- Native Outlook reminder delivery and additional live-service scenarios require further controlled verification.

## Future Enhancements

Potential future improvements include:

- Further extraction accuracy improvements for complex emails.
- AI model fallback and enhanced provider recovery.
- Expanded real-world extraction evaluation.
- Attachment content analysis.
- Support for additional email providers.
- Multi-account task management.
- Expanded deployment options.

## Author

**Varun Mehta**

## Conclusion

EmailOps demonstrates the integration of artificial intelligence, natural language processing, email automation, backend development, relational databases, and interactive dashboard technologies.

By converting email-based responsibilities into structured personal tasks, the system helps users organize their work, monitor deadlines, and manage actionable information more efficiently.
