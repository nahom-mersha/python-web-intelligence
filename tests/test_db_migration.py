import json
import sqlite3
from web_intelligence.db_migration import migrate_json
from web_intelligence.database import connect

def fixture(tmp_path):
    p = tmp_path / 'state.json'
    p.write_text(json.dumps({'schema_version':2,'articles':{'spiegel':[{'source':'spiegel','url':'https://example.com/a#x','title':' A  title ','first_seen_at':'2024-01-01','last_seen_at':'2024-01-02'}, {'url':'bad'}]},'latest_snapshot':{'spiegel':['https://example.com/a']},'legacy_headlines':{'yahoo':['Old']},'rate_limits':{'yahoo':'2025-01-01T00:00:00+00:00'}}), encoding='utf-8')
    return p

def test_migration_preserves_data_and_quality(tmp_path):
    out = migrate_json(fixture(tmp_path), tmp_path/'db.sqlite')
    with connect(out) as db:
        assert db.execute('select count(*) from articles').fetchone()[0] == 1
        assert db.execute('select title from articles').fetchone()[0] == 'A title'
        assert db.execute('select count(*) from legacy_headlines').fetchone()[0] == 1
        assert db.execute('select count(*) from latest_snapshots').fetchone()[0] == 1
        assert db.execute('select count(*) from rate_limits').fetchone()[0] == 1
        assert db.execute("select count(*) from data_quality_issues where issue_type='malformed_record'").fetchone()[0] == 1

def test_migration_is_repeatable(tmp_path):
    src = fixture(tmp_path); dest = tmp_path/'db.sqlite'
    migrate_json(src, dest); migrate_json(src, dest)
    with connect(dest) as db: assert db.execute('select count(*) from articles').fetchone()[0] == 1

def test_existing_database_survives_failed_migration(tmp_path):
    dest = tmp_path/'db.sqlite'
    with connect(dest) as db:
        from web_intelligence.database import initialize
        initialize(db); db.execute("insert into migration_runs(source_path,started_at,status) values('x','y','success')"); db.commit()
    bad = tmp_path/'bad.json'; bad.write_text('{}', encoding='utf-8')
    try: migrate_json(bad, dest)
    except ValueError: pass
    with connect(dest) as db: assert db.execute('select count(*) from migration_runs').fetchone()[0] == 1
