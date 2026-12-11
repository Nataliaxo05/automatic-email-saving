from datetime import datetime, timedelta, timezone
from pathlib import Path
from state_manager import StateManager


def test_first_run_lookback(tmp_path: Path):
    state_file = tmp_path / "state.json"
    log_file = tmp_path / "app.log"

    sm = StateManager(state_file=state_file, log_file=log_file, first_run_hours=12)
    lookback = sm.get_effective_lookback_time()

    now = datetime.now(timezone.utc)
    expected_approx = now - timedelta(hours=12)

    diff = abs((lookback - expected_approx).total_seconds())
    assert diff < 5  # within 5 seconds


def test_record_connection_and_persistence(tmp_path: Path):
    state_file = tmp_path / "state.json"
    log_file = tmp_path / "app.log"

    sm = StateManager(state_file=state_file, log_file=log_file, first_run_hours=12)

    msg_id = "<msg-100@example.com>"
    assert not sm.is_message_processed(msg_id)
    sm.mark_message_processed(msg_id)
    assert sm.is_message_processed(msg_id)

    conn_time = datetime(2026, 11, 22, 12, 0, 0, tzinfo=timezone.utc)
    sm.record_connection_and_save(connection_time=conn_time, messages_processed=1, attachments_saved=2)

    assert state_file.exists()
    assert log_file.exists()

    # Re-initialize state manager to verify persistence
    sm_new = StateManager(state_file=state_file, log_file=log_file, first_run_hours=12)
    assert sm_new.last_connection_time == conn_time
    assert sm_new.is_message_processed(msg_id)
    assert sm_new.get_effective_lookback_time() == conn_time
