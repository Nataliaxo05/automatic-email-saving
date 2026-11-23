import re
import email.utils
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional
from openpyxl import load_workbook
from state_manager import StateManager


def _extract_emails(raw_email: object) -> List[str]:
    """Extracts and normalizes email addresses (supports multiple emails in one cell)."""
    if raw_email is None:
        return []
    text = str(raw_email).strip()
    if not text:
        return []
    parts = re.split(r"[;,|\s]+", text)
    return [p.strip().lower() for p in parts if "@" in p and "." in p]


@dataclass(frozen=True)
class Client:
    """Represents a client with their full name, email address, and NIP (tax identification number)."""
    short_name: str
    email: str
    nip: str
    company_name: str = ""

    @property
    def clean_nip(self) -> str:
        """Returns NIP containing only alphanumeric characters (e.g., removing hyphens or spaces)."""
        if self.nip is None:
            return ""
        if isinstance(self.nip, float) and self.nip.is_integer():
            self.nip = int(self.nip)
        return re.sub(r"\D", "", str(self.nip).strip())


class ClientManager:
    """Loads, stores, and matches clients from the configuration file."""

    def __init__(
            self, 
            clients_file: Path,
            state_manager: StateManager,
            sheet_name: Optional[str] = None):
        self.clients_file = clients_file
        self.state_manager = state_manager
        self.logger = state_manager.logger
        self.sheet_name = sheet_name
        self.clients_by_email: Dict[str, Client] = {}
        self.clients_list: List[Client] = []
        self.load_clients()

    def load_clients(self) -> None:
        """
        Reads client details from an .xlsx file (columns: 'NIP', 'Nazwa skrócona',
        'Adres email', and optional 'Nazwa Firmy'), cleans NIPs, and logs warnings
        when emails or required columns are missing.
        """
        self.clients_by_email.clear()
        self.clients_list.clear()

        if not self.clients_file.exists():
            self.logger.warning(f"Clients file not found: {self.clients_file}")
            return

        wb = load_workbook(filename=self.clients_file, read_only=True, data_only=True)
        try:
            ws = wb[self.sheet_name] if self.sheet_name else wb.active
            rows = ws.iter_rows(values_only=True)
            header_row = next(rows, None)
            if not header_row:
                self.logger.warning(f"Clients worksheet is empty: {self.clients_file}")
                return
            
            col_idx: Dict[str, int] = {
                str(h).strip(): idx
                for idx, h in enumerate(header_row)
                if h is not None and str(h).strip()
            }

            required_cols = ["NIP", "Nazwa skrócona", "Adres email"]
            missing_cols = [col for col in required_cols if col not in col_idx]
            if missing_cols:
                self.logger.warning(
                    f"Missing required columns in {self.clients_file.name}: {', '.join(missing_cols)}"
                )
                return

            for row_num, row in enumerate(rows, start=2):
                if not row or all(cell is None or str(cell).strip() == "" for cell in row):
                    continue

                nip = row[col_idx["NIP"]]
                short_name = str(row[col_idx["Nazwa skrócona"]] or "").strip()
                company_name = (
                    str(row[col_idx["Nazwa Firmy"]] or "").strip()
                    if "Nazwa Firmy" in col_idx
                    else ""
                )
                raw_email = row[col_idx["Adres email"]]
                display_name = short_name or company_name or f"Row {row_num}"

                if not nip:
                    continue

                emails = _extract_emails(raw_email)
                if not emails:
                    self.logger.warning(
                        f"Row {row_num} ({display_name}, NIP: {nip}): missing email address."
                    )
                    continue

                resolved_short_name = short_name or company_name
                for addr in emails:
                    client = Client(
                        short_name=resolved_short_name,
                        email=addr,
                        nip=str(nip).strip() if nip is not None else "",
                        company_name=company_name,
                    )
                    if not client.clean_nip:
                        continue
                    self.clients_list.append(client)
                    self.clients_by_email[addr] = client
        finally:
            wb.close()

    def find_client_by_sender(self, sender_header: str) -> Optional[Client]:
        """
        Parses a 'From' header (e.g., 'Jan Kowalski <jan@example.com>' or 'jan@example.com')
        and returns the matching Client if known, or None.
        """
        if not sender_header:
            return None

        _, clean_email = email.utils.parseaddr(sender_header)
        clean_email = clean_email.lower().strip()

        # Direct dictionary lookup
        if clean_email in self.clients_by_email:
            return self.clients_by_email[clean_email]

        # In case the header has angle brackets stripped or formatting variations
        for email_addr, client in self.clients_by_email.items():
            if email_addr == clean_email:
                return client

        return None

    def get_all_clients(self) -> List[Client]:
        """Returns the list of loaded clients."""
        return list(self.clients_list)
