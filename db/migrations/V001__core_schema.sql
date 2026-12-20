-- EVENTFLOW core schema.
-- UUID primary keys; every event-scoped relation carries event_id and references its parent through a
-- composite foreign key (event_id, id) so that rows of different events can never be linked.
-- Instants are timestamptz (UTC); events keep their IANA zone.

CREATE TABLE users (
    id            uuid PRIMARY KEY,
    email         text NOT NULL UNIQUE CHECK (email = lower(email)),
    display_name  text NOT NULL CHECK (length(display_name) BETWEEN 1 AND 120),
    password_hash text,
    locale        text NOT NULL DEFAULT 'en' CHECK (locale IN ('en', 'de')),
    synthetic     boolean NOT NULL DEFAULT true,
    created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE sessions (
    id          uuid PRIMARY KEY,
    user_id     uuid NOT NULL REFERENCES users (id),
    token_hash  bytea NOT NULL UNIQUE,
    csrf_token  text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    expires_at  timestamptz NOT NULL,
    revoked_at  timestamptz
);

CREATE TABLE events (
    id               uuid PRIMARY KEY,
    org_id           uuid NOT NULL,
    name             text NOT NULL,
    timezone         text NOT NULL,
    window_start     timestamptz NOT NULL,
    window_end       timestamptz NOT NULL CHECK (window_end > window_start),
    mode             text NOT NULL DEFAULT 'live' CHECK (mode IN ('live', 'rehearsal')),
    source_event_id  uuid REFERENCES events (id),
    current_revision integer NOT NULL DEFAULT 0,
    facts_version    bigint NOT NULL DEFAULT 0,
    last_seq         bigint NOT NULL DEFAULT 0,
    dispatch_paused  boolean NOT NULL DEFAULT false,
    created_by       uuid NOT NULL REFERENCES users (id),
    created_at       timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE runs (
    id                uuid PRIMARY KEY,
    event_id          uuid NOT NULL REFERENCES events (id),
    mode              text NOT NULL CHECK (mode IN ('live', 'rehearsal')),
    workflow_version  text NOT NULL,
    origin_at         timestamptz NOT NULL,
    status            text NOT NULL DEFAULT 'planning' CHECK (status IN ('planning', 'live', 'closed')),
    clock_mode        text NOT NULL DEFAULT 'real' CHECK (clock_mode IN ('real', 'simulated')),
    clock_anchor_real timestamptz,
    clock_anchor_sim  timestamptz,
    clock_rate        numeric NOT NULL DEFAULT 1 CHECK (clock_rate IN (0, 1)),
    created_at        timestamptz NOT NULL DEFAULT now(),
    UNIQUE (event_id, id),
    CHECK (clock_mode = 'real' OR (clock_anchor_real IS NOT NULL AND clock_anchor_sim IS NOT NULL))
);
CREATE UNIQUE INDEX runs_one_live_per_event ON runs (event_id) WHERE status <> 'closed';

CREATE TABLE resources (
    id        uuid PRIMARY KEY,
    event_id  uuid NOT NULL REFERENCES events (id),
    key       text NOT NULL,
    name      text NOT NULL,
    kind      text NOT NULL CHECK (kind IN ('person', 'group', 'place', 'equipment')),
    capacity  integer NOT NULL CHECK (capacity >= 1),
    mobile    boolean NOT NULL DEFAULT false,
    contact   text,
    UNIQUE (event_id, id),
    UNIQUE (event_id, key)
);

CREATE TABLE memberships (
    event_id    uuid NOT NULL REFERENCES events (id),
    user_id     uuid NOT NULL REFERENCES users (id),
    role        text NOT NULL CHECK (role IN ('coordinator', 'contributor', 'observer')),
    resource_id uuid,
    created_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (event_id, user_id),
    FOREIGN KEY (event_id, resource_id) REFERENCES resources (event_id, id)
);

CREATE TABLE invitations (
    id           uuid PRIMARY KEY,
    event_id     uuid NOT NULL REFERENCES events (id),
    role         text NOT NULL CHECK (role IN ('coordinator', 'contributor', 'observer')),
    resource_id  uuid,
    display_name text NOT NULL,
    email        text,
    token_hash   bytea NOT NULL UNIQUE,
    expires_at   timestamptz NOT NULL,
    used_at      timestamptz,
    used_by      uuid REFERENCES users (id),
    created_by   uuid NOT NULL REFERENCES users (id),
    created_at   timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (event_id, resource_id) REFERENCES resources (event_id, id)
);

CREATE TABLE transfers (
    event_id    uuid NOT NULL,
    resource_id uuid NOT NULL,
    from_zone   text NOT NULL,
    to_zone     text NOT NULL,
    minutes     integer NOT NULL CHECK (minutes >= 0),
    PRIMARY KEY (event_id, resource_id, from_zone, to_zone),
    FOREIGN KEY (event_id, resource_id) REFERENCES resources (event_id, id)
);

CREATE TABLE activities (
    id              uuid PRIMARY KEY,
    event_id        uuid NOT NULL,
    run_id          uuid NOT NULL,
    key             text NOT NULL,
    title           text NOT NULL,
    zone            text,
    notes           text NOT NULL DEFAULT '',
    fixed_start     timestamptz,
    earliest        timestamptz,
    latest_end      timestamptz,
    min_minutes     integer NOT NULL CHECK (min_minutes >= 1),
    planned_minutes integer NOT NULL CHECK (planned_minutes >= min_minutes),
    optional        boolean NOT NULL DEFAULT false,
    created_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE (event_id, id),
    UNIQUE (run_id, key),
    FOREIGN KEY (event_id, run_id) REFERENCES runs (event_id, id)
);

CREATE TABLE orders (
    id            uuid PRIMARY KEY,
    event_id      uuid NOT NULL,
    run_id        uuid NOT NULL,
    activity_id   uuid NOT NULL,
    state         text NOT NULL CHECK (state IN ('PLANNED', 'READY', 'ACTIVE', 'DONE', 'HOLD', 'CANCELLED')),
    actual_start  timestamptz,
    actual_end    timestamptz,
    forecast_end  timestamptz,
    hold_reason   text,
    row_version   integer NOT NULL DEFAULT 1,
    updated_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (event_id, id),
    UNIQUE (run_id, activity_id),
    FOREIGN KEY (event_id, activity_id) REFERENCES activities (event_id, id),
    FOREIGN KEY (event_id, run_id) REFERENCES runs (event_id, id),
    CHECK (state NOT IN ('ACTIVE', 'DONE') OR actual_start IS NOT NULL),
    CHECK (state <> 'DONE' OR (actual_end IS NOT NULL AND actual_end >= actual_start))
);

CREATE TABLE edges (
    event_id    uuid NOT NULL,
    before_id   uuid NOT NULL,
    after_id    uuid NOT NULL,
    lag_minutes integer NOT NULL DEFAULT 0 CHECK (lag_minutes >= 0),
    PRIMARY KEY (event_id, before_id, after_id),
    FOREIGN KEY (event_id, before_id) REFERENCES activities (event_id, id),
    FOREIGN KEY (event_id, after_id) REFERENCES activities (event_id, id),
    CHECK (before_id <> after_id)
);

CREATE TABLE demands (
    event_id    uuid NOT NULL,
    activity_id uuid NOT NULL,
    resource_id uuid NOT NULL,
    units       integer NOT NULL CHECK (units >= 1),
    PRIMARY KEY (event_id, activity_id, resource_id),
    FOREIGN KEY (event_id, activity_id) REFERENCES activities (event_id, id),
    FOREIGN KEY (event_id, resource_id) REFERENCES resources (event_id, id)
);

-- Execution locks: rows exist while an order is ACTIVE.
CREATE TABLE allocations (
    event_id     uuid NOT NULL,
    order_id     uuid NOT NULL,
    resource_id  uuid NOT NULL,
    units        integer NOT NULL CHECK (units >= 1),
    acquired_at  timestamptz NOT NULL,
    released_at  timestamptz,
    PRIMARY KEY (event_id, order_id, resource_id),
    FOREIGN KEY (event_id, order_id) REFERENCES orders (event_id, id),
    FOREIGN KEY (event_id, resource_id) REFERENCES resources (event_id, id)
);
CREATE INDEX allocations_open ON allocations (event_id, resource_id) WHERE released_at IS NULL;

-- Published revisions. Revision 1 is the baseline and immutable after go-live.
CREATE TABLE plans (
    event_id     uuid NOT NULL REFERENCES events (id),
    revision     integer NOT NULL CHECK (revision >= 1),
    run_id       uuid NOT NULL,
    kind         text NOT NULL CHECK (kind IN ('baseline', 'published')),
    proposal_id  uuid,
    approved_by  uuid NOT NULL REFERENCES users (id),
    approved_at  timestamptz NOT NULL,
    PRIMARY KEY (event_id, revision),
    FOREIGN KEY (event_id, run_id) REFERENCES runs (event_id, id)
);

CREATE TABLE slots (
    event_id    uuid NOT NULL,
    revision    integer NOT NULL,
    activity_id uuid NOT NULL,
    start_at    timestamptz NOT NULL,
    end_at      timestamptz NOT NULL CHECK (end_at > start_at),
    PRIMARY KEY (event_id, revision, activity_id),
    FOREIGN KEY (event_id, revision) REFERENCES plans (event_id, revision),
    FOREIGN KEY (event_id, activity_id) REFERENCES activities (event_id, id)
);

CREATE TABLE requests (
    id           uuid PRIMARY KEY,
    event_id     uuid NOT NULL,
    run_id       uuid NOT NULL,
    requested_by uuid NOT NULL REFERENCES users (id),
    status       text NOT NULL CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED')),
    payload      jsonb NOT NULL,
    activity_id  uuid,
    created_at   timestamptz NOT NULL,
    decided_at   timestamptz,
    decided_by   uuid REFERENCES users (id),
    UNIQUE (event_id, id),
    FOREIGN KEY (event_id, run_id) REFERENCES runs (event_id, id),
    FOREIGN KEY (event_id, activity_id) REFERENCES activities (event_id, id)
);

CREATE TABLE workflows (
    id             uuid PRIMARY KEY,
    event_id       uuid NOT NULL,
    run_id         uuid NOT NULL,
    kind           text NOT NULL,
    version        text NOT NULL,
    state          text NOT NULL,
    deadline       timestamptz,
    correlation_id uuid NOT NULL,
    context        jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at     timestamptz NOT NULL DEFAULT now(),
    updated_at     timestamptz NOT NULL DEFAULT now(),
    UNIQUE (event_id, id),
    FOREIGN KEY (event_id, run_id) REFERENCES runs (event_id, id)
);
-- At most one open replan workflow per run.
CREATE UNIQUE INDEX workflows_one_open_replan ON workflows (run_id)
    WHERE kind = 'replan' AND state IN ('RECEIVED', 'SOLVING', 'REVIEW', 'BLOCKED');

-- Timers. clock = 'real' uses wall time (technical delays), 'run' uses the run clock (domain deadlines).
CREATE TABLE timers (
    id          uuid PRIMARY KEY,
    event_id    uuid NOT NULL,
    workflow_id uuid NOT NULL,
    kind        text NOT NULL,
    clock       text NOT NULL CHECK (clock IN ('real', 'run')),
    due_at      timestamptz NOT NULL,
    payload     jsonb NOT NULL DEFAULT '{}'::jsonb,
    fired_at    timestamptz,
    cancelled   boolean NOT NULL DEFAULT false,
    FOREIGN KEY (event_id, workflow_id) REFERENCES workflows (event_id, id)
);
CREATE UNIQUE INDEX timers_one_pending ON timers (workflow_id, kind) WHERE fired_at IS NULL AND NOT cancelled;

CREATE TABLE jobs (
    id            uuid PRIMARY KEY,
    event_id      uuid NOT NULL,
    run_id        uuid NOT NULL,
    workflow_id   uuid,
    base_revision integer NOT NULL,
    facts_version bigint NOT NULL,
    request_ids   uuid[] NOT NULL DEFAULT '{}',
    requested_by  uuid REFERENCES users (id),
    status        text NOT NULL CHECK (status IN ('QUEUED', 'RUNNING', 'DONE', 'STALE', 'FAILED')),
    outcome       text CHECK (outcome IN ('FEASIBLE', 'INFEASIBLE', 'UNKNOWN', 'INVALID_INPUT')),
    result        jsonb,
    attempts      integer NOT NULL DEFAULT 0,
    leased_until  timestamptz,
    created_at    timestamptz NOT NULL DEFAULT now(),
    finished_at   timestamptz,
    UNIQUE (event_id, id),
    FOREIGN KEY (event_id, run_id) REFERENCES runs (event_id, id),
    FOREIGN KEY (event_id, workflow_id) REFERENCES workflows (event_id, id)
);

CREATE TABLE proposals (
    id            uuid PRIMARY KEY,
    event_id      uuid NOT NULL,
    run_id        uuid NOT NULL,
    job_id        uuid NOT NULL,
    rank          integer NOT NULL,
    base_revision integer NOT NULL,
    facts_version bigint NOT NULL,
    status        text NOT NULL CHECK (status IN ('READY', 'APPROVED', 'REJECTED', 'STALE', 'SUPERSEDED', 'EXPIRED')),
    payload       jsonb NOT NULL,
    expires_at    timestamptz NOT NULL,
    created_at    timestamptz NOT NULL,
    decided_by    uuid REFERENCES users (id),
    decided_at    timestamptz,
    reason        text,
    UNIQUE (event_id, id),
    FOREIGN KEY (event_id, job_id) REFERENCES jobs (event_id, id)
);

-- Facts: append-only event log. sequence is allocated under the event row lock.
CREATE TABLE facts (
    message_id     uuid PRIMARY KEY,
    event_id       uuid NOT NULL REFERENCES events (id),
    run_id         uuid,
    seq            bigint NOT NULL,
    type           text NOT NULL,
    schema_version integer NOT NULL,
    occurred_at    timestamptz NOT NULL,
    actor_id       uuid,
    correlation_id uuid NOT NULL,
    causation_id   uuid,
    payload        jsonb NOT NULL,
    UNIQUE (event_id, seq)
);

CREATE TABLE outbox (
    id              uuid PRIMARY KEY REFERENCES facts (message_id),
    event_id        uuid NOT NULL REFERENCES events (id),
    seq             bigint NOT NULL,
    kind            text NOT NULL,
    schema_version  integer NOT NULL,
    envelope        jsonb NOT NULL,
    status          text NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'DONE', 'PARKED')),
    attempts        integer NOT NULL DEFAULT 0,
    next_attempt_at timestamptz NOT NULL DEFAULT now(),
    leased_until    timestamptz,
    last_error      text,
    created_at      timestamptz NOT NULL DEFAULT now(),
    done_at         timestamptz,
    UNIQUE (event_id, seq)
);
CREATE INDEX outbox_pending ON outbox (event_id, seq) WHERE status = 'PENDING';

CREATE TABLE inbox (
    consumer     text NOT NULL,
    message_id   uuid NOT NULL,
    event_id     uuid NOT NULL REFERENCES events (id),
    processed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (consumer, message_id)
);

CREATE TABLE idempotency (
    actor_id     uuid NOT NULL REFERENCES users (id),
    route        text NOT NULL,
    key          text NOT NULL CHECK (length(key) BETWEEN 8 AND 128),
    event_id     uuid REFERENCES events (id),
    request_hash text NOT NULL,
    status_code  integer,
    response     jsonb,
    created_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (actor_id, route, key)
);

CREATE TABLE notifications (
    id           uuid PRIMARY KEY,
    event_id     uuid NOT NULL,
    run_id       uuid NOT NULL,
    recipient_id uuid NOT NULL REFERENCES users (id),
    revision     integer NOT NULL,
    order_id     uuid NOT NULL,
    old_start    timestamptz,
    old_end      timestamptz,
    new_start    timestamptz,
    new_end      timestamptz,
    status       text NOT NULL CHECK (status IN ('SENT', 'ACKNOWLEDGED', 'SUPERSEDED')),
    sent_at      timestamptz NOT NULL,
    due_at       timestamptz NOT NULL,
    acked_at     timestamptz,
    escalated_at timestamptz,
    UNIQUE (event_id, recipient_id, revision, order_id),
    FOREIGN KEY (event_id, order_id) REFERENCES orders (event_id, id),
    FOREIGN KEY (event_id, revision) REFERENCES plans (event_id, revision)
);

CREATE TABLE alerts (
    id          uuid PRIMARY KEY,
    event_id    uuid NOT NULL REFERENCES events (id),
    run_id      uuid,
    kind        text NOT NULL,
    ref         text NOT NULL,
    severity    text NOT NULL CHECK (severity IN ('info', 'warning', 'critical')),
    params      jsonb NOT NULL DEFAULT '{}'::jsonb,
    status      text NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'RESOLVED')),
    created_at  timestamptz NOT NULL,
    resolved_at timestamptz
);
CREATE UNIQUE INDEX alerts_one_open ON alerts (event_id, kind, ref) WHERE status = 'OPEN';

CREATE TABLE audit (
    id             bigserial PRIMARY KEY,
    event_id       uuid REFERENCES events (id),
    actor_id       uuid,
    action         text NOT NULL,
    entity         text NOT NULL,
    entity_id      text,
    data           jsonb NOT NULL DEFAULT '{}'::jsonb,
    correlation_id uuid,
    at             timestamptz NOT NULL DEFAULT now()
);

CREATE FUNCTION audit_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'table % is append-only', TG_TABLE_NAME;
END;
$$;
CREATE TRIGGER audit_no_update BEFORE UPDATE OR DELETE ON audit
    FOR EACH ROW EXECUTE FUNCTION audit_append_only();
CREATE TRIGGER facts_no_update BEFORE UPDATE OR DELETE ON facts
    FOR EACH ROW EXECUTE FUNCTION audit_append_only();
