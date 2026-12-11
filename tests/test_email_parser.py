import email
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication
from pathlib import Path

from email_parser import (
    decode_mime_header,
    extract_and_save_attachments,
    parse_email_message,
    sanitize_filename
)


def test_sanitize_filename():
    assert sanitize_filename('test:file*name?.pdf') == "test_file_name_.pdf"
    assert sanitize_filename('path/to\\file|name.doc') == "path_to_file_name.doc"
    assert sanitize_filename('   spaces   .txt   ') == "spaces   .txt"


def test_decode_mime_header():
    # RFC 2047 encoded Polish characters
    raw = "=?UTF-8?B?RmFrdHVyYSB2YXQgLSDFmndpxIV0ZWN6bmE=?="
    decoded = decode_mime_header(raw)
    assert "Faktura vat - Świąteczna" in decoded


def test_parse_email_message():
    msg = MIMEMultipart()
    msg["From"] = "Jan Kowalski <jan@example.com>"
    msg["Subject"] = "Testowa faktura"
    msg["Date"] = "Wed, 15 Oct 2026 14:30:00 +0200"
    msg["Message-ID"] = "<test-12345@example.com>"

    body = MIMEText("Dzień dobry,\nPrzesyłam dokumenty.\nPozdrawiam", "plain", "utf-8")
    msg.attach(body)

    parsed = parse_email_message(msg.as_bytes())
    assert parsed.sender_email == "jan@example.com"
    assert parsed.subject == "Testowa faktura"
    assert parsed.message_id == "<test-12345@example.com>"
    assert "Przesyłam dokumenty." in parsed.body_text


def test_extract_and_save_attachments(tmp_path: Path):
    msg = MIMEMultipart()
    msg["Subject"] = "Faktury"
    msg["From"] = "jan@example.com"

    # Attachment 1
    att1 = MIMEApplication(b"PDF Content 1", _subtype="pdf")
    att1.add_header("Content-Disposition", "attachment", filename="faktura_01.pdf")
    msg.attach(att1)

    # Attachment 2
    att2 = MIMEApplication(b"Spreadsheet Data", _subtype="xlsx")
    att2.add_header("Content-Disposition", "attachment", filename="zestawienie.xlsx")
    msg.attach(att2)

    saved = extract_and_save_attachments(msg, tmp_path)
    assert len(saved) == 2
    assert (tmp_path / "faktura_01.pdf").exists()
    assert (tmp_path / "zestawienie.xlsx").exists()

    # Test collision avoidance
    saved_second_round = extract_and_save_attachments(msg, tmp_path)
    assert len(saved_second_round) == 2
    assert (tmp_path / "faktura_01_1.pdf").exists()
    assert (tmp_path / "zestawienie_1.xlsx").exists()
