import re
import email.utils
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional


@dataclass(frozen=True)
class Client:
    """Represents a client with their full name, email address, and NIP (tax identification number)."""
    name: str
    email: str
    nip: str

    @property
    def clean_nip(self) -> str:
        """Returns NIP containing only alphanumeric characters (e.g., removing hyphens or spaces)."""
        return re.sub(r"[^A-Za-z0-9]", "", self.nip)


class ClientManager:
    """Loads, stores, and matches clients from the configuration file."""

    def __init__(self, clients_file: Path):
        self.clients_file = clients_file
        self.clients_by_email: Dict[str, Client] = {}
        self.clients_list: List[Client] = []
        self.load_clients()

    def load_clients(self) -> None:
        """Reads client details from the file (format: Name Surname; email address; NIP number)."""
        self.clients_by_email.clear()
        self.clients_list.clear()

        if not self.clients_file.exists():
            return

        with open(self.clients_file, mode="r", encoding="utf-8") as f:
            for line_num, line in enumerate(f, start=1):
                raw_line = line.strip()
                # Skip blank lines and comments
                if not raw_line or raw_line.startswith("#"):
                    continue

                parts = [p.strip() for p in raw_line.split(";")]
                if len(parts) < 3:
                    continue

                name = parts[0]
                email_addr = parts[1].lower()
                nip = parts[2]

                client = Client(name=name, email=email_addr, nip=nip)
                self.clients_list.append(client)
                self.clients_by_email[email_addr] = client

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
