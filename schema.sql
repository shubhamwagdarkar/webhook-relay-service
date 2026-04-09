CREATE TABLE IF NOT EXISTS webhook_events (
    id          SERIAL PRIMARY KEY,
    event_id    VARCHAR(36)              NOT NULL UNIQUE,
    source      VARCHAR(50)              NOT NULL,
    event_type  VARCHAR(100)             NOT NULL,
    severity    VARCHAR(20)              NOT NULL,
    title       TEXT                     NOT NULL,
    description TEXT,
    payload     JSONB                    NOT NULL,
    metadata    JSONB                    DEFAULT '{}',
    received_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_webhook_events_source      ON webhook_events(source);
CREATE INDEX IF NOT EXISTS idx_webhook_events_severity    ON webhook_events(severity);
CREATE INDEX IF NOT EXISTS idx_webhook_events_received_at ON webhook_events(received_at);
