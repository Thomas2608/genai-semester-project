-- RAG-Tabellen für die Rechtstexte (EU AI Act, VO (EU) 2024/1689).
--
-- Im Supabase SQL Editor (oder per psql als Owner) ausführen.
-- Wiederholbar: legt fehlende Tabellen/Spalten an und lässt vorhandene Daten stehen.
-- Passt zum bisherigen Schema von Andis DB (source_documents, source_passages
-- mit passage_id/document_id/citation_label/passage_order/original_text/embedding).
--
-- Embedding-Dimension: Die Spalte `embedding` hat bewusst KEINE feste Dimension.
-- So funktioniert jedes Embedding-Modell der Hochschul-API, ohne dass das Schema
-- angepasst werden muss. Welches Modell eine Zeile erzeugt hat, steht in
-- `embedding_model`; die Suche vergleicht nur Vektoren desselben Modells.
-- Bei ca. 1.000-2.000 Passagen ist eine exakte Suche ohne Index schnell genug.

create extension if not exists vector with schema public;

create schema if not exists radar;

-- Quelldokumente -------------------------------------------------------------
create table if not exists radar.source_documents (
    document_id  text primary key            -- z. B. 'ai-act-de'
);

alter table radar.source_documents
    add column if not exists title        text,
    add column if not exists celex        text,          -- z. B. '32024R1689'
    add column if not exists language     text,          -- 'de', 'en'
    add column if not exists source_url   text,
    add column if not exists retrieved_at timestamptz,
    add column if not exists sha256       text;

-- Passagen (ein Absatz / eine Nummer / ein Erwägungsgrund je Zeile) -----------
create table if not exists radar.source_passages (
    passage_id      bigint generated always as identity primary key,
    document_id     text not null references radar.source_documents on delete cascade,
    citation_label  text not null,           -- z. B. 'Art. 50 Abs. 1'
    passage_order   int  not null,
    original_text   text not null,
    embedding       public.vector,
    unique (document_id, passage_order)
);

alter table radar.source_passages
    add column if not exists kind            text,     -- 'article' | 'annex' | 'recital'
    add column if not exists article         text,     -- z. B. 'Art. 50', 'Anhang III', 'ErwG 132'
    add column if not exists heading         text,     -- Titel des Artikels/Anhangs
    add column if not exists chapter         text,     -- z. B. 'Kapitel IV – Transparenzpflichten ...'
    add column if not exists embedding_model text;

-- Falls die Tabelle aus dem alten Dump kommt (embedding vector(1024)):
-- feste Dimension entfernen, damit jedes Modell passt. Ein alter Vektor-Index
-- muss dafür weg (wird bei der Datenmenge nicht gebraucht).
drop index if exists radar.source_passages_embedding_idx;
alter table radar.source_passages alter column embedding type public.vector;

-- Volltextsuche (deutsch) als Ergänzung und als Fallback ohne Embeddings
alter table radar.source_passages
    add column if not exists fts tsvector generated always as (
        to_tsvector('german',
            coalesce(citation_label, '') || ' ' ||
            coalesce(heading, '') || ' ' ||
            original_text)
    ) stored;

create index if not exists source_passages_fts_idx
    on radar.source_passages using gin (fts);
create index if not exists source_passages_article_idx
    on radar.source_passages (document_id, article);
create index if not exists source_passages_label_idx
    on radar.source_passages (citation_label);

-- Rechte für die App-Rolle (nur falls es sie schon gibt) ----------------------
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'radar_app') then
    grant usage on schema radar to radar_app;
    grant select, insert, update, delete
      on radar.source_documents, radar.source_passages to radar_app;
    grant usage, select on all sequences in schema radar to radar_app;
  end if;
end $$;

-- Kontrolle
select count(*) as passagen,
       count(embedding) as mit_embedding
from radar.source_passages;
