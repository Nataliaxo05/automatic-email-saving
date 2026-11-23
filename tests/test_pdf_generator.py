from datetime import datetime, timezone
from pathlib import Path
from email_parser import AttachmentInfo, ParsedEmail
from pdf_generator import generate_email_pdf
from clients import Client


def test_generate_email_pdf(tmp_path: Path):
    email_data = ParsedEmail(
        message_id="<test-msg-001@example.com>",
        sender_header="Jan Kowalski <jan@example.com>",
        sender_email="jan@example.com",
        subject="Faktura za usługi - Listopad",
        date_sent=datetime(2026, 11, 22, 10, 30, 45, tzinfo=timezone.utc),
        body_text="Dzień dobry,\n\nPrzesyłam w załączniku fakturę vat.\nZażółć gęślą jaźń.\n\nPozdrawiam,\nJan Kowalski",
        raw_message=None,
        attachments=[]
    )

    client = Client(short_name="Jan Kowalski", email="jan@example.com", nip="1234567890")

    attachments = [
        AttachmentInfo(
            original_filename="faktura_vat_123.pdf",
            saved_filename="faktura_vat_123.pdf",
            saved_path=tmp_path / "faktura_vat_123.pdf",
            size_bytes=45200
        )
    ]

    pdf_path = generate_email_pdf(
        email_data=email_data,
        attachments=attachments,
        output_folder=tmp_path,
        client=client,
        font_path=Path("C:/Windows/Fonts/arial.ttf")
    )

    assert pdf_path.exists()
    assert pdf_path.suffix == ".pdf"
    assert "2026-11-22_10-30-45" in pdf_path.name
    assert pdf_path.stat().st_size > 500
