from pathlib import Path
from openpyxl import Workbook
from clients import Client, ClientManager
from state_manager import StateManager


def _make_state_manager(tmp_path: Path, name: str = "clients") -> StateManager:
    return StateManager(
        state_file=tmp_path / f"{name}_state.json",
        log_file=tmp_path / f"{name}_app.log",
        first_run_hours=12,
    )


def _write_clients_xlsx(path: Path, rows: list[list[object]], headers: list[str] | None = None) -> None:
    wb = Workbook()
    ws = wb.active
    ws.append(headers or ["NIP", "Nazwa skrócona", "Adres email", "Nazwa Firmy"])
    for r in rows:
        ws.append(r)
    wb.save(path)


def test_client_clean_nip():
    c1 = Client(short_name="Jan Kowalski", email="jan@example.com", nip="123-456-78-90")
    assert c1.clean_nip == "1234567890"

    c2 = Client(short_name="Anna", email="anna@example.com", nip="987 654 32 10")
    assert c2.clean_nip == "9876543210"


def test_client_manager_parsing(tmp_path: Path):
    sm = _make_state_manager(tmp_path)
    clients_file = tmp_path / "clients.xlsx"
    _write_clients_xlsx(
        clients_file,
        [
            ["1234567890", "Jan Kowalski", "jan.kowalski@example.com", "Jan Kowalski Usługi"],
            ["987-654-32-10", "  Anna Nowak  ", "   ANNA.NOWAK@FIRMA.PL  ", "Firma Nowak"],
            ["5252525252", "Piotr Wiśniewski", "kontakt@wisniewski.pl", "Wiśniewski Sp. z o.o."],
        ],
    )

    manager = ClientManager(clients_file, sm)
    clients = manager.get_all_clients()
    assert len(clients) == 3

    assert "jan.kowalski@example.com" in manager.clients_by_email
    assert "anna.nowak@firma.pl" in manager.clients_by_email
    assert "kontakt@wisniewski.pl" in manager.clients_by_email

def test_client_manager_missing_email_logs_warning(tmp_path: Path):
    sm = _make_state_manager(tmp_path, "warn")
    clients_file = tmp_path / "clients_missing_mail.xlsx"
    _write_clients_xlsx(
        clients_file,
        [
            ["1234567890", "Brak Maila", None, "Firma X"],
            ["5252525252", "Poprawny Klient", "ok@firma.pl", "Firma OK"],
        ],
    )

    manager = ClientManager(clients_file, sm)
    assert len(manager.get_all_clients()) == 1
    assert "ok@firma.pl" in manager.clients_by_email

    log_content = sm.log_file.read_text(encoding="utf-8")
    assert "[WARNING]" in log_content
    assert "Brak Maila" in log_content

def test_find_client_by_sender(tmp_path: Path):
    sm = _make_state_manager(tmp_path, "find")
    clients_file = tmp_path / "clients.xlsx"
    _write_clients_xlsx(
        clients_file,
        [
            ["1234567890", "Jan Kowalski", "jan@example.com", "Jan Kowalski"],
        ],
    )

    manager = ClientManager(clients_file, sm)

    client1 = manager.find_client_by_sender('"Jan Kowalski" <jan@example.com>')
    assert client1 is not None
    assert client1.short_name == "Jan Kowalski"
    assert client1.nip == "1234567890"

    client2 = manager.find_client_by_sender("JAN@EXAMPLE.COM")
    assert client2 is not None
    assert client2.email == "jan@example.com"

    client3 = manager.find_client_by_sender("stranger@unknown.org")
    assert client3 is None


def test_client_manager_multiple_emails_per_cell(tmp_path: Path):
    sm = _make_state_manager(tmp_path, "multi")
    clients_file = tmp_path / "clients_multi.xlsx"
    _write_clients_xlsx(
        clients_file,
        [
            ["1234567890", "Jan Kowalski", "biuro@jan.pl; faktury@jan.pl, JAN@jan.pl", "Jan Sp. z o.o."],
        ],
    )

    manager = ClientManager(clients_file, sm)
    assert len(manager.get_all_clients()) == 3
    assert manager.find_client_by_sender("biuro@jan.pl") is not None
    assert manager.find_client_by_sender("faktury@jan.pl") is not None
    assert manager.find_client_by_sender("jan@jan.pl") is not None


def test_client_manager_missing_required_columns_logs_warning(tmp_path: Path):
    sm = _make_state_manager(tmp_path, "badcols")
    clients_file = tmp_path / "clients_bad_cols.xlsx"
    _write_clients_xlsx(
        clients_file,
        [["1234567890", "Jan"]],
        headers=["NIP", "Nazwa skrócona"],
    )

    manager = ClientManager(clients_file, sm)
    assert manager.get_all_clients() == []
    assert "Missing required columns" in sm.log_file.read_text(encoding="utf-8")
