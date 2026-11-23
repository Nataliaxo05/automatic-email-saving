# Gmail Automatic Email & Attachment Saver

An automated Python solution that connects to Gmail via IMAP SSL, monitors incoming messages from registered clients, downloads email attachments to client-specific monthly folders, generates an archival PDF summary of each email and its attachments, and **guarantees that all touched emails remain marked as UNREAD (UNSEEN)** in Gmail.

---

## Key Features

1. **Client Management (`clients.py` / `clients.txt`)**
   - Reads clients from a simple file format: `Name Surname; email address; NIP number`.
   - Normalizes emails (case-insensitive) and NIP numbers.
   - Ignores emails from unknown senders.

2. **Smart State Tracking & Gmail Audit Log (`state_manager.py`)**
   - **First Run**: Automatically looks back **12 hours** for incoming emails.
   - **Subsequent Runs**: Looks back to the `last_connection_time` combined with an immutable `Message-ID` deduplication ledger in `state.json`.
   - **Connection Audit**: Maintains an ongoing human-readable log file (`email_saving.log`) recording every connection attempt, timestamp, number of messages processed, and attachments saved.
   - *Why this design?* IMAP's native `SINCE` query only filters with calendar-day granularity. By pairing day-level IMAP filtering with exact second-level datetime comparison and `Message-ID` deduplication, the script guarantees **zero duplicate file downloads** and **zero missed emails** even during clock shifts or network retries.

3. **Guaranteed UNREAD Status (`gmail_fetcher.py`)**
   - Uses `BODY.PEEK[]` during message inspection to prevent IMAP from auto-marking emails as read.
   - Tracks every message ID touched during the fetch cycle.
   - In the `finally` block, explicitly executes `STORE <id> -FLAGS (\Seen)` on every touched message ID so human operators see the emails as fresh and unread in their Gmail inbox.

4. **Dynamic Folder Routing (`folder_manager.py`)**
   - **Client Folder**: Uses regular expressions to scan the root shared directory for an existing folder containing the client's NIP (e.g. `Firma ABC - 1234567890` or `1234567890`). If no folder matches, it creates `{NIP}`.
   - **Monthly Subfolder**:
     - **1st to 20th of the month**: Files are routed to the **current month** folder (e.g. `11` for November).
     - **21st to end of the month**: Files are routed to the **next month** folder (e.g. `12` for December, or `1` for January when in late December).
     - Creates the month folder (`1`, `2`, ..., `12`) if it does not yet exist.
   - **Flat Attachment Structure**: All attachments and the PDF summary are placed directly into the month subfolder without extra nested folders.

5. **Direct PDF Generation (`pdf_generator.py`)**
   - Generated directly in Python using `fpdf2` immediately after parsing MIME attachments.
   - Named cleanly: `<YYYY-MM-DD_HH-MM-SS>_<Subject>.pdf`.
   - Contains: Header banner, Sender details, Client NIP, Subject, Date/Time, Message-ID, full email body text, and an **attachment summary table** listing original filenames, saved filenames, and file sizes.
   - Uses Windows TrueType fonts (`C:/Windows/Fonts/arial.ttf`) to support Polish diacritics (`ą, ć, ę, ł, ń, ó, ś, ź, ż`).

6. **Automated Windows Task Scheduler Setup**
   - Includes `run_email_saving.bat` and `setup_task_scheduler.ps1` to schedule the script to run every 1 hour silently in the background.

---

## Project Structure

```
automatic-email-saving/
├── config.py                 # Central configuration loaded from .env or defaults
├── clients.py                # Client class & ClientManager (file parsing & sender lookup)
├── folder_manager.py         # Subfolder resolution by NIP (regex) & 20th-day cutoff logic
├── email_parser.py           # MIME decoding, plain text/HTML conversion & attachment extractor
├── pdf_generator.py          # PDF generator (fpdf2) with header, body & attachment summary
├── state_manager.py          # State persistence (state.json) & audit connection logging
├── gmail_fetcher.py          # IMAP SSL client, search, filter & STORE -FLAGS (\Seen) enforcement
├── main.py                   # Main CLI entrypoint
├── clients.txt               # Active clients list
├── clients.txt.example       # Example clients file
├── .env.example              # Template environment variables
├── run_email_saving.bat      # Windows batch file for Task Scheduler
├── setup_task_scheduler.ps1  # Automated Task Scheduler registration script
└── tests/                    # Unit and integration test suite (pytest)
    ├── test_clients.py
    ├── test_folder_manager.py
    ├── test_email_parser.py
    ├── test_pdf_generator.py
    ├── test_state_manager.py
    └── test_gmail_fetcher.py
```

---

## Quick Start & Setup

### 1. Requirements & Dependencies
Ensure Python 3.10+ is installed. Initialize venv:
```bash
python -m venv .venv
source .venv/bin/activate 
# or on Windows
.\.venv\Scripts\activate
```
Install dependancies 
```bash
pip install -r requirements.txt
```

### 2. Configure Gmail (Google App Password)
1. Enable **2-Step Verification** on your Google Account:
   - Go to [Google Account Security](https://myaccount.google.com/security).
2. Generate an **App Password**:
   - Go to [Google App Passwords](https://myaccount.google.com/apppasswords).
   - Enter an app name (e.g. `EmailSaver`) and click **Create**.
   - Copy the 16-character generated password (e.g. `abcd efgh ijkl mnop`).
3. Create a `.env` file from the template:
   ```bash
   cp .env.example .env
   ```
4. Fill in your credentials and target folders in `.env`:
   ```env
   GMAIL_USER=your_email@gmail.com
   GMAIL_APP_PASSWORD=abcdefghijklmnop
   SHARED_FOLDER_ROOT=D:\automatic-email-saving\shared_folder
   ONLY_UNSEEN=True
   ```

### 3. Add Clients to `clients.txt`
In `clients.txt`, list your clients with the structure:
`Name Surname; email address; NIP number`
```text
Jan Kowalski; jan.kowalski@example.com; 1234567890
Anna Nowak; anna.nowak@firma.pl; 9876543210
```

### 4. Verify Configuration
Run:
```bash
python main.py --check-config
```
This displays all loaded settings and parsed clients without connecting to Gmail.

### 5. Run the Tests
You do not need to share or expose your real Gmail account for testing. The project includes comprehensive unit tests with a mock IMAP server:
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

## Answering the Design Question: Log Timestamp vs. Last Read Email Data

> **User Question:** *"reading from the log file the last time it connected and reading emails starting from that time (all the newest mail) or in the log maybe some data of the last read email - I do not know which is better (not easier!!)"*

**Why combining BOTH is strictly the best and safest approach:**
1. **Relying solely on a connection timestamp** has an inherent flaw: IMAP `SEARCH SINCE` only filters by *calendar day* (not hours or minutes), and email server arrival clocks can vary by a few seconds. If an email arrives right at the cutoff second, relying only on timestamps could either skip it or process it twice if the window overlaps.
2. **Relying solely on message sequence numbers or UIDs** is risky because sequence numbers change whenever emails are deleted or moved, and IMAP `UIDVALIDITY` can change if mailboxes are rebuilt.
3. **The Robust Production Approach Implemented Here**:
   - `state.json` stores the **exact `last_connection_time`** timestamp AND a set of **`processed_ids`** (RFC 822 `Message-ID` headers).
   - On each run, the IMAP query retrieves emails from the target date window, Python precisely filters emails newer than `last_connection_time`, and checks them against `processed_ids`.
   - Result: 100% guarantee that **no email is missed** and **no duplicate attachment or PDF is ever created**, even if the script is manually triggered multiple times within the same hour!
