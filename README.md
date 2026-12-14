# Automatic Email & Attachment Saver

An automated Python solution that connects to **Gmail** and a **secondary custom-domain IMAP account** (SSL or STARTTLS), monitors incoming messages from registered clients, downloads email attachments into existing client folders organized by `<year>/<month>`, generates an archival PDF summary of each email and its attachments, and **preserves each touched email's original read/unread (`\Seen`/`UNSEEN`) state**.

---

## Key Features

1. **Dual IMAP Account Support (`config.py` / `gmail_fetcher.py` / `main.py`)**
   - **Primary Account (Gmail)**: Connects via IMAP SSL (default `imap.gmail.com:993`) using `GMAIL_USER` and `GMAIL_APP_PASSWORD`, tracked in `state.json`.
   - **Secondary Account (Custom Domain)**: Connects via IMAP SSL or STARTTLS on port `143` (with a 30s timeout) using `IMAP2_SERVER`, `IMAP2_PORT`, `IMAP2_USER`, and `IMAP2_APP_PASSWORD`, tracked separately in `state_cba.json` (`STATE2_FILE_NAME`).

2. **Client Management from Excel (`clients.py` / `Firmy.xlsx`)**
   - Reads clients from an `.xlsx` workbook (`Firmy.xlsx` by default, configurable via `CLIENTS_FILE_NAME`) with columns: `NIP`, `Nazwa skrócona`, `Adres email`, and optional `Nazwa Firmy`.
   - Supports multiple email addresses in a single cell (separated by `;`, `,`, `|`, or whitespace), case-insensitive matching, and NIP normalization.
   - Logs warnings for rows missing an email address and ignores emails from unknown senders.

3. **Smart State Tracking & Audit Log (`state_manager.py`)**
   - **First Run**: Automatically looks back **12 hours** (`FIRST_RUN_LOOKBACK_HOURS`) for incoming emails.
   - **Subsequent Runs**: Looks back to `last_connection_time` combined with an immutable deduplication ledger per account (`state.json` and `state_cba.json`), using RFC 822 `Message-ID` headers with a `sha256` hash fallback when `Message-ID` is missing.
   - **Connection Audit**: Records every connection attempt, timestamp, number of messages processed, and attachments saved in `email_saving.log`.
   - *Why this design?* IMAP's native `SINCE` query only filters with calendar-day granularity. Pairing day-level IMAP filtering with exact timestamp comparison and `Message-ID` / `sha256` deduplication prevents duplicate downloads and missed emails.

4. **Original Read/Unread Status Preservation (`gmail_fetcher.py`)**
   - Uses `(FLAGS BODY.PEEK[])` during message inspection so IMAP does not auto-mark emails as read while capturing each message's initial `\Seen` flag.
   - Tracks every message ID touched during the fetch cycle along with whether it was already read or unread.
   - In the `finally` block, restores every touched message to its original state (`+FLAGS (\Seen)` if it was already read by a human, `-FLAGS (\Seen)` if it was unseen).

5. **Dynamic Folder Routing (`folder_manager.py`)**
   - **Existing Client Folder Only**: Uses regular expressions to scan `SHARED_FOLDER_ROOT` for an existing folder containing the client's NIP (e.g., `Firma ABC - 1234567890` or `1234567890`). **Never creates a new client folder** — if no matching client folder exists, the script logs a warning, skips saving for that email, and preserves its read/unread status.
   - **Year & Monthly Subfolder (`<client_folder>/<year>/<month>`)**:
     - **1st to 20th (`MONTH_CUTOFF_DAY`)**: Routed to the **previous month** (e.g., Oct 1–20 -> `2026/9`; Jan 1–20 rolls back to `<year - 1>/12`, e.g., `2026/12`).
     - **21st to end of the month**: Routed to the **current month and year** (e.g., Oct 21–31 -> `2026/10`).
     - Reuses existing unpadded (`1`..`12`) or zero-padded (`01`..`12`) month folders; otherwise creates `<year>/<month>` inside the existing client folder.
   - **Flat Attachment Structure**: All attachments and the PDF summary are placed directly into the `<year>/<month>` subfolder without extra nested folders.

6. **Direct PDF Generation (`pdf_generator.py`)**
   - Generated directly in Python using `fpdf2` immediately after parsing MIME attachments.
   - Named cleanly: `<YYYY-MM-DD_HH-MM-SS>_<Subject>.pdf`.
   - Contains: Header banner, Sender details, Client NIP, Subject, Date/Time, Message-ID, full email body text, and an **attachment summary table** listing original filenames, saved filenames, and file sizes.
   - Uses Windows TrueType fonts (`C:/Windows/Fonts/arial.ttf`) to support Polish diacritics (`ą, ć, ę, ł, ń, ó, ś, ź, ż`).

7. **Automated Windows Task Scheduler Setup**
   - Includes `run_email_saving.bat` and `setup_task_scheduler.ps1` to schedule the script to run every 1 hour silently in the background.

---

## Project Structure

```
automatic-email-saving/
├── config.py                 # Central configuration loaded from .env or defaults
├── clients.py                # Client class & ClientManager (.xlsx parsing & sender lookup)
├── folder_manager.py         # Existing client folder lookup (NIP regex) & <year>/<month> routing
├── email_parser.py           # MIME decoding, plain text/HTML conversion & attachment extractor
├── pdf_generator.py          # PDF generator (fpdf2) with header, body & attachment summary
├── state_manager.py          # State persistence (state.json / state_cba.json) & audit logging
├── gmail_fetcher.py          # IMAP SSL/STARTTLS client, search, filter & \Seen state preservation
├── main.py                   # Main CLI entrypoint (primary Gmail + secondary domain cycle)
├── Firmy.xlsx                # Active clients workbook (NIP, Nazwa skrócona, Adres email, Nazwa Firmy)
├── requirements.txt          # Python dependencies (fpdf2, python-dotenv, pytest, openpyxl)
├── .env.example              # Template environment variables
├── run_email_saving.bat      # Windows batch file for Task Scheduler
├── setup_task_scheduler.ps1  # Automated Task Scheduler registration script
└── tests/                    # Unit and integration test suite (pytest)
    ├── test_clients.py
    ├── test_folder_manager.py
    ├── test_email_parser.py
    ├── test_pdf_generator.py
    ├── test_state_manager.py
    ├── test_gmail_fetcher.py
    └── test_main.py
```

---

## Quick Start & Setup

### 1. Requirements & Dependencies
Ensure Python 3.10+ is installed. Initialize a virtual environment:
```bash
python -m venv venv
# on Windows (PowerShell / cmd):
.\venv\Scripts\activate
# or on Linux/macOS:
source venv/bin/activate
```
Install dependencies:
```bash
pip install -r requirements.txt
```

### 2. Configure Email Accounts (`.env`)
1. For Gmail, enable **2-Step Verification** on your Google Account ([Google Account Security](https://myaccount.google.com/security)) and generate an **App Password** ([Google App Passwords](https://myaccount.google.com/apppasswords)).
2. Create a `.env` file from `.env.example`:
   ```bash
   cp .env.example .env
   ```
3. Fill in credentials and paths in `.env`:
   ```env
   # Primary Gmail account
   GMAIL_USER=your_email@gmail.com
   GMAIL_APP_PASSWORD=abcdefghijklmnop
   IMAP_SERVER=imap.gmail.com
   IMAP_PORT=993

   # Secondary custom-domain account (optional in loop, validated in Config.validate)
   IMAP2_SERVER=mail.yourdomain.pl
   IMAP2_PORT=143
   IMAP2_USER=biuro@yourdomain.pl
   IMAP2_APP_PASSWORD=your_domain_password
   STATE2_FILE_NAME=state_cba.json

   # Storage & clients
   SHARED_FOLDER_ROOT=D:\automatic-email-saving\shared_folder
   CLIENTS_FILE_NAME=Firmy.xlsx
   ONLY_UNSEEN=False
   MONTH_CUTOFF_DAY=20
   ```

### 3. Prepare Clients Workbook (`Firmy.xlsx`)
Ensure `Firmy.xlsx` contains a header row with at least:
- `NIP`
- `Nazwa skrócona`
- `Adres email` (supports one or multiple addresses separated by `;`, `,`, `|`, or spaces)
- `Nazwa Firmy` (optional)

Also make sure each client already has a folder under `SHARED_FOLDER_ROOT` whose name includes their NIP (e.g., `Firma ABC - 1234567890`). The script will add `<year>/<month>` subfolders inside existing client folders, and will never create new client folders automatically.

### 4. Verify Configuration
```bash
python main.py --check-config
```
Displays loaded primary/secondary settings and parsed clients without connecting to IMAP.

To reset both state files (`state.json` and `state_cba.json`) and trigger a fresh 12-hour lookback on the next run:
```bash
python main.py --reset-state
```

### 5. Run the Tests
```bash
python -m pytest -v
```

### 6. Run Manually
```bash
python main.py
```

---

## Automating Every 1 Hour (Windows Task Scheduler)

### Option A: Automated via PowerShell (Recommended)
Open PowerShell as **Administrator** and run:
```powershell
powershell -ExecutionPolicy Bypass -File .\setup_task_scheduler.ps1
```
This registers a task named `GmailAutomaticEmailSaver` that executes `run_email_saving.bat` every 1 hour indefinitely.

### Option B: Manual Setup in Task Scheduler UI (`taskschd.msc`)
1. Press `Win + R`, type `taskschd.msc`, and press Enter.
2. Click **Create Task...**
3. On the **General** tab:
   - Name: `GmailAutomaticEmailSaver`
   - Check *Run whether user is logged on or not* (optional) or *Run only when user is logged on*.
4. On the **Triggers** tab:
   - New Trigger -> Begin the task: *On a schedule*.
   - Daily, Recur every 1 days.
   - In Advanced settings: check **Repeat task every: 1 hour** for a duration of **Indefinitely**.
5. On the **Actions** tab:
   - Action: *Start a program*.
   - Program/script: browse and select `run_email_saving.bat`.
   - Start in (optional): `D:\automatic-email-saving`.
6. Click **OK** to save.

---

## Design Note: Log Timestamp vs. Last Read Email Data

**Why combining BOTH is the safest approach:**
1. **Relying solely on a connection timestamp** has an inherent flaw: IMAP `SEARCH SINCE` only filters by *calendar day* (not hours or minutes), and email server arrival clocks can vary by a few seconds.
2. **Relying solely on message sequence numbers or UIDs** is risky because sequence numbers shift when emails are deleted or moved, and IMAP `UIDVALIDITY` can change if mailboxes are rebuilt.
3. **Implementation**:
   - Each account's state file (`state.json` / `state_cba.json`) stores the exact `last_connection_time` timestamp and a set of `processed_ids` (`Message-ID` or `sha256` fallback).
   - On each run, the IMAP query retrieves emails from the target date window, Python filters emails newer than `last_connection_time`, and checks them against `processed_ids`.
