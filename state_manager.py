import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional, Set


class StateManager:
    """
    Manages persistent state across runs (last connection timestamp, processed Message-IDs)
    and maintains an audit log file recording every connection to Gmail.
    """

    def __init__(self, state_file: Path, log_file: Path, first_run_hours: int = 12):
        self.state_file = Path(state_file)
        self.log_file = Path(log_file)
        self.first_run_hours = first_run_hours

        self.last_connection_time: Optional[datetime] = None
        self.processed_ids: Set[str] = set()

        self._setup_logger()
        self.load_state()

    def _setup_logger(self) -> None:
        """Sets up file and console logger for tracking script operations and Gmail connections."""
        # Use an instance-specific logger name if needed or ensure handlers are attached
        logger_name = f"EmailSavingApp_{abs(hash(str(self.log_file.resolve())))}"
        self.logger = logging.getLogger(logger_name)
        self.logger.setLevel(logging.INFO)

        # Clear existing handlers for this logger name
        self.logger.handlers.clear()

        # Ensure parent directory of log file exists
        self.log_file.parent.mkdir(parents=True, exist_ok=True)

        # File handler for log file
        file_handler = logging.FileHandler(self.log_file, encoding="utf-8")
        file_formatter = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )
        file_handler.setFormatter(file_formatter)
        self.logger.addHandler(file_handler)

        # Console handler for terminal display
        console_handler = logging.StreamHandler()
        console_formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S")
        console_handler.setFormatter(console_formatter)
        self.logger.addHandler(console_handler)

    def load_state(self) -> None:
        """Loads state from the JSON state file if it exists."""
        if self.state_file.exists():
            try:
                with open(self.state_file, mode="r", encoding="utf-8") as f:
                    data = json.load(f)
                    last_time_str = data.get("last_connection_time")
                    if last_time_str:
                        self.last_connection_time = datetime.fromisoformat(last_time_str)
                    self.processed_ids = set(data.get("processed_ids", []))
            except Exception as e:
                self.logger.warning(f"Could not load state file {self.state_file}: {e}. Starting fresh.")
                self.last_connection_time = None
                self.processed_ids = set()
        else:
            self.last_connection_time = None
            self.processed_ids = set()

    def get_effective_lookback_time(self) -> datetime:
        """
        Returns the timestamp from which emails should be read:
        - If first run (no prior connection): (now - FIRST_RUN_LOOKBACK_HOURS).
        - If subsequent run: last_connection_time.
        """
        now = datetime.now(timezone.utc)
        if self.last_connection_time is None:
            # First time connecting
            effective_time = now - timedelta(hours=self.first_run_hours)
            self.logger.info(
                f"First connection detected (no prior state). Looking back {self.first_run_hours} hours to: "
                f"{effective_time.strftime('%Y-%m-%d %H:%M:%S UTC')}"
            )
            return effective_time
        else:
            self.logger.info(
                f"Previous connection found at {self.last_connection_time.strftime('%Y-%m-%d %H:%M:%S %Z')}. "
                f"Reading emails starting from this timestamp."
            )
            return self.last_connection_time

    def is_message_processed(self, message_id: str) -> bool:
        """Checks if a Message-ID has already been processed in a prior run."""
        if not message_id:
            return False
        return message_id.strip() in self.processed_ids

    def mark_message_processed(self, message_id: str) -> None:
        """Records a Message-ID as processed."""
        if message_id:
            self.processed_ids.add(message_id.strip())

    def record_connection_and_save(self, connection_time: datetime, messages_processed: int, attachments_saved: int) -> None:
        """
        Updates last connection time, saves JSON state, and logs connection event to the log file.
        """
        self.last_connection_time = connection_time

        # Keep a reasonable limit on processed_ids (e.g. latest 5000 IDs) to prevent boundless growth
        if len(self.processed_ids) > 5000:
            self.processed_ids = set(list(self.processed_ids)[-5000:])

        state_data = {
            "last_connection_time": connection_time.isoformat(),
            "processed_ids": list(self.processed_ids),
            "updated_at": datetime.now(timezone.utc).isoformat()
        }

        try:
            with open(self.state_file, mode="w", encoding="utf-8") as f:
                json.dump(state_data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            self.logger.error(f"Failed to save state to {self.state_file}: {e}")

        # Human-readable log entry
        log_message = (
            f"Gmail Connection Event: Connected at {connection_time.strftime('%Y-%m-%d %H:%M:%S UTC')}. "
            f"Processed emails: {messages_processed}, Attachments saved: {attachments_saved}."
        )
        self.logger.info(log_message)
