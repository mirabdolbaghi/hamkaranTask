-- pgvector-backed knowledge base for the RAG assistant.
SET search_path = public;

CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;

CREATE SCHEMA IF NOT EXISTS knowledge;

CREATE TABLE knowledge.documents (
    document_id text PRIMARY KEY,
    title text NOT NULL,
    valid_from date,
    body text NOT NULL,
    embedding vector(1536) NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

