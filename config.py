import os
from pathlib import Path
from dotenv import load_dotenv

# Base directory of the project
BASE_DIR = Path(__file__).resolve().parent

# Load .env file if present
load_dotenv(BASE_DIR / ".env")

def _env_bool(name: str, default: bool = False) -> bool:
    """Parse a boolean environment variable, returning default if unset."""
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("true", "1", "yes")


class Config:
    """Central configuration for the automatic email saving script."""

    # Gmail Connection Details
    # IMAP server and port for Gmail
    IMAP_SERVER: str = os.getenv("IMAP_SERVER", "imap.gmail.com")
    IMAP_PORT: int = int(os.getenv("IMAP_PORT", "993"))

    # Gmail account email address (e.g., your_email@gmail.com)
    GMAIL_USER: str = os.getenv("GMAIL_USER", "")

    # 16-character Google App Password (requires 2-Step Verification)
    # Format: "abcd efgh ijkl mnop" or "abcdefghijklmnop"
    GMAIL_APP_PASSWORD: str = os.getenv("GMAIL_APP_PASSWORD", "").replace(" ", "")


    # Second domain Connection Details
    # IMAP server and port for domain mail
    IMAP2_SERVER: str = os.getenv("IMAP2_SERVER", "mail.cba.pl")
    IMAP2_PORT: int = int(os.getenv("IMAP2_PORT", "993"))
    
    # Gmail account email address (e.g., your_email@gmail.com)
    IMAP2_USER: str = os.getenv("IMAP2_USER", "")
    
    # 16-character Google App Password (requires 2-Step Verification)
    # Format: "abcd efgh ijkl mnop" or "abcdefghijklmnop"
    IMAP2_APP_PASSWORD: str = os.getenv("IMAP2_APP_PASSWORD", "")

    # Mail filter configuration
    # ONLY_UNSEEN: True to only search unread (UNSEEN) emails, False to search all incoming emails in the time window
    ONLY_UNSEEN: bool = _env_bool("ONLY_UNSEEN", default=False)

    # Time window configuration
    # If it is the first time connecting (no previous log/state), look back this many hours (default: 48)
    FIRST_RUN_LOOKBACK_HOURS: int = int(os.getenv("FIRST_RUN_LOOKBACK_HOURS", "48"))

    # Folder & Path settings
    # Root path for shared folder where client folders and attachments reside
    SHARED_FOLDER_ROOT: Path = Path(os.getenv("SHARED_FOLDER_ROOT", str(BASE_DIR / "shared_folder")))

    # Path to the clients file (Name Surname; email address; NIP number)
    CLIENTS_FILE_PATH: Path = BASE_DIR / os.getenv("CLIENTS_FILE_NAME", "Firmy.xlsx")

    # Path to the state persistence file (JSON format)
    STATE_FILE_PATH: Path = BASE_DIR / os.getenv("STATE_FILE_NAME", "state.json")
    STATE2_FILE_PATH: Path = BASE_DIR / os.getenv("STATE2_FILE_NAME", "state_cba.json")

    # Path to the operational and connection log file
    LOG_FILE_PATH: Path = BASE_DIR / os.getenv("LOG_FILE_NAME", "email_saving.log")

    # Business Rules
    # Cutoff day of the month for folder assignment:
    # 1st to 20th -> last month (e.g. 10 for November)
    # After 20th (21st to end of month) -> current month (e.g. 11 for November)
    MONTH_CUTOFF_DAY: int = int(os.getenv("MONTH_CUTOFF_DAY", "10"))

    # Unicode font path for PDF generation (supports Polish characters ąćęłńóśźż)
    # Defaults to Windows Arial font if available
    WINDOWS_FONT_PATH: Path = Path(os.getenv("PDF_FONT_PATH", "C:/Windows/Fonts/arial.ttf"))

    @classmethod
    def validate(cls) -> list[str]:
        """Validate critical configuration fields and return a list of warnings/errors."""
        errors = []
        if not cls.GMAIL_USER:
            errors.append("GMAIL_USER is not set. Please provide your Gmail address in .env or config.py.")
        if not cls.GMAIL_APP_PASSWORD:
            errors.append("GMAIL_APP_PASSWORD is not set. Please provide a 16-character Google App Password.")
        if not cls.IMAP2_USER:
            errors.append("IMAP2_USER is not set. Please provide your domain mail address in .env or config.py.")
        if not cls.IMAP2_APP_PASSWORD:
            errors.append("IMAP2_APP_PASSWORD is not set. Please provide a password.")
        return errors
