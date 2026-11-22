import pytest
from pathlib import Path
from clients import Client, ClientManager


def test_client_clean_nip():
    c1 = Client(name="Jan Kowalski", email="jan@example.com", nip="123-456-78-90")
    assert c1.clean_nip == "1234567890"

    c2 = Client(name="Anna", email="anna@example.com", nip="PL9876543210")
    assert c2.clean_nip == "PL9876543210"


def test_client_manager_parsing(tmp_path: Path):
    clients_file = tmp_path / "clients.txt"
    clients_file.write_text(
        "# Comment line\n"
        "\n"
        "Jan Kowalski; jan.kowalski@example.com; 1234567890\n"
        "  Anna Nowak  ;   ANNA.NOWAK@FIRMA.PL  ; 987-654-32-10  \n"
        "Invalid Line without semicolons\n"
        "Piotr Wiśniewski; kontakt@wisniewski.pl; 5252525252\n",
        encoding="utf-8"
    )

    manager = ClientManager(clients_file)
    clients = manager.get_all_clients()
    assert len(clients) == 3

    assert "jan.kowalski@example.com" in manager.clients_by_email
    assert "anna.nowak@firma.pl" in manager.clients_by_email
    assert "kontakt@wisniewski.pl" in manager.clients_by_email


def test_find_client_by_sender(tmp_path: Path):
    clients_file = tmp_path / "clients.txt"
    clients_file.write_text(
        "Jan Kowalski; jan@example.com; 1234567890\n",
        encoding="utf-8"
    )

    manager = ClientManager(clients_file)

    # From header formats
    client1 = manager.find_client_by_sender('"Jan Kowalski" <jan@example.com>')
    assert client1 is not None
    assert client1.name == "Jan Kowalski"
    assert client1.nip == "1234567890"

    client2 = manager.find_client_by_sender("JAN@EXAMPLE.COM")
    assert client2 is not None
    assert client2.email == "jan@example.com"

    # Unknown sender
    client3 = manager.find_client_by_sender("stranger@unknown.org")
    assert client3 is None
