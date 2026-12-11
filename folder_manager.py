import re
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple
from clients import Client


class FolderManager:
    """Manages directory lookup for existing client folders and creation of year/month storage."""

    ACCOUNTING_DOCS_PATTERN = re.compile(r"dokumenty\s+ksi", re.IGNORECASE)

    def __init__(self, root_folder: Path, cutoff_day: int = 20):
        self.root_folder = Path(root_folder)
        self.cutoff_day = cutoff_day
        # Ensure the root shared directory exists when not already present
        if not self.root_folder.exists():
            self.root_folder.mkdir(parents=True, exist_ok=True)

    def calculate_target_year_month(self, ref_date: Optional[datetime] = None) -> Tuple[int, int]:
        """
        Determines (target_year, target_month) based on cutoff_day:
        - 1st through cutoff_day (20th): previous month (with Jan -> Dec of previous year)
        - After cutoff_day (21st+): current month and year
        """
        if ref_date is None:
            ref_date = datetime.now()

        if ref_date.day <= self.cutoff_day:
            if ref_date.month == 1:
                return ref_date.year - 1, 12
            return ref_date.year, ref_date.month - 1

        return ref_date.year, ref_date.month

    def calculate_target_month(self, ref_date: Optional[datetime] = None) -> int:
        """Returns only the target month (1..12) for compatibility."""
        _, month = self.calculate_target_year_month(ref_date)
        return month

    def find_client_subfolder(self, client: Client) -> Optional[Path]:
        """
        Scans the root directory using regex to find an existing folder
        matching the client's NIP (either full or clean alphanumeric digits).
        """
        if not self.root_folder.exists():
            return None

        # Build regex patterns: match exact nip or clean nip with non-digit boundaries
        patterns = []
        if client.nip:
            patterns.append(re.compile(re.escape(client.nip), re.IGNORECASE))
        if client.clean_nip and client.clean_nip != client.nip:
            patterns.append(re.compile(rf"(?<!\d){re.escape(client.clean_nip)}(?!\d)"))

        for entry in sorted(self.root_folder.iterdir(), key=lambda p: p.name.lower()):
            if entry.is_dir():
                for pat in patterns:
                    if pat.search(entry.name):
                        return entry

        return None

    def find_accounting_docs_subfolder(self, client_folder: Path) -> Optional[Path]:
        """
        Scans a client's folder for an existing accounting documents subfolder
        matching 'dokumenty ksi' case-insensitively (e.g. '03 Dokumenty księgowe',
        'dokumenty Ksiegowe', 'dokumenty ksiegowe').
        """
        if not client_folder.exists():
            return None

        for entry in sorted(client_folder.iterdir(), key=lambda p: p.name.lower()):
            if entry.is_dir() and self.ACCOUNTING_DOCS_PATTERN.search(entry.name):
                return entry

        return None

    def get_target_month_folder(self, client: Client, ref_date: Optional[datetime] = None) -> Optional[Path]:
        """
        Resolves an existing client folder by NIP, finds the accounting documents
        subfolder matching 'dokumenty ksi*' inside it, and creates (or reuses) the target
        <year>/<month> folder inside that subfolder (e.g. '2026/11', recognizing '01'..'12').
        Returns None without creating any folder if the client folder or accounting
        documents subfolder does not exist.
        """
        client_folder = self.find_client_subfolder(client)
        if client_folder is None:
            return None

        docs_folder = self.find_accounting_docs_subfolder(client_folder)
        if docs_folder is None:
            return None

        target_year, target_month = self.calculate_target_year_month(ref_date)
        year_folder = docs_folder / str(target_year)

        candidate_names = [str(target_month), f"{target_month:02d}"]
        # Check if folder exists as "11" or "01" under <client_folder>/<docs_folder>/<year>
        for name in candidate_names:
            candidate_path = year_folder / name
            if candidate_path.is_dir():
                return candidate_path

        # Create <client_folder>/<docs_folder>/<year>/<month> with integer string name ('1'..'12')
        target_path = year_folder / str(target_month)
        target_path.mkdir(parents=True, exist_ok=True)
        return target_path
