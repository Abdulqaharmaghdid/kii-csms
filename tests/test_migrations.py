import sqlite3


def test_legacy_schema_is_upgraded(tmp_path):
    db = tmp_path / "legacy.db"
    connection = sqlite3.connect(db)
    connection.executescript(
        """
        CREATE TABLE users (
          id INTEGER PRIMARY KEY, username VARCHAR(120), full_name VARCHAR(120),
          password_hash VARCHAR(200), role VARCHAR(20), department VARCHAR(120), phone VARCHAR(40),
          recovery_question VARCHAR(250), recovery_answer_hash VARCHAR(200), is_active BOOLEAN,
          created_by_id INTEGER, created_at DATETIME, last_login DATETIME
        );
        CREATE TABLE requests (
          id INTEGER PRIMARY KEY, requester_id INTEGER, approver_id INTEGER, project_id INTEGER,
          status VARCHAR(20), note TEXT, source VARCHAR(20), decision_note TEXT,
          decided_by_id INTEGER, created_at DATETIME, decided_at DATETIME
        );
        CREATE TABLE request_lines (
          id INTEGER PRIMARY KEY, request_id INTEGER, item_id INTEGER, part_number VARCHAR(80),
          item_name VARCHAR(200), location VARCHAR(120), qty INTEGER, unit_cost FLOAT
        );
        """
    )
    connection.close()

    from sqlalchemy import create_engine

    from server.database import Base
    from server.migrations import migrate

    engine = create_engine(f"sqlite:///{db}")
    Base.metadata.create_all(engine)
    migrate(engine)

    upgraded = sqlite3.connect(db)
    user_columns = [row[1] for row in upgraded.execute("PRAGMA table_info(users)")]
    request_columns = [row[1] for row in upgraded.execute("PRAGMA table_info(requests)")]
    line_columns = [row[1] for row in upgraded.execute("PRAGMA table_info(request_lines)")]
    upgraded.close()

    assert "must_change_password" in user_columns
    assert "token_version" in user_columns
    assert "kind" in request_columns
    assert "project_id" in line_columns
    assert "rating" in line_columns
