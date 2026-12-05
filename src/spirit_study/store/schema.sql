CREATE TABLE IF NOT EXISTS token (
    id INTEGER PRIMARY KEY,
    corpus TEXT NOT NULL,
    text_type TEXT NOT NULL,
    book TEXT NOT NULL,
    chapter INTEGER NOT NULL,
    verse INTEGER NOT NULL,
    word INTEGER NOT NULL,
    ref TEXT NOT NULL,
    ref_alt TEXT,
    surface TEXT NOT NULL,
    normalized TEXT NOT NULL,
    transliteration TEXT,
    gloss TEXT,
    strong_base TEXT NOT NULL,
    strong_disambig TEXT,
    lemma TEXT,
    morphology TEXT,
    corpus_section TEXT NOT NULL,
    source_file TEXT NOT NULL,
    source_line INTEGER NOT NULL,
    occ_key TEXT NOT NULL UNIQUE
);

CREATE INDEX IF NOT EXISTS idx_token_base ON token (strong_base);
CREATE INDEX IF NOT EXISTS idx_token_ref ON token (corpus, book, chapter, verse);
CREATE INDEX IF NOT EXISTS idx_token_section ON token (corpus, corpus_section);

CREATE TABLE IF NOT EXISTS edition_membership (
    token_id INTEGER NOT NULL REFERENCES token (id) ON DELETE CASCADE,
    edition TEXT NOT NULL,
    displacement TEXT,
    PRIMARY KEY (token_id, edition)
);

CREATE INDEX IF NOT EXISTS idx_edition ON edition_membership (edition);

CREATE TABLE IF NOT EXISTS variant_reading (
    id INTEGER PRIMARY KEY,
    corpus TEXT NOT NULL,
    book TEXT NOT NULL,
    chapter INTEGER NOT NULL,
    verse INTEGER NOT NULL,
    word INTEGER NOT NULL,
    strong_base TEXT NOT NULL,
    description TEXT NOT NULL,
    editions TEXT
);
