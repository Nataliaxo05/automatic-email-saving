import email
import email.header
import email.message
import email.utils
import html
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Tuple


@dataclass
class AttachmentInfo:
    """Represents a downloaded attachment."""
    original_filename: str
    saved_filename: str
    saved_path: Path
    size_bytes: int


@dataclass
class ParsedEmail:
    """Structured representation of an incoming email."""
    message_id: str
    sender_header: str
    sender_email: str
    subject: str
    date_sent: datetime
    body_text: str
    raw_message: email.message.Message
    attachments: List[AttachmentInfo] = field(default_factory=list)


def decode_mime_header(header_value: Optional[str]) -> str:
    """Decodes MIME encoded header strings (e.g. '=?UTF-8?B?...?=')."""
    if not header_value:
        return ""
    decoded_fragments = email.header.decode_header(header_value)
    result = []
    for fragment, charset in decoded_fragments:
        if isinstance(fragment, bytes):
            charset_name = charset or "utf-8"
            try:
                result.append(fragment.decode(charset_name, errors="replace"))
            except (LookupError, UnicodeDecodeError):
                result.append(fragment.decode("utf-8", errors="replace"))
        else:
            result.append(str(fragment))
    return "".join(result).strip()


def sanitize_filename(filename: str, max_length: int = 150) -> str:
    """
    Sanitizes a filename by removing characters illegal on Windows (\\ / : * ? " < > |)
    and trims trailing dots or spaces.
    """
    if not filename:
        return "untitled_file"
    # Replace illegal characters with underscore
    clean = re.sub(r'[\\/*?:"<>|]', "_", filename)
    # Remove control characters
    clean = re.sub(r'[\x00-\x1f\x7f]', "", clean)
    clean = clean.strip(". ")
    if not clean:
        clean = "unnamed_attachment"
    if len(clean) > max_length:
        stem = Path(clean).stem[:max_length - 10]
        suffix = Path(clean).suffix[:10]
        clean = f"{stem}{suffix}"
    return clean


def html_to_plain_text(html_content: str) -> str:
    """Converts simple HTML email body to readable plain text."""
    # Replace <br> and <p> with newlines
    text = re.sub(r'<br\s*/?>', '\n', html_content, flags=re.IGNORECASE)
    text = re.sub(r'</p>', '\n\n', text, flags=re.IGNORECASE)
    text = re.sub(r'</div>', '\n', text, flags=re.IGNORECASE)
    # Remove all remaining HTML tags
    text = re.sub(r'<[^>]+>', '', text)
    # Unescape HTML entities (e.g. &nbsp;, &amp;)
    text = html.unescape(text)
    # Normalize multiple newlines
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def parse_email_message(msg_bytes: bytes) -> ParsedEmail:
    """Parses raw email bytes into a ParsedEmail object."""
    msg = email.message_from_bytes(msg_bytes)

    # 1. Message-ID
    raw_msg_id = msg.get("Message-ID", "")
    message_id = raw_msg_id.strip()

    # 2. Sender
    sender_raw = msg.get("From", "")
    sender_header = decode_mime_header(sender_raw)
    _, clean_email = email.utils.parseaddr(sender_header)
    clean_email = clean_email.lower().strip()

    # 3. Subject
    raw_subject = msg.get("Subject", "(No Subject)")
    subject = decode_mime_header(raw_subject)

    # 4. Date Sent
    raw_date = msg.get("Date")
    if raw_date:
        try:
            date_sent = email.utils.parsedate_to_datetime(raw_date)
            # Ensure timezone awareness (convert naive to UTC if needed)
            if date_sent.tzinfo is None:
                date_sent = date_sent.replace(tzinfo=timezone.utc)
        except Exception:
            date_sent = datetime.now(timezone.utc)
    else:
        date_sent = datetime.now(timezone.utc)

    # 5. Body Text
    body_text_parts = []
    html_fallback = []

    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            disposition = str(part.get_content_disposition() or "").lower()

            if disposition == "attachment":
                continue

            payload = part.get_payload(decode=True)
            if not payload:
                continue

            charset = part.get_content_charset() or "utf-8"
            try:
                decoded_str = payload.decode(charset, errors="replace")
            except (LookupError, UnicodeDecodeError):
                decoded_str = payload.decode("utf-8", errors="replace")

            if content_type == "text/plain":
                body_text_parts.append(decoded_str)
            elif content_type == "text/html":
                html_fallback.append(decoded_str)
    else:
        content_type = msg.get_content_type()
        payload = msg.get_payload(decode=True)
        if payload:
            charset = msg.get_content_charset() or "utf-8"
            try:
                decoded_str = payload.decode(charset, errors="replace")
            except (LookupError, UnicodeDecodeError):
                decoded_str = payload.decode("utf-8", errors="replace")

            if content_type == "text/plain":
                body_text_parts.append(decoded_str)
            elif content_type == "text/html":
                html_fallback.append(decoded_str)

    if body_text_parts:
        final_body = "\n".join(body_text_parts).strip()
    elif html_fallback:
        final_body = html_to_plain_text("\n".join(html_fallback))
    else:
        final_body = "(Empty email body)"

    return ParsedEmail(
        message_id=message_id,
        sender_header=sender_header,
        sender_email=clean_email,
        subject=subject,
        date_sent=date_sent,
        body_text=final_body,
        raw_message=msg,
        attachments=[]
    )


def extract_and_save_attachments(msg: email.message.Message, target_folder: Path) -> List[AttachmentInfo]:
    """
    Extracts all file attachments from the email and saves them into target_folder
    without any subdirectories (plain structure). Avoids overwriting existing files.
    """
    target_folder.mkdir(parents=True, exist_ok=True)
    saved_attachments: List[AttachmentInfo] = []

    if not msg.is_multipart():
        return saved_attachments

    for part in msg.walk():
        content_disposition = str(part.get_content_disposition() or "").lower()
        filename_raw = part.get_filename()

        # Check if part is an attachment or has a filename
        is_attachment = content_disposition == "attachment" or filename_raw is not None
        if not is_attachment:
            continue

        if not filename_raw:
            # Inline attachment with filename missing
            content_type = part.get_content_type()
            ext = content_type.split("/")[-1] if "/" in content_type else "bin"
            filename_raw = f"attachment.{ext}"

        original_filename = decode_mime_header(filename_raw)
        safe_name = sanitize_filename(original_filename)

        payload = part.get_payload(decode=True)
        if payload is None:
            continue

        # Prevent file collision by appending _1, _2 if file exists
        candidate_path = target_folder / safe_name
        stem = Path(safe_name).stem
        ext = Path(safe_name).suffix
        counter = 1
        while candidate_path.exists():
            candidate_path = target_folder / f"{stem}_{counter}{ext}"
            counter += 1

        with open(candidate_path, "wb") as f:
            f.write(payload)

        saved_attachments.append(AttachmentInfo(
            original_filename=original_filename,
            saved_filename=candidate_path.name,
            saved_path=candidate_path,
            size_bytes=len(payload)
        ))

    return saved_attachments
