import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from web_intelligence.database import connect, initialize
from web_intelligence.export import export_all

class ExportTests(unittest.TestCase):
    def test_exports_headers_unicode_and_joins(self):
        with TemporaryDirectory() as d:
            dbpath=Path(d)/'db.sqlite'; out=Path(d)/'nested'/'exports'
            with connect(dbpath) as db:
                initialize(db); db.execute("INSERT INTO articles(source,url,title,first_seen_at,last_seen_at) VALUES('s','u','Ärtikel','2024','2024')"); aid=db.execute('SELECT last_insert_rowid()').fetchone()[0]
                db.execute("INSERT INTO article_classifications VALUES(?,?,?,?)",(aid,'Robotics','["Roboter"]','now')); db.commit()
            result=export_all(dbpath,out); self.assertTrue(out.exists()); self.assertEqual(result['articles'][1],1)
            with (out/'articles.csv').open(encoding='utf-8',newline='') as h:
                rows=list(csv.reader(h)); self.assertEqual(rows[0],['article_id','source','title','url','first_seen_at','last_seen_at']); self.assertEqual(rows[1][2],'Ärtikel')
            with (out/'classifications.csv').open(encoding='utf-8',newline='') as h: self.assertEqual(list(csv.reader(h))[1][1],'Ärtikel')
    def test_empty_tables_export_headers(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'db'; out=Path(d)/'out'
            with connect(p) as db: initialize(db)
            result=export_all(p,out); self.assertEqual({v[1] for v in result.values()},{0}); self.assertEqual(len(list(out.iterdir())),4)
