"""Test du nettoyage des 21 jours (scout/db.py) : une offre restaurée à la main avec
« Restore to Active » ne doit pas être de nouveau écartée au lancement suivant (ticket #36).
Base SQLite temporaire, aucun appel réseau, le bot n'est pas lancé.
Lancer : python -m unittest discover -s tests"""

import os
import tempfile
import unittest
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

import scout.db as db
from scout.models import JobListingORM, JobStatus


class RestoreListingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp.name, "scout.db")
        db._ENGINE = None  # get_engine garde un moteur en cache : on repart sur la base temporaire

    def tearDown(self):
        if db._ENGINE is not None:
            db._ENGINE.dispose()
        db._ENGINE = None
        self.tmp.cleanup()

    def _add_old_listing(self, fingerprint: str, status: str, age_days: int = 30) -> None:
        engine = db.get_engine(self.db_path)
        with Session(engine) as session:
            session.add(JobListingORM(
                fingerprint=fingerprint, title="PM", company="ACME", location="Paris",
                url="https://example.com", source="test", status=status,
                date_found=db._utc_now() - timedelta(days=age_days),
            ))
            session.commit()

    def _status(self, fingerprint: str) -> str:
        with Session(db.get_engine(self.db_path)) as session:
            return session.scalar(
                select(JobListingORM.status).where(JobListingORM.fingerprint == fingerprint)
            )

    def test_restored_old_listing_stays_active(self):
        self._add_old_listing("restored", JobStatus.IGNORED)
        db.update_status("restored", JobStatus.NEW, self.db_path)  # « Restore to Active »
        self.assertEqual(db.expire_old_listings(days=21, db_path=self.db_path), 0)
        self.assertEqual(self._status("restored"), JobStatus.NEW)

    def test_untouched_old_listing_is_still_ignored(self):
        self._add_old_listing("untouched", JobStatus.NEW)
        self.assertEqual(db.expire_old_listings(days=21, db_path=self.db_path), 1)
        self.assertEqual(self._status("untouched"), JobStatus.IGNORED)

    def test_recent_listing_is_kept(self):
        self._add_old_listing("recent", JobStatus.NEW, age_days=2)
        self.assertEqual(db.expire_old_listings(days=21, db_path=self.db_path), 0)
        self.assertEqual(self._status("recent"), JobStatus.NEW)


if __name__ == "__main__":
    unittest.main()
