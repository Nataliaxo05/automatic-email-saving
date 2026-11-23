from datetime import datetime
from pathlib import Path
from clients import Client
from folder_manager import FolderManager


def test_calculate_target_month_before_or_on_cutoff_is_previous_month():
    fm = FolderManager(root_folder=Path("/dummy"), cutoff_day=20)

    # 1st to 20th -> previous month
    d1 = datetime(2026, 10, 1, 0, 0, 0)
    assert fm.calculate_target_month(d1) == 9

    d20 = datetime(2026, 10, 20, 23, 59, 59)
    assert fm.calculate_target_month(d20) == 9

    # January on or before 20th -> December (12)
    d_jan10 = datetime(2026, 1, 10, 12, 0, 0)
    assert fm.calculate_target_month(d_jan10) == 12


def test_calculate_target_month_after_cutoff_is_current_month():
    fm = FolderManager(root_folder=Path("/dummy"), cutoff_day=20)

    # After 20th (21st to end of month) -> current month
    d21 = datetime(2026, 10, 21, 0, 0, 0)
    assert fm.calculate_target_month(d21) == 10

    d31 = datetime(2026, 10, 31, 23, 59, 59)
    assert fm.calculate_target_month(d31) == 10

    # November after 20th -> November (11)
    d_nov23 = datetime(2026, 11, 23, 9, 0, 0)
    assert fm.calculate_target_month(d_nov23) == 11


def test_find_client_subfolder_regex(tmp_path: Path):
    fm = FolderManager(root_folder=tmp_path, cutoff_day=20)

    # Pre-create a folder with client's NIP inside a composite name
    existing_folder = tmp_path / "Firma Budowlana Jan Kowalski - 1234567890"
    existing_folder.mkdir()

    client = Client(short_name="Jan Kowalski", email="jan@example.com", nip="1234567890")
    found = fm.find_client_subfolder(client)
    assert found is not None
    assert found == existing_folder


def test_get_or_create_client_folder_fallback(tmp_path: Path):
    fm = FolderManager(root_folder=tmp_path, cutoff_day=20)
    client = Client(short_name="Anna Nowak", email="anna@example.com", nip="9876543210")

    # Folder does not exist initially
    folder = fm.get_or_create_client_folder(client)
    assert folder.exists()
    assert "9876543210" in folder.name


def test_get_target_month_folder_creates_expected_month(tmp_path: Path):
    fm = FolderManager(root_folder=tmp_path, cutoff_day=20)
    client = Client(short_name="Jan", email="jan@example.com", nip="1234567890")

    # 15th October (<= 20th) -> creates previous month folder ("9" / September)
    d_oct15 = datetime(2026, 10, 15)
    prev_month_folder = fm.get_target_month_folder(client, ref_date=d_oct15)
    assert prev_month_folder.exists()
    assert prev_month_folder.name == "9"

    # 25th October (> 20th) -> creates current month folder ("10" / October)
    d_oct25 = datetime(2026, 10, 25)
    curr_month_folder = fm.get_target_month_folder(client, ref_date=d_oct25)
    assert curr_month_folder.exists()
    assert curr_month_folder.name == "10"

    # 23rd November (> 20th) -> creates current month folder ("11" / November)
    d_nov23 = datetime(2026, 11, 23)
    nov_folder = fm.get_target_month_folder(client, ref_date=d_nov23)
    assert nov_folder.exists()
    assert nov_folder.name == "11"
