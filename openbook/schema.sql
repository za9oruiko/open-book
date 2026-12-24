create extension if not exists vector;

create table if not exists edition (
    id      text primary key,         -- "ADN 2025"
    source  text not null,            -- where the PDF came from
    version text not null             -- of the PDF, the search model and the code that reads them
);

create table if not exists passage (
    id      integer primary key,      -- reading order
    edition text    not null references edition on delete cascade,
    number  text    not null,         -- 7.1.4.1.1
    entry   text    not null,         -- the term in 1.2.1, the special provision in 3.3.1
    title   text    not null,
    path    text    not null,         -- titles of the sections around it
    body    text    not null,
    page    integer not null,
    length  integer not null,         -- words that count for the search
    meaning vector(384) not null
);
create index if not exists passage_number on passage (edition, number);

-- One row per word and passage. BM25 needs it, and PostgreSQL has no BM25 of its own.
create table if not exists word (
    lexeme  text     not null,
    passage integer  not null references passage on delete cascade,
    times   smallint not null,
    primary key (lexeme, passage)
);
create index if not exists word_passage on word (passage);

create table if not exists substance (
    id      integer primary key,
    edition text    not null references edition on delete cascade,
    source  char(1) not null check (source in ('A', 'C')),
    un      char(4) not null,
    name    text    not null,
    page    integer not null,
    cells   jsonb   not null
);
create index if not exists substance_un on substance (edition, un);
