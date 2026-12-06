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
    ref_org TEXT NOT NULL,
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

CREATE TABLE IF NOT EXISTS edition_reading (
    id INTEGER PRIMARY KEY,
    edition TEXT NOT NULL,
    reading_key TEXT NOT NULL,
    occ_key TEXT,
    source TEXT NOT NULL,
    book TEXT NOT NULL,
    chapter INTEGER NOT NULL,
    verse INTEGER NOT NULL,
    word INTEGER NOT NULL,
    strong_base TEXT NOT NULL,
    present INTEGER NOT NULL,
    position INTEGER,
    displacement TEXT,
    UNIQUE (edition, reading_key)
);

CREATE INDEX IF NOT EXISTS idx_edition_reading_verse
    ON edition_reading (book, chapter, verse);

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

CREATE TABLE IF NOT EXISTS macula_sentence (
    id TEXT PRIMARY KEY,
    corpus TEXT NOT NULL,
    book TEXT NOT NULL,
    chapter INTEGER,
    ordinal INTEGER NOT NULL,
    token_count INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_macula_sentence_order
    ON macula_sentence (corpus, book, ordinal);

CREATE TABLE IF NOT EXISTS macula_clause (
    id TEXT PRIMARY KEY,
    corpus TEXT NOT NULL,
    book TEXT NOT NULL,
    chapter INTEGER,
    ordinal INTEGER NOT NULL,
    token_count INTEGER NOT NULL,
    sentence_id TEXT,
    start_ref TEXT,
    end_ref TEXT
);

CREATE INDEX IF NOT EXISTS idx_macula_clause_order
    ON macula_clause (corpus, book, ordinal);

CREATE TABLE IF NOT EXISTS macula_token (
    xml_id TEXT PRIMARY KEY,
    corpus TEXT NOT NULL,
    book TEXT NOT NULL,
    chapter INTEGER NOT NULL,
    verse INTEGER NOT NULL,
    word INTEGER NOT NULL,
    ref TEXT NOT NULL,
    surface TEXT NOT NULL,
    normalized TEXT NOT NULL,
    clause_id TEXT,
    sentence_id TEXT
);

CREATE INDEX IF NOT EXISTS idx_macula_token_ref
    ON macula_token (corpus, book, chapter, verse);

CREATE INDEX IF NOT EXISTS idx_macula_token_clause
    ON macula_token (clause_id);

CREATE TABLE IF NOT EXISTS token_clause (
    occ_key TEXT PRIMARY KEY,
    clause_id TEXT,
    sentence_id TEXT,
    macula_rowid INTEGER,
    confidence REAL NOT NULL,
    method TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_token_clause_sentence
    ON token_clause (sentence_id);

CREATE TABLE IF NOT EXISTS passage (
    id TEXT PRIMARY KEY,
    corpus TEXT NOT NULL,
    book TEXT NOT NULL,
    start_ref TEXT NOT NULL,
    end_ref TEXT NOT NULL,
    clause_ids TEXT NOT NULL,
    context_source TEXT NOT NULL,
    token_count INTEGER NOT NULL,
    text TEXT NOT NULL,
    first_rowid INTEGER,
    last_rowid INTEGER
);

CREATE TABLE IF NOT EXISTS verse_text (
    translation TEXT NOT NULL,
    book TEXT NOT NULL,
    chapter INTEGER NOT NULL,
    verse INTEGER NOT NULL,
    text TEXT NOT NULL,
    PRIMARY KEY (translation, book, chapter, verse)
);

CREATE INDEX IF NOT EXISTS idx_verse_text_ref
    ON verse_text (translation, book, chapter, verse);

CREATE TABLE IF NOT EXISTS occurrence_passage (
    occ_key TEXT PRIMARY KEY,
    passage_id TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_occurrence_passage
    ON occurrence_passage (passage_id);

CREATE TABLE IF NOT EXISTS source (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    licence TEXT NOT NULL,
    attribution TEXT NOT NULL,
    url TEXT,
    retrieved_at TEXT,
    sha256 TEXT,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS witness (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES source (id),
    siglum TEXT NOT NULL,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    witness_class TEXT,
    date_text TEXT,
    language TEXT NOT NULL,
    coverage_note TEXT,
    notes TEXT
);

CREATE INDEX IF NOT EXISTS idx_witness_source ON witness (source_id);

CREATE TABLE IF NOT EXISTS witness_verse (
    witness_id TEXT NOT NULL REFERENCES witness (id) ON DELETE CASCADE,
    book TEXT NOT NULL,
    chapter INTEGER NOT NULL,
    verse INTEGER NOT NULL,
    status TEXT NOT NULL,
    token_count INTEGER NOT NULL,
    text TEXT,
    PRIMARY KEY (witness_id, book, chapter, verse)
);

CREATE INDEX IF NOT EXISTS idx_witness_verse_ref
    ON witness_verse (book, chapter, verse);
CREATE INDEX IF NOT EXISTS idx_witness_verse_witness
    ON witness_verse (witness_id, book, chapter);

CREATE TABLE IF NOT EXISTS witness_token (
    id INTEGER PRIMARY KEY,
    witness_id TEXT NOT NULL REFERENCES witness (id) ON DELETE CASCADE,
    book TEXT NOT NULL,
    chapter INTEGER NOT NULL,
    verse INTEGER NOT NULL,
    word INTEGER NOT NULL,
    surface TEXT NOT NULL,
    normalized TEXT NOT NULL,
    supplied INTEGER NOT NULL DEFAULT 0,
    damaged INTEGER NOT NULL DEFAULT 0,
    focus_lexeme INTEGER NOT NULL DEFAULT 0,
    UNIQUE (witness_id, book, chapter, verse, word)
);

CREATE INDEX IF NOT EXISTS idx_witness_token_ref
    ON witness_token (witness_id, book, chapter, verse);

CREATE TABLE IF NOT EXISTS witness_alignment (
    id INTEGER PRIMARY KEY,
    witness_id TEXT NOT NULL REFERENCES witness (id) ON DELETE CASCADE,
    base_occ_key TEXT NOT NULL,
    witness_token_id INTEGER REFERENCES witness_token (id) ON DELETE SET NULL,
    confidence REAL NOT NULL,
    method TEXT NOT NULL,
    reading TEXT NOT NULL,
    notes TEXT,
    UNIQUE (witness_id, base_occ_key)
);

CREATE INDEX IF NOT EXISTS idx_witness_alignment_method
    ON witness_alignment (method, reading);
CREATE INDEX IF NOT EXISTS idx_witness_alignment_base
    ON witness_alignment (base_occ_key);

CREATE TABLE IF NOT EXISTS witness_coverage (
    witness_id TEXT NOT NULL REFERENCES witness (id) ON DELETE CASCADE,
    book TEXT NOT NULL,
    chapter INTEGER NOT NULL,
    verses_present INTEGER NOT NULL,
    verses_lacunose INTEGER NOT NULL,
    verses_absent INTEGER NOT NULL,
    verses_total INTEGER NOT NULL,
    PRIMARY KEY (witness_id, book, chapter)
);

CREATE INDEX IF NOT EXISTS idx_witness_coverage_book
    ON witness_coverage (book, chapter);

CREATE TABLE IF NOT EXISTS variant_verse (
    book TEXT NOT NULL,
    chapter INTEGER NOT NULL,
    verse_start INTEGER NOT NULL,
    verse_end INTEGER NOT NULL,
    category TEXT NOT NULL,
    reason TEXT NOT NULL,
    PRIMARY KEY (book, chapter, verse_start, verse_end, category)
);

CREATE TABLE IF NOT EXISTS versification (
    scheme TEXT NOT NULL,
    book TEXT NOT NULL,
    chapter INTEGER NOT NULL,
    verse INTEGER NOT NULL,
    org_book TEXT NOT NULL,
    org_chapter INTEGER NOT NULL,
    org_verse INTEGER NOT NULL,
    kind TEXT NOT NULL,
    PRIMARY KEY (scheme, book, chapter, verse)
);

CREATE INDEX IF NOT EXISTS idx_versification_org
    ON versification (scheme, org_book, org_chapter, org_verse);
