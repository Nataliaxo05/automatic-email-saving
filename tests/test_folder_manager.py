from datetime import datetime
from pathlib import Path
from clients import Client
from folder_manager import FolderManager


def test_calculate_target_month():
    fm = FolderManager(root_folder=Path("/dummy"), cutoff_day=20)

    # Day 1 to 20 -> current month
    d1 = datetime(2026, 10, 1, 0, 0, 0)
    assert fm.calculate_target_month(d1) == 10

    d20 = datetime(2026, 10, 20, 23, 59, 59)
    assert fm.calculate_target_month(d20) == 10

    # Day 21 onwards -> next month
    d21 = datetime(2026, 10, 21, 0, 0, 0)
    assert fm.calculate_target_month(d21) == 11

    d31 = datetime(2026, 10, 31, 23, 59, 59)
    assert fm.calculate_target_month(d31) == 11

    # December rollover -> January
    d_dec = datetime(2026, 12, 25, 12, 0, 0)
    assert fm.calculate_target_month(d_dec) == 1


def test_find_client_subfolder_regex(tmp_path: Path):
    fm = FolderManager(root_folder=tmp_path, cutoff_day=20)

    # Pre-create a folder with client's NIP inside a composite name
    existing_folder = tmp_path / "Firma Budowlana Jan Kowalski - 1234567890"
    existing_folder.mkdir()

    client = Client(name="Jan Kowalski", email="jan@example.com", nip="1234567890")
    found = fm.find_client_subfolder(client)
    assert found is not None
    assert found == existing_folder


def test_get_or_create_client_folder_fallback(tmp_path: Path):
    fm = FolderManager(root_folder=tmp_path, cutoff_day=20)
    client = Client(name="Anna Nowak", email="anna@example.com", nip="9876543210")

    # Folder does not exist initially
    folder = fm.get_or_create_client_folder(client)
    assert folder.exists()
    assert "9876543210" in folder.name


def test_get_target_month_folder(tmp_path: Path):
    fm = FolderManager(root_folder=tmp_path, cutoff_day=20)
    client = Client(name="Jan", email="jan@example.com", nip="1234567890")

    # 15th October -> Month 10
    d_oct15 = datetime(2026, 10, 15)
    month_folder = fm.get_target_month_folder(client, ref_date=d_oct15)
    assert month_folder.exists()
    assert month_folder.name == "10"

    # 25th October -> Month 11
    d_oct25 = datetime(2026, 10, 25)
    next_month_folder = fm.get_target_month_folder(client, ref_date=d_oct25)
    assert next_month_folder.exists()
    assert next_month_folder.name == "11"
