import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional
from fpdf import FPDF
from fpdf.enums import XPos, YPos

from email_parser import AttachmentInfo, ParsedEmail, sanitize_filename
from clients import Client


class EmailPDF(FPDF):
    """Custom FPDF class with page numbering in footer."""

    def __init__(self, font_path: Optional[Path] = None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.font_family_name = "Helvetica"
        self.has_unicode_font = False

        # Attempt to load custom TTF font for full UTF-8 / Polish character support
        if font_path and Path(font_path).exists():
            try:
                self.add_font("CustomUnicode", "", str(font_path))
                self.add_font("CustomUnicode", "B", str(font_path))
                self.font_family_name = "CustomUnicode"
                self.has_unicode_font = True
            except Exception:
                self.font_family_name = "Helvetica"
                self.has_unicode_font = False

    def footer(self):
        self.set_y(-15)
        self.set_font(self.font_family_name, size=8)
        self.set_text_color(128, 128, 128)
        self.cell(0, 10, f"Page {self.page_no()}", align="C")


def clean_text_for_pdf(text: str, has_unicode_font: bool) -> str:
    """Prepares text for PDF rendering, escaping or encoding if using basic core fonts."""
    if not text:
        return ""
    if has_unicode_font:
        # With TrueType font loaded, fpdf2 handles UTF-8 directly
        # Replace non-printable characters except newline and tab
        return re.sub(r'[^\x20-\x7E\u00A0-\uFFFF\n\t]', '?', text)
    else:
        # Fallback for core Helvetica (Latin-1)
        return text.encode("latin-1", errors="replace").decode("latin-1")


def generate_email_pdf(
    email_data: ParsedEmail,
    attachments: List[AttachmentInfo],
    output_folder: Path,
    client: Optional[Client] = None,
    font_path: Optional[Path] = None
) -> Path:
    """
    Generates a PDF file containing email metadata, the full body content,
    and a summary list of saved attachments.
    Saves the PDF into output_folder (the monthly folder).
    """
    output_folder.mkdir(parents=True, exist_ok=True)

    # 1. Format date & time for filename and display
    dt = email_data.date_sent
    dt_str = dt.strftime("%Y-%m-%d_%H-%M-%S")
    dt_display = dt.strftime("%Y-%m-%d %H:%M:%S %Z")

    # 2. Build PDF filename: Subject and date & time
    safe_subj = sanitize_filename(email_data.subject, max_length=60)
    pdf_filename = f"{dt_str}_{safe_subj}.pdf"

    # Handle collision if file already exists
    pdf_path = output_folder / pdf_filename
    stem = pdf_path.stem
    counter = 1
    while pdf_path.exists():
        pdf_path = output_folder / f"{stem}_{counter}.pdf"
        counter += 1

    # 3. Create PDF document
    pdf = EmailPDF(font_path=font_path, orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    font = pdf.font_family_name
    unicode_mode = pdf.has_unicode_font
    epw = pdf.epw  # Effective page width (width between left and right margins)

    # --- Header Banner ---
    pdf.set_fill_color(240, 244, 248)
    pdf.rect(pdf.l_margin, pdf.get_y(), epw, 8, style="F")

    pdf.set_xy(pdf.l_margin + 2, pdf.get_y() + 1)
    pdf.set_font(font, style="B", size=11)
    pdf.set_text_color(30, 41, 59)
    pdf.cell(epw - 4, 6, clean_text_for_pdf("REKORD POBRANYCH ZAŁĄCZNIKÓW Z EMAILA", unicode_mode),
             new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.ln(5)

    # --- Metadata Section ---
    label_width = 30
    val_width = epw - label_width

    def add_meta_line(label: str, value: str):
        curr_y = pdf.get_y()
        pdf.set_font(font, style="B", size=9)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(label_width, 5, clean_text_for_pdf(label, unicode_mode),
                 new_x=XPos.RIGHT, new_y=YPos.TOP)

        pdf.set_font(font, style="", size=9)
        pdf.set_text_color(15, 23, 42)
        pdf.multi_cell(val_width, 5, clean_text_for_pdf(value, unicode_mode),
                       new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    add_meta_line("Data i czas:", dt_display)
    add_meta_line("Od:", email_data.sender_header or email_data.sender_email)
    if client:
        add_meta_line("Nazwa klienta:", client.short_name)
        add_meta_line("NIP klienta:", client.nip)
    add_meta_line("Temat:", email_data.subject)
    if email_data.message_id:
        add_meta_line("Message-ID:", email_data.message_id)

    # Separator Line
    pdf.ln(2)
    pdf.set_draw_color(203, 213, 225)
    pdf.set_line_width(0.4)
    line_y = pdf.get_y()
    pdf.line(pdf.l_margin, line_y, pdf.l_margin + epw, line_y)
    pdf.ln(4)

    # --- Email Body Section ---
    pdf.set_font(font, style="B", size=10)
    pdf.set_text_color(30, 41, 59)
    pdf.cell(epw, 6, clean_text_for_pdf("Treść wiadomości:", unicode_mode),
             new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(2)

    pdf.set_font(font, style="", size=9)
    pdf.set_text_color(15, 23, 42)

    body_cleaned = clean_text_for_pdf(email_data.body_text, unicode_mode)
    pdf.multi_cell(epw, 5, body_cleaned, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    # --- Attachments Summary Section ---
    pdf.ln(6)
    pdf.set_draw_color(203, 213, 225)
    line_y = pdf.get_y()
    pdf.line(pdf.l_margin, line_y, pdf.l_margin + epw, line_y)
    pdf.ln(4)

    pdf.set_font(font, style="B", size=10)
    pdf.set_text_color(30, 41, 59)
    attach_count = len(attachments)
    header_text = f"Pobrane Załączniki ({attach_count}):"
    pdf.cell(epw, 6, clean_text_for_pdf(header_text, unicode_mode),
             new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(2)

    if attach_count == 0:
        pdf.set_font(font, style="", size=9)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(epw, 5, clean_text_for_pdf("Brak załączników w tej wiadomości .", unicode_mode),
                 new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    else:
        pdf.set_font(font, style="", size=9)
        for idx, att in enumerate(attachments, start=1):
            size_kb = max(1, round(att.size_bytes / 1024))
            pdf.set_text_color(15, 23, 42)
            item_text = (
                f"{idx}. Oryginalny tutuł: '{att.original_filename}' -> "
                f"Zapisany jako: '{att.saved_filename}' ({size_kb} KB)"
            )
            pdf.multi_cell(epw, 5, clean_text_for_pdf(item_text, unicode_mode),
                           new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    # Output to file
    pdf.output(str(pdf_path))
    return pdf_path
