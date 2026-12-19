import sqlite3
import unittest
from pathlib import Path


class BrandMigrationTest(unittest.TestCase):
    def test_existing_content_is_renamed_without_replacing_custom_text(self):
        sql = (Path(__file__).resolve().parents[1] / "sql" / "006_rename_gcc_find_goods.sql").read_text(
            encoding="utf-8"
        )
        with sqlite3.connect(":memory:") as db:
            db.executescript(
                """
                CREATE TABLE platform_settings (key TEXT, value TEXT, updated_at TEXT);
                CREATE TABLE static_pages (slug TEXT, content_en TEXT, content_ar TEXT, updated_at TEXT);
                CREATE TABLE notifications (type TEXT, title_en TEXT, title_ar TEXT);
                INSERT INTO platform_settings VALUES
                    ('site_name', 'BAHRAIN DEALS', 'old'),
                    ('site_name_ar', 'صفقات البحرين', 'old'),
                    ('seo_title_en', 'BAHRAIN DEALS - Custom title', 'old'),
                    ('seo_title_ar', 'عنوان مخصص', 'old'),
                    ('other', 'BAHRAIN DEALS', 'old');
                INSERT INTO static_pages VALUES
                    ('about', 'About BAHRAIN DEALS - custom', 'عن صفقات البحرين', 'old'),
                    ('contact', 'BAHRAIN DEALS', 'صفقات البحرين', 'old');
                INSERT INTO notifications VALUES
                    ('welcome', 'Welcome to BAHRAIN DEALS', 'مرحباً في صفقات البحرين'),
                    ('other', 'BAHRAIN DEALS', 'صفقات البحرين');
                """
            )
            db.executescript(sql)
            db.executescript(sql)
            settings = dict(db.execute("SELECT key, value FROM platform_settings"))
            self.assertEqual(settings["site_name"], "GCC FIND GOODS")
            self.assertEqual(settings["site_name_ar"], "جي سي سي فايند جودز")
            self.assertEqual(settings["seo_title_en"], "GCC FIND GOODS - Custom title")
            self.assertEqual(settings["seo_title_ar"], "عنوان مخصص")
            self.assertEqual(settings["other"], "BAHRAIN DEALS")
            pages = dict(db.execute("SELECT slug, content_en FROM static_pages"))
            self.assertEqual(pages["about"], "About GCC FIND GOODS - custom")
            self.assertEqual(pages["contact"], "BAHRAIN DEALS")
            titles = dict(db.execute("SELECT type, title_en FROM notifications"))
            self.assertEqual(titles["welcome"], "Welcome to GCC FIND GOODS")
            self.assertEqual(titles["other"], "BAHRAIN DEALS")


if __name__ == "__main__":
    unittest.main()
