SCHEMA = """
CREATE TABLE IF NOT EXISTS learners (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS profiles (
    learner_id TEXT PRIMARY KEY REFERENCES learners(id) ON DELETE CASCADE,
    subject TEXT NOT NULL,
    goals TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS topics (
    id TEXT PRIMARY KEY,
    learner_id TEXT NOT NULL REFERENCES learners(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    UNIQUE (learner_id, position)
);

CREATE TABLE IF NOT EXISTS topic_progress (
    learner_id TEXT NOT NULL REFERENCES learners(id) ON DELETE CASCADE,
    topic_id TEXT NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
    attempts INTEGER NOT NULL DEFAULT 0,
    last_score REAL,
    best_score REAL,
    mastered INTEGER NOT NULL DEFAULT 0,
    easiness REAL NOT NULL DEFAULT 2.5,
    repetitions INTEGER NOT NULL DEFAULT 0,
    interval_days INTEGER NOT NULL DEFAULT 0,
    due_at TEXT,
    last_studied_at TEXT,
    PRIMARY KEY (learner_id, topic_id)
);

CREATE TABLE IF NOT EXISTS misconceptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    learner_id TEXT NOT NULL REFERENCES learners(id) ON DELETE CASCADE,
    topic_id TEXT NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
    description TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    learner_id TEXT NOT NULL REFERENCES learners(id) ON DELETE CASCADE,
    status TEXT NOT NULL CHECK (status IN ('active', 'finished')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    learner_id TEXT NOT NULL REFERENCES learners(id) ON DELETE CASCADE,
    session_id TEXT NOT NULL,
    topic_id TEXT NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
    question_index INTEGER NOT NULL,
    question_kind TEXT NOT NULL CHECK (question_kind IN ('mcq', 'short')),
    score REAL NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (session_id, topic_id, question_index)
);

CREATE INDEX IF NOT EXISTS idx_misconceptions_topic ON misconceptions (learner_id, topic_id);
CREATE INDEX IF NOT EXISTS idx_sessions_learner ON sessions (learner_id, status);

-- Databases from before the unique index below can hold several active sessions for one learner.
-- Keep the newest (rowid breaks a created_at tie) so the index can be built; this runs on every open.
UPDATE sessions SET status = 'finished'
WHERE status = 'active' AND EXISTS (
    SELECT 1 FROM sessions newer
    WHERE newer.learner_id = sessions.learner_id AND newer.status = 'active'
      AND (newer.created_at > sessions.created_at
           OR (newer.created_at = sessions.created_at AND newer.rowid > sessions.rowid))
);

-- A learner has at most one active session, whatever the callers do concurrently.
CREATE UNIQUE INDEX IF NOT EXISTS idx_sessions_one_active ON sessions (learner_id) WHERE status = 'active';

CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    learner_id TEXT NOT NULL REFERENCES learners(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    chunk_count INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_documents_learner ON documents (learner_id, created_at);
"""
