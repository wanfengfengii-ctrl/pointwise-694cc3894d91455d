"""SQLite tables backing the paired two-draft continuation workflow."""


def initialize_issuer_paired(db):
    """Tables kept by the issuer (which shares the classroom database with site A)."""
    db.execute('''CREATE TABLE IF NOT EXISTS paired_tickets (
        id TEXT PRIMARY KEY REFERENCES tickets(id),
        request TEXT NOT NULL UNIQUE,
        paper TEXT NOT NULL,
        main_revision TEXT NOT NULL,
        backup_revision TEXT NOT NULL,
        fixed_color TEXT NOT NULL,
        a_plan TEXT NOT NULL,
        main_b_plan TEXT NOT NULL,
        backup_b_plan TEXT NOT NULL,
        identity TEXT NOT NULL,
        printed_revision TEXT,
        second_receipt TEXT
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS paired_loads (
        op TEXT PRIMARY KEY,
        ticket TEXT NOT NULL,
        revision TEXT NOT NULL,
        first_receipt TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('pending', 'installed')),
        identity TEXT NOT NULL,
        UNIQUE(ticket, revision)
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS paired_withdrawals (
        op TEXT PRIMARY KEY,
        ticket TEXT NOT NULL UNIQUE,
        state TEXT NOT NULL CHECK(state IN ('pending', 'withdrawn', 'used')),
        identity TEXT NOT NULL
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS paired_sheets (
        id TEXT PRIMARY KEY,
        ticket TEXT NOT NULL UNIQUE,
        paper TEXT NOT NULL,
        body TEXT NOT NULL
    )''')


def initialize_site_paired(db):
    """Tables kept by the independent B site database."""
    db.execute('''CREATE TABLE IF NOT EXISTS paired_remote_tickets (
        ticket TEXT PRIMARY KEY,
        paper TEXT NOT NULL,
        lesson TEXT NOT NULL,
        main_revision TEXT NOT NULL,
        backup_revision TEXT NOT NULL,
        fixed_color TEXT NOT NULL,
        main_b_plan TEXT NOT NULL,
        backup_b_plan TEXT NOT NULL,
        identity TEXT NOT NULL
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS paired_installs (
        op TEXT PRIMARY KEY,
        ticket TEXT NOT NULL,
        revision TEXT NOT NULL,
        first_receipt TEXT NOT NULL,
        plan TEXT NOT NULL,
        identity TEXT NOT NULL,
        UNIQUE(ticket, revision)
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS paired_revocations (
        op TEXT PRIMARY KEY,
        ticket TEXT NOT NULL UNIQUE,
        identity TEXT NOT NULL
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS paired_trial_results (
        id TEXT PRIMARY KEY,
        ticket TEXT NOT NULL REFERENCES paired_remote_tickets(ticket),
        plan TEXT NOT NULL REFERENCES trial_plans(id),
        revision TEXT NOT NULL REFERENCES revisions(id),
        colors TEXT NOT NULL
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS paired_impressions (
        receipt TEXT PRIMARY KEY,
        op TEXT NOT NULL UNIQUE,
        ticket TEXT NOT NULL,
        station TEXT NOT NULL CHECK(station = 'B'),
        sequence INTEGER NOT NULL CHECK(sequence = 2),
        revision TEXT NOT NULL,
        half TEXT NOT NULL,
        color TEXT NOT NULL,
        lesson TEXT NOT NULL,
        trial TEXT NOT NULL,
        plan TEXT NOT NULL,
        previous TEXT NOT NULL,
        identity TEXT NOT NULL,
        body TEXT NOT NULL,
        UNIQUE(ticket)
    )''')
