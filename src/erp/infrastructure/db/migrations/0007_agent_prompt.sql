-- Persistent manager instructions injected into the assistant agent prompt.
SET search_path = public;

CREATE SCHEMA IF NOT EXISTS agent;

CREATE TABLE agent.prompt_settings (
    id int PRIMARY KEY CHECK (id = 1),
    prompt text NOT NULL DEFAULT '',
    updated_by int REFERENCES identity.users(id),
    updated_at timestamptz NOT NULL DEFAULT now()
);

INSERT INTO agent.prompt_settings (id, prompt) VALUES (1, '');
