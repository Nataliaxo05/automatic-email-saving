from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from unittest.mock import MagicMock
from openpyxl import Workbook
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

from clients import ClientManager
from folder_manager import FolderManager
from gmail_fetcher import GmailAttachmentFetcher
from state_manager import StateManager


def test_gmail_fetcher_with_mock_imap(tmp_path: Path):
    # Setup test clients file
    # Setup state manager first (ClientManager uses state_manager.logger)
    state_file = tmp_path / "state.json"
    log_file = tmp_path / "test.log"
    state_mgr = StateManager(state_file=state_file, log_file=log_file, first_run_hours=12)

    # Setup test clients .xlsx file
    clients_file = tmp_path / "clients.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(["NIP", "Nazwa skrócona", "Adres email", "Nazwa Firmy"])
    ws.append(["1234567890", "Jan Kowalski", "jan@example.com", "Jan Kowalski"])
    wb.save(clients_file)

    client_mgr = ClientManager(clients_file, state_mgr)

    # Setup folder manager
    shared_root = tmp_path / "shared"
    shared_root.mkdir()
    folder_mgr = FolderManager(root_folder=shared_root, cutoff_day=20)

    # Build Fetcher
    fetcher = GmailAttachmentFetcher(
        client_manager=client_mgr,
        folder_manager=folder_mgr,
        state_manager=state_mgr,
        imap_server="dummy.imap.com",
        imap_port=993,
        username="user@gmail.com",
        password="dummy_password",
        only_unseen=True,
        require_attachments=True,
    )

    # Prepare Mock IMAP
    mock_imap = MagicMock()
    # 2 messages returned by search: b"1" and b"2"
    mock_imap.search.return_value = ("OK", [b"1 2"])

    # Message 1: From registered client with attachment
    msg1 = MIMEMultipart()
    msg1["From"] = "Jan Kowalski <jan@example.com>"
    msg1["Subject"] = "Faktura za uslugi"
    msg1["Message-ID"] = "<msg-001@example.com>"
    msg1["Date"] = format_datetime(datetime.now(timezone.utc) - timedelta(hours=1))
    msg1.attach(MIMEText("Tresc wiadomosci...", "plain"))
    att = MIMEApplication(b"Mock PDF Content", _subtype="pdf")
    att.add_header("Content-Disposition", "attachment", filename="faktura.pdf")
    msg1.attach(att)

    # Message 2: From unknown sender
    msg2 = MIMEMultipart()
    msg2["From"] = "Spammer <spam@random.com>"
    msg2["Subject"] = "Oferta"
    msg2["Message-ID"] = "<spam-001@random.com>"
    msg2["Date"] = "Sun, 22 Nov 2026 12:05:00 +0000"
    msg2.attach(MIMEText("Kup cos...", "plain"))

    def mock_fetch(msg_id, spec):
        if msg_id == b"1":
            return ("OK", [(b"1", msg1.as_bytes())])
        elif msg_id == b"2":
            return ("OK", [(b"2", msg2.as_bytes())])
        return ("NO", [])

    mock_imap.fetch.side_effect = mock_fetch

    # Execute process_inbox with mock IMAP
    processed_count, attachments_count = fetcher.process_inbox(imap_conn=mock_imap)

    assert processed_count == 1
    assert attachments_count == 1

    # Verify that \Seen flag removal was called explicitly for both touched IDs!
    # User requirement: "explicitly running STORE <id> -FLAGS (\Seen) on every message ID the script touches"
    assert mock_imap.store.call_count == 2
    mock_imap.store.assert_any_call(b"1", "-FLAGS", "\\Seen")
    mock_imap.store.assert_any_call(b"2", "-FLAGS", "\\Seen")

    # Check that client folder and month subfolder were created
    # Date is 22nd Nov (> 20th), so target month is 12 (December)
    expected_client_folder = shared_root / "1234567890"
    expected_month_folder = expected_client_folder / "2026" / "11"

    assert expected_month_folder.exists()
    assert (expected_month_folder / "faktura.pdf").exists()

    # Verify that PDF was created in that folder
    pdf_files = list(expected_month_folder.glob("*.pdf"))
    # One is faktura.pdf, the other is the email PDF record
    assert len(pdf_files) == 2
