CREATE TABLE IF NOT EXISTS events (
    id              INTEGER PRIMARY KEY,
    category        INTEGER NOT NULL CHECK (category BETWEEN 0 AND 7),
    title           TEXT NOT NULL,
    date            TEXT NOT NULL,
    time            TEXT NOT NULL,
    venue           TEXT NOT NULL,
    organizer       TEXT NOT NULL,
    description     TEXT NOT NULL,
    capacity        INTEGER NOT NULL CHECK (capacity > 0),
    base_registered INTEGER NOT NULL DEFAULT 0 CHECK (base_registered >= 0)
);

CREATE TABLE IF NOT EXISTS registrations (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id    INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    email       TEXT NOT NULL,
    student_id  TEXT NOT NULL,
    year        TEXT NOT NULL,
    department  TEXT NOT NULL,
    token_hash  TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    UNIQUE (event_id, student_id),
    UNIQUE (event_id, email)
);
CREATE INDEX IF NOT EXISTS idx_reg_event ON registrations(event_id);
CREATE INDEX IF NOT EXISTS idx_reg_student ON registrations(student_id);

CREATE TABLE IF NOT EXISTS activity_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    actor      TEXT NOT NULL,
    action     TEXT NOT NULL,
    detail     TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
