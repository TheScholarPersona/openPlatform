-- Module: org.openplatform.common.workitems
-- Business object WorkItem incl. outbox columns for the reliable process start (ADR-0007)

CREATE TABLE work_item
(
    id                    UUID PRIMARY KEY,
    version               BIGINT       NOT NULL,
    title                 VARCHAR(200) NOT NULL,
    description           TEXT         NOT NULL,
    status                VARCHAR(20)  NOT NULL,
    idempotency_key       VARCHAR(100),
    request_hash          VARCHAR(64)  NOT NULL,
    process_definition_id VARCHAR(100),
    process_instance_key  BIGINT,
    start_published_at    TIMESTAMP WITH TIME ZONE,
    start_attempts        INTEGER      NOT NULL DEFAULT 0,
    next_start_attempt_at TIMESTAMP WITH TIME ZONE,
    last_start_error      TEXT,
    result_decision       VARCHAR(20),
    result_summary        TEXT,
    result_specification  JSONB,
    result_validation     JSONB,
    failure_reason        TEXT,
    created_at            TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at            TIMESTAMP WITH TIME ZONE NOT NULL,
    completed_at          TIMESTAMP WITH TIME ZONE,
    CONSTRAINT uk_work_item_idempotency_key UNIQUE (idempotency_key),
    CONSTRAINT ck_work_item_status CHECK (status IN ('ACCEPTED', 'PROCESSING', 'COMPLETED', 'REJECTED', 'FAILED'))
);

-- Outbox polling: accepted work items whose process start has not been published yet
CREATE INDEX ix_work_item_pending_start ON work_item (next_start_attempt_at)
    WHERE status = 'ACCEPTED' AND start_published_at IS NULL;

CREATE TABLE work_item_acceptance_criterion
(
    work_item_id UUID          NOT NULL REFERENCES work_item (id) ON DELETE CASCADE,
    position     INTEGER       NOT NULL,
    criterion    VARCHAR(1000) NOT NULL,
    PRIMARY KEY (work_item_id, position)
);
