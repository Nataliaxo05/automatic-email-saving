from datetime import datetime
from pathlib import Path
from clients import Client
from folder_manager import FolderManager


def test_calculate_target_year_month_before_or_on_cutoff():
    fm = FolderManager(root_folder=Path("/dummy"), cutoff_day=20)

    # Oct 1 to Oct 20, 2026 -> 2026 / 9
    assert fm.calculate_target_year_month(datetime(2026, 10, 1, 0, 0, 0)) == (2026, 9)
    assert fm.calculate_target_year_month(datetime(2026, 10, 20, 23, 59, 59)) == (2026, 9)

    # Before 20th of January 2027 -> previous year (2026), month 12
    assert fm.calculate_target_year_month(datetime(2027, 1, 19, 23, 59, 59)) == (2026, 12)

def test_calculate_target_year_month_after_cutoff():
    fm = FolderManager(root_folder=Path("/dummy"), cutoff_day=20)

    # After 20th of Oct 2026 -> 2026 / 10
    assert fm.calculate_target_year_month(datetime(2026, 10, 21, 0, 0, 0)) == (2026, 10)
    assert fm.calculate_target_year_month(datetime(2026, 10, 31, 23, 59, 59)) == (2026, 10)

    # Nov 23, 2026 -> 2026 / 11
    assert fm.calculate_target_year_month(datetime(2026, 11, 23, 21, 54, 0)) == (2026, 11)

def test_find_client_subfolder_regex(tmp_path: Path):
    fm = FolderManager(root_folder=tmp_path, cutoff_day=20)

    # Pre-create a folder with client's NIP inside a composite name
    existing_folder = tmp_path / "Firma Budowlana Jan Kowalski - 1234567890"
    existing_folder.mkdir()

    client = Client(short_name="Jan Kowalski", email="jan@example.com", nip="1234567890")
    found = fm.find_client_subfolder(client)
    assert found is not None
    assert found == existing_folder


def test_find_client_subfolder_hyphenated_nip_and_boundaries(tmp_path: Path):
    fm = FolderManager(root_folder=tmp_path, cutoff_day=20)

    # Folder whose name contains a longer digit sequence should NOT match 1234567890
    (tmp_path / "Inna Firma - 912345678901").mkdir()
    client = Client(short_name="Jan Kowalski", email="jan@example.com", nip="123-456-78-90")
    assert fm.find_client_subfolder(client) is None

    # Folder containing clean NIP with non-digit boundaries should match
    matching = tmp_path / "Jan Kowalski 1234567890"
    matching.mkdir()
    assert fm.find_client_subfolder(client) == matching


def test_get_target_month_folder_returns_none_when_client_folder_missing(tmp_path: Path):
    fm = FolderManager(root_folder=tmp_path, cutoff_day=20)
    client = Client(short_name="Anna Nowak", email="anna@example.com", nip="9876543210")

    result = fm.get_target_month_folder(client, ref_date=datetime(2026, 10, 15))
    assert result is None
    assert list(tmp_path.iterdir()) == []


def test_find_accounting_docs_subfolder_variants(tmp_path: Path):
    fm = FolderManager(root_folder=tmp_path, cutoff_day=20)
    client = Client(short_name="Jan", email="jan@example.com", nip="1234567890")

    variants = [
        "Dokumenty księgowe",
        "dokumenty Ksiegowe",
        "dokumenty ksiegowe",
        "03 Dokumenty księgowe",
        "03. Dokumenty Ksiegowe",
    ]

    for idx, folder_name in enumerate(variants):
        case_root = tmp_path / f"case_{idx}"
        client_folder = case_root / "Firma Jan - 1234567890"
        (client_folder / "01 Umowy").mkdir(parents=True)
        (client_folder / "02 Dokumenty kadrowe").mkdir()
        docs_folder = client_folder / folder_name
        docs_folder.mkdir()

        case_fm = FolderManager(root_folder=case_root, cutoff_day=20)
        assert case_fm.find_accounting_docs_subfolder(client_folder) == docs_folder

        month_path = case_fm.get_target_month_folder(client, ref_date=datetime(2026, 10, 25))
        assert month_path == docs_folder / "2026" / "10"
        assert month_path.is_dir()


def test_get_target_month_folder_returns_none_when_docs_subfolder_missing(tmp_path: Path):
    fm = FolderManager(root_folder=tmp_path, cutoff_day=20)
    client_folder = tmp_path / "Firma Jan - 1234567890"
    (client_folder / "01 Umowy").mkdir(parents=True)
    client = Client(short_name="Jan", email="jan@example.com", nip="1234567890")

    result = fm.get_target_month_folder(client, ref_date=datetime(2026, 10, 15))
    assert result is None
    assert not (client_folder / "2026").exists()


def test_get_target_month_folder_creates_year_and_month_path(tmp_path: Path):
    fm = FolderManager(root_folder=tmp_path, cutoff_day=20)
    client_folder = tmp_path / "Firma Jan - 1234567890"
    docs_folder = client_folder / "03 Dokumenty księgowe"
    docs_folder.mkdir(parents=True)
    client = Client(short_name="Jan", email="jan@example.com", nip="1234567890")

    # 15th Oct 2026 (<= 20th) -> <client_folder>/<docs_folder>/2026/9
    folder_oct15 = fm.get_target_month_folder(client, ref_date=datetime(2026, 10, 15))
    assert folder_oct15 is not None
    assert folder_oct15.exists()
    assert folder_oct15 == docs_folder / "2026" / "9"

    # 25th Oct 2026 (> 20th) -> <client_folder>/<docs_folder>/2026/10
    folder_oct25 = fm.get_target_month_folder(client, ref_date=datetime(2026, 10, 25))
    assert folder_oct25 is not None
    assert folder_oct25.exists()
    assert folder_oct25 == docs_folder / "2026" / "10"

    # 10th Jan 2027 (<= 20th) -> <client_folder>/<docs_folder>/2026/12
    folder_jan10 = fm.get_target_month_folder(client, ref_date=datetime(2027, 1, 10))
    assert folder_jan10 is not None
    assert folder_jan10.exists()
    assert folder_jan10 == docs_folder / "2026" / "12"


def test_get_target_month_folder_reuses_zero_padded_month_folder(tmp_path: Path):
    fm = FolderManager(root_folder=tmp_path, cutoff_day=20)
    client_folder = tmp_path / "1234567890"
    docs_folder = client_folder / "dokumenty Ksiegowe"
    padded_month = docs_folder / "2026" / "09"
    padded_month.mkdir(parents=True)
    client = Client(short_name="Jan", email="jan@example.com", nip="1234567890")

    resolved = fm.get_target_month_folder(client, ref_date=datetime(2026, 10, 15))
    assert resolved == padded_month
    assert not (docs_folder / "2026" / "9").exists()
