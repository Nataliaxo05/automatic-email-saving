import hashlib
import imaplib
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


def _setup_fetcher_env(tmp_path: Path, create_client_folder: bool = True):
    state_file = tmp_path / "state.json"
    log_file = tmp_path / "test.log"
    state_mgr = StateManager(state_file=state_file, log_file=log_file, first_run_hours=12)

    clients_file = tmp_path / "clients.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(["NIP", "Nazwa skrócona", "Adres email", "Nazwa Firmy"])
    ws.append(["1234567890", "Jan Kowalski", "jan@example.com", "Jan Kowalski"])
    wb.save(clients_file)

    client_mgr = ClientManager(clients_file, state_mgr)

    shared_root = tmp_path / "shared"
    shared_root.mkdir()
    client_folder = shared_root / "Jan Kowalski - 1234567890"
    docs_folder = client_folder / "03 Dokumenty księgowe"
    if create_client_folder:
        docs_folder.mkdir(parents=True)

    folder_mgr = FolderManager(root_folder=shared_root, cutoff_day=20)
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
    return fetcher, state_mgr, folder_mgr, shared_root, docs_folder


def test_gmail_fetcher_with_mock_imap(tmp_path: Path):
    fetcher, state_mgr, folder_mgr, shared_root, docs_folder = _setup_fetcher_env(
        tmp_path, create_client_folder=True
    )

    # Prepare Mock IMAP
    mock_imap = MagicMock()
    # 2 messages returned by search: b"1" and b"2"
    mock_imap.search.return_value = ("OK", [b"1 2"])

    # Message 1: From registered client with attachment
    msg1_date = datetime.now(timezone.utc) - timedelta(hours=1)
    msg1 = MIMEMultipart()
    msg1["From"] = "Jan Kowalski <jan@example.com>"
    msg1["Subject"] = "Faktura za uslugi"
    msg1["Message-ID"] = "<msg-001@example.com>"
    msg1["Date"] = format_datetime(msg1_date)
    msg1.attach(MIMEText("Tresc wiadomosci...", "plain"))
    att = MIMEApplication(b"Mock PDF Content", _subtype="pdf")
    att.add_header("Content-Disposition", "attachment", filename="faktura.pdf")
    msg1.attach(att)

    # Message 2: From unknown sender
    msg2 = MIMEMultipart()
    msg2["From"] = "Spammer <spam@random.com>"
    msg2["Subject"] = "Oferta"
    msg2["Message-ID"] = "<spam-001@random.com>"
    msg2["Date"] = format_datetime(msg1_date)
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
    assert mock_imap.store.call_count == 2
    mock_imap.store.assert_any_call(b"1", "-FLAGS", "\\Seen")
    mock_imap.store.assert_any_call(b"2", "-FLAGS", "\\Seen")

    # Check that year and month subfolders were created inside the accounting docs subfolder
    expected_year, expected_month = folder_mgr.calculate_target_year_month(msg1_date)
    expected_month_folder = docs_folder / str(expected_year) / str(expected_month)

    assert expected_month_folder.exists()
    assert (expected_month_folder / "faktura.pdf").exists()

    # Verify that PDF was created in that folder
    pdf_files = list(expected_month_folder.glob("*.pdf"))
    # One is faktura.pdf, the other is the email PDF record
    assert len(pdf_files) == 2


def test_gmail_fetcher_skips_when_client_folder_missing(tmp_path: Path):
    fetcher, state_mgr, _, shared_root, _ = _setup_fetcher_env(
        tmp_path, create_client_folder=False
    )

    msg = MIMEMultipart()
    msg["From"] = "Jan Kowalski <jan@example.com>"
    msg["Subject"] = "Faktura bez folderu"
    msg["Message-ID"] = "<msg-missing-folder@example.com>"
    msg["Date"] = format_datetime(datetime.now(timezone.utc) - timedelta(minutes=30))
    msg.attach(MIMEText("Tresc", "plain"))
    att = MIMEApplication(b"PDF", _subtype="pdf")
    att.add_header("Content-Disposition", "attachment", filename="dok.pdf")
    msg.attach(att)

    mock_imap = MagicMock()
    mock_imap.search.return_value = ("OK", [b"1"])
    mock_imap.fetch.return_value = ("OK", [(b"1", msg.as_bytes())])

    processed_count, attachments_count = fetcher.process_inbox(imap_conn=mock_imap)

    assert processed_count == 0
    assert attachments_count == 0
    assert list(shared_root.iterdir()) == []
    assert "<msg-missing-folder@example.com>" not in state_mgr.processed_ids
    mock_imap.store.assert_called_once_with(b"1", "-FLAGS", "\\Seen")
    assert "[WARNING]" in state_mgr.log_file.read_text(encoding="utf-8")


def test_gmail_fetcher_dedup_without_message_id_uses_sha256(tmp_path: Path):
    fetcher, state_mgr, _, _, _ = _setup_fetcher_env(
        tmp_path, create_client_folder=True
    )

    msg_date = datetime.now(timezone.utc) - timedelta(minutes=30)
    msg = MIMEMultipart()
    msg["From"] = "jan@example.com"
    msg["Subject"] = "Brak Message-ID"
    msg["Date"] = format_datetime(msg_date)
    msg.attach(MIMEText("Tresc", "plain"))
    att = MIMEApplication(b"PDF", _subtype="pdf")
    att.add_header("Content-Disposition", "attachment", filename="dok.pdf")
    msg.attach(att)
    raw_bytes = msg.as_bytes()
    expected_dedup_id = f"sha256:{hashlib.sha256(raw_bytes).hexdigest()}"

    mock_imap = MagicMock()
    mock_imap.search.return_value = ("OK", [b"1"])
    mock_imap.fetch.return_value = ("OK", [(b"1", raw_bytes)])

    first_msgs, first_atts = fetcher.process_inbox(imap_conn=mock_imap)
    assert (first_msgs, first_atts) == (1, 1)
    assert expected_dedup_id in state_mgr.processed_ids

    # Simulate a subsequent run whose lookback still covers msg_date
    state_mgr.last_connection_time = msg_date - timedelta(minutes=5)
    second_msgs, second_atts = fetcher.process_inbox(imap_conn=mock_imap)
    assert (second_msgs, second_atts) == (0, 0)


def test_gmail_fetcher_connect_starttls_and_ssl(tmp_path: Path, monkeypatch):
    fetcher, _, _, _, _ = _setup_fetcher_env(tmp_path, create_client_folder=True)

    fake_imap4_inst = MagicMock()
    fake_imap4_cls = MagicMock(return_value=fake_imap4_inst)
    fake_ssl_inst = MagicMock()
    fake_ssl_cls = MagicMock(return_value=fake_ssl_inst)

    monkeypatch.setattr(imaplib, "IMAP4", fake_imap4_cls)
    monkeypatch.setattr(imaplib, "IMAP4_SSL", fake_ssl_cls)

    # Port 143 -> plain IMAP4 + STARTTLS
    fetcher.imap_server = "mail.custom.pl"
    fetcher.imap_port = 143
    conn_143 = fetcher.connect()
    assert conn_143 is fake_imap4_inst
    fake_imap4_cls.assert_called_once_with("mail.custom.pl", 143, timeout=30)
    assert fake_imap4_inst.starttls.call_count == 1
    fake_imap4_inst.login.assert_called_once_with("user@gmail.com", "dummy_password")
    fake_imap4_inst.select.assert_called_once_with("INBOX")

    # Port 993 -> IMAP4_SSL
    fetcher.imap_server = "imap.gmail.com"
    fetcher.imap_port = 993
    conn_993 = fetcher.connect()
    assert conn_993 is fake_ssl_inst
    assert fake_ssl_cls.call_count == 1
    assert fake_ssl_cls.call_args.args == ("imap.gmail.com", 993)
    assert fake_ssl_cls.call_args.kwargs["timeout"] == 30
    fake_ssl_inst.login.assert_called_once_with("user@gmail.com", "dummy_password")
    fake_ssl_inst.select.assert_called_once_with("INBOX")


def _build_client_email(subject: str, message_id: str, sender: str = "Jan Kowalski <jan@example.com>",
                       body: str = "Tresc wiadomosci...", filename: str = "faktura.pdf") -> bytes:
    msg_date = datetime.now(timezone.utc) - timedelta(minutes=30)
    msg = MIMEMultipart()
    msg["From"] = sender
    msg["Subject"] = subject
    msg["Message-ID"] = message_id
    msg["Date"] = format_datetime(msg_date)
    msg.attach(MIMEText(body, "plain"))
    if filename:
        att = MIMEApplication(b"Mock PDF Content", _subtype="pdf")
        att.add_header("Content-Disposition", "attachment", filename=filename)
        msg.attach(att)
    return msg.as_bytes()


def test_gmail_fetcher_preserves_seen_and_unseen_states_when_only_unseen_false(tmp_path: Path):
    fetcher, state_mgr, folder_mgr, _, docs_folder = _setup_fetcher_env(
        tmp_path, create_client_folder=True
    )
    fetcher.only_unseen = False

    raw_1 = _build_client_email("Faktura 1 (read)", "<seen-001@example.com>", filename="f1.pdf")
    raw_2 = _build_client_email("Faktura 2 (unread)", "<unseen-002@example.com>", filename="f2.pdf")
    raw_3 = _build_client_email("Newsletter", "<spam-003@random.com>", sender="Spam <spam@random.com>", filename=None)
    raw_4 = _build_client_email("Faktura 4 (trailing unread)", "<unseen-004@example.com>", filename="f4.pdf")
    raw_5 = _build_client_email("Faktura 5 (trailing read)", "<seen-005@example.com>", filename="f5.pdf")

    mock_imap = MagicMock()
    mock_imap.search.return_value = ("OK", [b"1 2 3 4 5"])

    def mock_fetch(msg_id, spec):
        assert spec == "(FLAGS BODY.PEEK[])"
        responses = {
            b"1": [(b"1 (FLAGS (\\Seen) BODY[] {100}", raw_1), b")"],
            b"2": [(b"2 (FLAGS () BODY[] {100}", raw_2), b")"],
            b"3": [(b"3 (FLAGS (\\Seen \\Flagged) BODY[] {100}", raw_3), b")"],
            b"4": [(b"4 (BODY[] {100}", raw_4), b" FLAGS ())"],
            b"5": [(b"5 (BODY[] {100}", raw_5), b" FLAGS (\\Seen))"],
        }
        return ("OK", responses[msg_id])

    mock_imap.fetch.side_effect = mock_fetch

    processed_count, attachments_count = fetcher.process_inbox(imap_conn=mock_imap)

    # Search criteria should NOT filter by UNSEEN when only_unseen=False
    search_criteria = mock_imap.search.call_args.args[1]
    assert search_criteria.startswith('(SINCE "')
    assert "UNSEEN" not in search_criteria

    # Messages 1, 2, 4, 5 are from registered client with attachments
    assert processed_count == 4
    assert attachments_count == 4

    assert fetcher.initial_seen_states == {
        b"1": True,
        b"2": False,
        b"3": True,
        b"4": False,
        b"5": True,
    }

    assert mock_imap.store.call_count == 5
    mock_imap.store.assert_any_call(b"1", "+FLAGS", "\\Seen")
    mock_imap.store.assert_any_call(b"2", "-FLAGS", "\\Seen")
    mock_imap.store.assert_any_call(b"3", "+FLAGS", "\\Seen")
    mock_imap.store.assert_any_call(b"4", "-FLAGS", "\\Seen")
    mock_imap.store.assert_any_call(b"5", "+FLAGS", "\\Seen")

    expected_year, expected_month = folder_mgr.calculate_target_year_month(datetime.now(timezone.utc))
    expected_month_folder = docs_folder / str(expected_year) / str(expected_month)
    for fname in ("f1.pdf", "f2.pdf", "f4.pdf", "f5.pdf"):
        assert (expected_month_folder / fname).exists()


def test_gmail_fetcher_fallback_flags_fetch_when_missing_in_body_fetch(tmp_path: Path):
    fetcher, _, _, _, _ = _setup_fetcher_env(tmp_path, create_client_folder=True)
    fetcher.only_unseen = False

    raw_1 = _build_client_email("Faktura fallback", "<fallback-001@example.com>", filename="fb.pdf")
    mock_imap = MagicMock()
    mock_imap.search.return_value = ("OK", [b"1"])

    def mock_fetch(msg_id, spec):
        if spec == "(FLAGS BODY.PEEK[])":
            return ("OK", [(b"1", raw_1)])
        if spec == "(FLAGS)":
            return ("OK", [b"1 (FLAGS (\\Seen))"])
        return ("NO", [])

    mock_imap.fetch.side_effect = mock_fetch

    processed_count, attachments_count = fetcher.process_inbox(imap_conn=mock_imap)

    assert (processed_count, attachments_count) == (1, 1)
    assert mock_imap.fetch.call_count == 2
    mock_imap.store.assert_called_once_with(b"1", "+FLAGS", "\\Seen")


def test_gmail_fetcher_body_containing_flags_seen_not_misread(tmp_path: Path):
    fetcher, _, _, _, _ = _setup_fetcher_env(tmp_path, create_client_folder=True)
    fetcher.only_unseen = False

    raw_1 = _build_client_email(
        "Body test",
        "<body-flags-001@example.com>",
        body="Example text: FLAGS (\\Seen) inside body",
        filename="b1.pdf",
    )
    mock_imap = MagicMock()
    mock_imap.search.return_value = ("OK", [b"1"])
    mock_imap.fetch.return_value = ("OK", [(b"1 (FLAGS () BODY[] {100}", raw_1), b")"])

    processed_count, attachments_count = fetcher.process_inbox(imap_conn=mock_imap)

    assert (processed_count, attachments_count) == (1, 1)
    mock_imap.store.assert_called_once_with(b"1", "-FLAGS", "\\Seen")
