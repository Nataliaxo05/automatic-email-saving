import re
from datetime import datetime
from pathlib import Path
from typing import Optional
from clients import Client
from typing import Optional, Tuple


class FolderManager:
    """Manages directory lookup and creation for clients and monthly attachment storage."""

    def __init__(self, root_folder: Path, cutoff_day: int = 20):
        self.root_folder = Path(root_folder)
        self.cutoff_day = cutoff_day
        # Ensure the root shared directory exists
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

        for entry in self.root_folder.iterdir():
            if entry.is_dir():
                for pat in patterns:
                    if pat.search(entry.name):
                        return entry

        return None

    def get_or_create_client_folder(self, client: Client) -> Path:
        """
        Returns the client folder if found by NIP regex, or creates a new one
        using the client's NIP if none exists.
        """
        existing_folder = self.find_client_subfolder(client)
        if existing_folder is not None:
            return existing_folder

        # If not found, create a new subfolder using the client's NIP
        folder_name = client.clean_nip if client.clean_nip else client.nip
        new_folder = self.root_folder / folder_name
        new_folder.mkdir(parents=True, exist_ok=True)
        return new_folder

    def get_target_month_folder(self, client: Client, ref_date: Optional[datetime] = None) -> Path:
        """
        Resolves or creates the target month folder (e.g. '1', '2', ..., '11', '12')
        inside the client's folder. Also recognizes existing zero-padded folders like '01'.
        """
        client_folder = self.get_or_create_client_folder(client)
        target_year, target_month = self.calculate_target_year_month(ref_date)

        year_folder = client_folder / str(target_year)

        candidate_names = [str(target_month), f"{target_month:02d}"]
        # Check if folder exists as "11" or "01" under <client_folder>/<year>
        for name in candidate_names:
            candidate_path = year_folder / name
            if candidate_path.is_dir():
                return candidate_path

        # By default create <client_folder>/<year>/<month> with standard integer string name ('1'..'12')
        target_path = year_folder / str(target_month)
        target_path.mkdir(parents=True, exist_ok=True)
        return target_path
