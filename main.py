import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from clients import ClientManager
from config import Config
from folder_manager import FolderManager
from gmail_fetcher import GmailAttachmentFetcher
from state_manager import StateManager


def print_banner():
    banner = r"""
============================================================
           GMAIL AUTOMATIC ATTACHMENT SAVER
============================================================
"""
    print(banner)


def check_configuration(client_mgr: ClientManager, state_mgr: StateManager):
    """Prints diagnostic information about configuration and loaded clients."""
    print("Configuration Summary:")
    print(f" - Gmail User:            {Config.GMAIL_USER or '[NOT SET]'}")
    print(f" - IMAP Server:           {Config.IMAP_SERVER}:{Config.IMAP_PORT}")
    print(f" - Only Unseen Emails:    {Config.ONLY_UNSEEN}")
    print(f" - First Run Lookback:    {Config.FIRST_RUN_LOOKBACK_HOURS} hours")
    print(f" - Month Cutoff Day:      {Config.MONTH_CUTOFF_DAY}")
    print(f" - Shared Folder Root:    {Config.SHARED_FOLDER_ROOT}")
    print(f" - Clients File:          {Config.CLIENTS_FILE_PATH}")
    print(f" - State File:            {Config.STATE_FILE_PATH}")
    print(f" - Log File:              {Config.LOG_FILE_PATH}")
    print()

    clients = client_mgr.get_all_clients()
    print(f"Loaded {len(clients)} client(s) from {Config.CLIENTS_FILE_PATH.name}:")
    for idx, c in enumerate(clients, start=1):
        print(f"  {idx}. {c.short_name} | Email: {c.email} | NIP: {c.nip} (Clean: {c.clean_nip})")
    print()


def main():
    parser = argparse.ArgumentParser(description="Automatic Gmail Attachment Downloader & PDF Archiver")
    parser.add_argument("--check-config", action="store_true", help="Display loaded configuration and clients list")
    parser.add_argument("--reset-state", action="store_true", help="Reset state.json to start fresh (e.g. 12h lookback)")
    args = parser.parse_args()

    # Initialize State Manager
    state_mgr = StateManager(
        state_file=Config.STATE_FILE_PATH,
        log_file=Config.LOG_FILE_PATH,
        first_run_hours=Config.FIRST_RUN_LOOKBACK_HOURS
    )

    if args.reset_state:
        if Config.STATE_FILE_PATH.exists():
            Config.STATE_FILE_PATH.unlink()
            print(f"State file {Config.STATE_FILE_PATH} has been deleted.")
        state_mgr.load_state()
        print("State has been reset. Next run will treat as first connection (12h lookback).")
        return

    # Initialize Client Manager
    client_mgr = ClientManager(clients_file=Config.CLIENTS_FILE_PATH, state_manager=state_mgr)

    if args.check_config:
        print_banner()
        check_configuration(client_mgr, state_mgr)
        return

    # Validate mandatory credentials
    validation_errors = Config.validate()
    if validation_errors:
        print_banner()
        print("ERROR: Missing configuration settings:")
        for err in validation_errors:
            print(f"  - {err}")
        print("\nPlease update your '.env' file or 'config.py' with your credentials.")
        sys.exit(1)

    # Initialize Folder Manager
    folder_mgr = FolderManager(
        root_folder=Config.SHARED_FOLDER_ROOT,
        cutoff_day=Config.MONTH_CUTOFF_DAY
    )

    # Initialize Gmail Fetcher
    fetcher = GmailAttachmentFetcher(
        client_manager=client_mgr,
        folder_manager=folder_mgr,
        state_manager=state_mgr,
        imap_server=Config.IMAP_SERVER,
        imap_port=Config.IMAP_PORT,
        username=Config.GMAIL_USER,
        password=Config.GMAIL_APP_PASSWORD,
        only_unseen=Config.ONLY_UNSEEN,
        require_attachments=True,
        font_path=Config.WINDOWS_FONT_PATH
    )

    state_mgr.logger.info("Starting email fetch cycle...")
    try:
        messages_count, attachments_count = fetcher.process_inbox()
        state_mgr.logger.info(
            f"Cycle finished successfully: {messages_count} emails processed, {attachments_count} attachments saved."
        )
    except Exception as e:
        state_mgr.logger.error(f"Error during email fetch cycle: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
