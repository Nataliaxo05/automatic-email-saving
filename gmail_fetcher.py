import email
import imaplib
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple
import hashlib
import ssl

from clients import Client, ClientManager
from config import Config
from email_parser import extract_and_save_attachments, parse_email_message
from folder_manager import FolderManager
from pdf_generator import generate_email_pdf
from state_manager import StateManager


class GmailAttachmentFetcher:
    """
    Connects to Gmail over IMAP SSL, searches and filters emails from authorized clients,
    downloads attachments, creates email summary PDFs, and preserves each touched email's
    original read/unread (\\Seen) state.
    """

    _FLAGS_PATTERN = re.compile(rb"\bFLAGS\s*\((?P<flags>[^)]*)\)", re.IGNORECASE)

    def __init__(
        self,
        client_manager: ClientManager,
        folder_manager: FolderManager,
        state_manager: StateManager,
        imap_server: str = Config.IMAP_SERVER,
        imap_port: int = Config.IMAP_PORT,
        username: str = Config.GMAIL_USER,
        password: str = Config.GMAIL_APP_PASSWORD,
        only_unseen: bool = Config.ONLY_UNSEEN,
        require_attachments: bool = True,
        font_path: Optional[Path] = Config.WINDOWS_FONT_PATH
    ):
        self.client_manager = client_manager
        self.folder_manager = folder_manager
        self.state_manager = state_manager
        self.imap_server = imap_server
        self.imap_port = imap_port
        self.username = username
        self.password = password
        self.only_unseen = only_unseen
        self.require_attachments = require_attachments
        self.font_path = font_path

        self.logger = state_manager.logger
        self.touched_ids: Set[bytes] = set()
        self.initial_seen_states: Dict[bytes, Optional[bool]] = {}

    @classmethod
    def _parse_seen_flag(cls, fetch_data: list) -> Optional[bool]:
        """
        Inspects IMAP FETCH response metadata for a FLAGS (...) block and returns:
        - True if \\Seen was present (email was already read),
        - False if FLAGS (...) was present without \\Seen (email was unread),
        - None if no FLAGS metadata was found in the response.
        """
        for item in fetch_data:
            meta = item[0] if isinstance(item, tuple) and len(item) >= 1 else item
            if not isinstance(meta, bytes):
                continue
            match = cls._FLAGS_PATTERN.search(meta)
            if match:
                flags = match.group("flags").split()
                return any(flag.lower() == b"\\seen" for flag in flags)
        return None

    @staticmethod
    def _extract_raw_bytes(fetch_data: list) -> Optional[bytes]:
        """Extracts raw RFC 822 message bytes from an IMAP FETCH response."""
        for item in fetch_data:
            if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], bytes):
                return item[1]
        return None

    def connect(self) -> imaplib.IMAP4:
        """Establishes an SSL connection to Gmail IMAP and logs in using App Password."""
        self.logger.info(f"Connecting to IMAP server {self.imap_server}:{self.imap_port}...")
        context = ssl.create_default_context()
        if self.imap_port == 143:
            imap = imaplib.IMAP4(self.imap_server, self.imap_port, timeout=30)
            imap.starttls(ssl_context=context)
        else:
            imap = imaplib.IMAP4_SSL(
                self.imap_server, self.imap_port, ssl_context=context, timeout=30
            )
        imap.login(self.username, self.password)
        imap.select("INBOX")
        self.logger.info(f"Successfully connected and authenticated as {self.username}.")
        return imap

    def build_imap_search_criteria(self, lookback_time: datetime) -> str:
        """
        Builds the IMAP search query.
        IMAP SINCE accepts dates in format: DD-Mon-YYYY (e.g. 01-Jan-2026).
        """
        imap_date_str = lookback_time.strftime("%d-%b-%Y")
        if self.only_unseen:
            return f'(UNSEEN SINCE "{imap_date_str}")'
        else:
            return f'(SINCE "{imap_date_str}")'

    def process_inbox(self, imap_conn: Optional[imaplib.IMAP4] = None) -> Tuple[int, int]:
        """
        Main execution method:
        1. Queries IMAP for relevant messages since lookback time.
        2. Inspects messages, filtering only those from known clients.
        3. Downloads attachments and generates summary PDF into the monthly folder.
        4. Explicitly restores each touched message's original \\Seen state (read stays read, unseen stays unseen).
        5. Updates the persistent state and connection log.

        Returns (messages_processed_count, attachments_saved_count).
        """
        connection_time = datetime.now(timezone.utc)
        lookback_time = self.state_manager.get_effective_lookback_time()
        self.touched_ids.clear()
        self.initial_seen_states.clear()

        should_close_conn = False
        imap = imap_conn

        processed_emails_count = 0
        total_attachments_saved = 0

        try:
            if imap is None:
                imap = self.connect()
                should_close_conn = True

            criteria = self.build_imap_search_criteria(lookback_time)
            self.logger.info(f"Searching messages with IMAP criteria: {criteria}")
            status, search_data = imap.search(None, criteria)

            if status != "OK" or not search_data or not search_data[0]:
                self.logger.info("No matching messages found in inbox.")
                self.state_manager.record_connection_and_save(
                    connection_time=connection_time,
                    messages_processed=0,
                    attachments_saved=0
                )
                return 0, 0

            msg_ids = search_data[0].split()
            self.logger.info(f"Found {len(msg_ids)} potential message(s) to inspect.")

            for msg_id in msg_ids:
                # Fetch FLAGS and BODY.PEEK[] together so IMAP doesn't mark \Seen
                # and we capture the original read/unread state the email was found in.
                fetch_status, fetch_data = imap.fetch(msg_id, "(FLAGS BODY.PEEK[])")
                if fetch_status != "OK" or not fetch_data or not fetch_data[0]:
                    continue

                was_seen = self._parse_seen_flag(fetch_data)
                if was_seen is None:
                    if self.only_unseen:
                        was_seen = False
                    else:
                        try:
                            flags_status, flags_data = imap.fetch(msg_id, "(FLAGS)")
                            if flags_status == "OK" and flags_data:
                                was_seen = self._parse_seen_flag(flags_data)
                        except Exception as e:
                            self.logger.debug(f"Could not query FLAGS for msg {msg_id}: {e}")

                self.touched_ids.add(msg_id)
                self.initial_seen_states[msg_id] = was_seen

                raw_bytes = self._extract_raw_bytes(fetch_data)
                if not isinstance(raw_bytes, bytes):
                    continue

                email_obj = parse_email_message(raw_bytes)
                dedup_id = (
                    email_obj.message_id.strip()
                    if email_obj.message_id
                    else f"sha256:{hashlib.sha256(raw_bytes).hexdigest()}"
                )

                # 1. Deduplication check via Message-ID (or SHA-256 fallback)
                if self.state_manager.is_message_processed(dedup_id):
                    self.logger.debug(f"Skipping already processed message: {dedup_id}")
                    continue
                
                # 2. Check precise timestamp (IMAP SINCE is only day-accurate)
                if email_obj.date_sent < lookback_time:
                    self.logger.debug(
                        f"Skipping message sent at {email_obj.date_sent} earlier than cutoff {lookback_time}"
                    )
                    continue

                # 3. Client verification: check if sender is in clients list
                client = self.client_manager.find_client_by_sender(email_obj.sender_header)
                if client is None:
                    self.logger.debug(
                        f"Sender '{email_obj.sender_header}' is not a registered client. Skipping."
                    )
                    continue

                self.logger.info(
                    f"Processing email from client: '{client.short_name}' (NIP: {client.nip}), "
                    f"Subject: '{email_obj.subject}'"
                )

                # 4. Check for attachments
                has_attachments = (
                    email_obj.raw_message.is_multipart() and
                    any(
                        part.get_content_disposition() == "attachment" or part.get_filename() is not None
                        for part in email_obj.raw_message.walk()
                    )
                )

                if self.require_attachments and not has_attachments:
                    self.logger.info(
                        f"Email from '{client.short_name}' has no attachments. Skipping saving per configuration."
                    )
                    # Mark processed so we don't re-evaluate
                    self.state_manager.mark_message_processed(dedup_id)
                    continue

                # 5. Determine target monthly folder inside existing client folder
                target_month_folder = self.folder_manager.get_target_month_folder(
                    client=client,
                    ref_date=email_obj.date_sent
                )
                if target_month_folder is None:
                    self.logger.warning(
                        f"Target folder (client NIP folder or 'Dokumenty ksi*' subfolder) not found for "
                        f"'{client.short_name}' (NIP: {client.nip}) in '{self.folder_manager.root_folder}'. "
                        f"Skipping saving attachments and PDF."
                    )
                    continue

                # 6. Download attachments into target folder (plain structure)
                saved_attachments = extract_and_save_attachments(
                    msg=email_obj.raw_message,
                    target_folder=target_month_folder
                )
                total_attachments_saved += len(saved_attachments)

                # 7. Generate PDF summary right after parsing MIME and saving attachments
                pdf_path = generate_email_pdf(
                    email_data=email_obj,
                    attachments=saved_attachments,
                    output_folder=target_month_folder,
                    client=client,
                    font_path=self.font_path
                )
                self.logger.info(
                    f"Saved {len(saved_attachments)} attachment(s) and generated PDF: {pdf_path.name} "
                    f"in folder '{target_month_folder}'"
                )

                # Record processed message
                self.state_manager.mark_message_processed(dedup_id)
                processed_emails_count += 1

        finally:
            # 8. Restore each touched message's original \Seen state (read stays read, unseen stays unseen)
            if imap and self.initial_seen_states:
                restored_read = 0
                restored_unread = 0
                for msg_id, was_seen in self.initial_seen_states.items():
                    if was_seen is None:
                        continue
                    try:
                        if was_seen:
                            imap.store(msg_id, "+FLAGS", "\\Seen")
                            restored_read += 1
                        else:
                            imap.store(msg_id, "-FLAGS", "\\Seen")
                            restored_unread += 1
                    except Exception as e:
                        self.logger.warning(f"Could not restore \\Seen state on msg {msg_id}: {e}")

                if restored_read or restored_unread:
                    self.logger.info(
                        f"Restored original email state for touched message(s): "
                        f"{restored_read} left READ, {restored_unread} left UNREAD."
                    )

            # Safely close IMAP connection
            if should_close_conn and imap:
                try:
                    imap.close()
                except Exception:
                    pass
                try:
                    imap.logout()
                except Exception:
                    pass

        # 9. Record connection and save state
        self.state_manager.record_connection_and_save(
            connection_time=connection_time,
            messages_processed=processed_emails_count,
            attachments_saved=total_attachments_saved
        )

        return processed_emails_count, total_attachments_saved
