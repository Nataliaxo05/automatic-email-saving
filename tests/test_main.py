import sys
from pathlib import Path
from unittest.mock import MagicMock
from openpyxl import Workbook

import main as app_main
from config import Config


def _prepare_config(tmp_path: Path, monkeypatch):
    clients_file = tmp_path / "Firmy.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(["NIP", "Nazwa skrócona", "Adres email", "Nazwa Firmy"])
    ws.append(["1234567890", "Jan Kowalski", "jan@example.com", "Jan Kowalski"])
    wb.save(clients_file)

    shared_root = tmp_path / "shared"
    shared_root.mkdir()
    (shared_root / "Jan Kowalski - 1234567890").mkdir()

    monkeypatch.setattr(Config, "GMAIL_USER", "primary@gmail.com")
    monkeypatch.setattr(Config, "GMAIL_APP_PASSWORD", "apppass1")
    monkeypatch.setattr(Config, "IMAP_SERVER", "imap.gmail.com")
    monkeypatch.setattr(Config, "IMAP_PORT", 993)

    monkeypatch.setattr(Config, "IMAP2_USER", "biuro@custom.pl")
    monkeypatch.setattr(Config, "IMAP2_APP_PASSWORD", "apppass2")
    monkeypatch.setattr(Config, "IMAP2_SERVER", "mail.custom.pl")
    monkeypatch.setattr(Config, "IMAP2_PORT", 143)

    monkeypatch.setattr(Config, "SHARED_FOLDER_ROOT", shared_root)
    monkeypatch.setattr(Config, "CLIENTS_FILE_PATH", clients_file)
    monkeypatch.setattr(Config, "STATE_FILE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(Config, "STATE2_FILE_PATH", tmp_path / "state_cba.json")
    monkeypatch.setattr(Config, "LOG_FILE_PATH", tmp_path / "email_saving.log")


def test_config_validate_checks_both_accounts(monkeypatch):
    monkeypatch.setattr(Config, "GMAIL_USER", "")
    monkeypatch.setattr(Config, "GMAIL_APP_PASSWORD", "")
    monkeypatch.setattr(Config, "IMAP2_USER", "")
    monkeypatch.setattr(Config, "IMAP2_APP_PASSWORD", "")

    errors = Config.validate()
    assert len(errors) == 4
    assert any("GMAIL_USER" in e for e in errors)
    assert any("GMAIL_APP_PASSWORD" in e for e in errors)
    assert any("IMAP2_USER" in e for e in errors)
    assert any("IMAP2_APP_PASSWORD" in e for e in errors)


def test_main_runs_primary_and_secondary_fetchers_with_separate_states(tmp_path: Path, monkeypatch):
    _prepare_config(tmp_path, monkeypatch)

    created_fetchers = []

    class FakeFetcher:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            created_fetchers.append(self)

        def process_inbox(self):
            sm = self.kwargs["state_manager"]
            # Ensure state file gets written for each account independently
            sm.record_connection_and_save(
                connection_time=sm.get_effective_lookback_time(),
                messages_processed=1,
                attachments_saved=2,
            )
            return 1, 2

    monkeypatch.setattr(app_main, "GmailAttachmentFetcher", FakeFetcher)
    monkeypatch.setattr(sys, "argv", ["main.py"])

    app_main.main()

    assert len(created_fetchers) == 2
    assert created_fetchers[0].kwargs["username"] == "primary@gmail.com"
    assert created_fetchers[0].kwargs["imap_port"] == 993
    assert created_fetchers[1].kwargs["username"] == "biuro@custom.pl"
    assert created_fetchers[1].kwargs["imap_server"] == "mail.custom.pl"
    assert created_fetchers[1].kwargs["imap_port"] == 143

    assert Config.STATE_FILE_PATH.exists()
    assert Config.STATE2_FILE_PATH.exists()


def test_main_reset_state_deletes_both_state_files(tmp_path: Path, monkeypatch):
    _prepare_config(tmp_path, monkeypatch)
    Config.STATE_FILE_PATH.write_text("{}", encoding="utf-8")
    Config.STATE2_FILE_PATH.write_text("{}", encoding="utf-8")

    monkeypatch.setattr(sys, "argv", ["main.py", "--reset-state"])
    app_main.main()

    assert not Config.STATE_FILE_PATH.exists()
    assert not Config.STATE2_FILE_PATH.exists()


def test_config_only_unseen_env_parsing(monkeypatch):
    import config as cfg

    monkeypatch.delenv("ONLY_UNSEEN", raising=False)
    assert cfg._env_bool("ONLY_UNSEEN", default=False) is False

    for false_val in ("False", "false", "0", "no", " FALSE "):
        monkeypatch.setenv("ONLY_UNSEEN", false_val)
        assert cfg._env_bool("ONLY_UNSEEN", default=False) is False

    for true_val in ("True", "true", "1", "yes", " TRUE "):
        monkeypatch.setenv("ONLY_UNSEEN", true_val)
        assert cfg._env_bool("ONLY_UNSEEN", default=False) is True

    # Verify the loaded Config.ONLY_UNSEEN reflects .env (False by default)
    assert Config.ONLY_UNSEEN is False
