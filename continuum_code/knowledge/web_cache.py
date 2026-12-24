"""One research run asks for few pages, slowly, and never twice in a week.

Replies are kept in the local database of this profile. A site that says it is
busy is left alone until the time it asked for, also in later runs.
"""

import hashlib
import sqlite3
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

from continuum_code.knowledge import web
from continuum_code.security import network

SEARCH, PAGE = 86400, 7 * 86400
WORKERS, KEEP = 4, 40_000_000
# Seconds between requests. arXiv asks for three. The others are a courtesy.
SLOWER = {"export.arxiv.org": 3.0, "api.marginalia.nu": 1.5}
PACE = 0.25


def ensure_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS research_cache(
        key TEXT PRIMARY KEY, scope TEXT NOT NULL, saved REAL NOT NULL,
        kind TEXT NOT NULL, body TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS research_pauses(
        host TEXT PRIMARY KEY, until REAL NOT NULL)""")


class Requests:
    """Fetch for one run, with a total limit, a pace for each site and a cache."""

    def __init__(self, store, limit):
        self.scope, self.limit = store.profile, limit
        self.sent = self.saved = 0
        self.stopped = False
        self.lock = threading.Lock()
        self.hosts = defaultdict(threading.Lock)
        self.last, self.down = {}, set()
        # Workers cannot share the connection of the session.
        path = store.db.execute("PRAGMA database_list").fetchone()[2]
        self.db = sqlite3.connect(path, timeout=5, check_same_thread=False)
        self.db.execute("PRAGMA secure_delete=ON").fetchall()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.stopped = True
        with self.lock:
            size, cut = 0, None
            rows = self.db.execute(
                "SELECT rowid,saved,length(body) FROM research_cache ORDER BY saved DESC"
            )
            for _, saved, length in rows.fetchall():
                size += length
                if size > KEEP:
                    cut = saved
                    break
            with self.db:
                self.db.execute(
                    "DELETE FROM research_cache WHERE saved<? OR saved<=?",
                    (time.time() - PAGE, cut if cut is not None else -1),
                )
                self.db.execute(
                    "DELETE FROM research_pauses WHERE until<?", (time.time(),)
                )
            self.db.close()

    def _key(self, url, body):
        # Another profile cannot learn from the cache what this one searched.
        text = "\0".join((self.scope, url, body or ""))
        return hashlib.sha256(text.encode()).hexdigest()

    def get(self, url, *, ttl=SEARCH, keep=True, body=None, **options):
        """Return (content type, text) from the cache or from the site."""
        key, host = self._key(url, body), urlsplit(url).hostname or ""
        if network.active():
            raise network.OfflineError(network.OFF + "Nothing was sent.")
        # One request at a time for each site.
        with self.hosts[host]:
            with self.lock:
                row = self.db.execute(
                    "SELECT kind,body FROM research_cache WHERE key=? AND saved>?",
                    (key, time.time() - ttl),
                ).fetchone()
                if row and keep:
                    self.saved += 1
                    return row
                pause = self.db.execute(
                    "SELECT until FROM research_pauses WHERE host=? AND until>?",
                    (host, time.time()),
                ).fetchone()
                if pause:
                    wait = max(1, round((pause[0] - time.time()) / 60))
                    raise web.WebError(f"{host} asked to wait about {wait} min.")
                if host in self.down:
                    raise web.WebError(f"{host} did not answer in time.")
                if self.stopped or self.sent >= self.limit:
                    raise web.WebError(
                        f"The limit of {self.limit} requests was reached."
                    )
                self.sent += 1
            wait = self.last.get(host, 0) + SLOWER.get(host, PACE) - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            try:
                # A search that is slow today should not hold everything else.
                seconds = 8 if ttl == SEARCH else web.SECONDS
                result = web.fetch(url, body=body, seconds=seconds, **options)
            except web.WebError as exc:
                if exc.status in (429, 503):
                    self.pause(host, exc.wait)
                if exc.down:
                    # Slow or away. Do not wait for it again in this run.
                    self.down.add(host)
                raise
            finally:
                self.last[host] = time.monotonic()
        if keep:
            with self.lock, self.db:
                self.db.execute(
                    "INSERT OR REPLACE INTO research_cache VALUES(?,?,?,?,?)",
                    (key, self.scope, time.time(), *result),
                )
        return result

    def pause(self, host, seconds):
        """Remember that a site is busy, for this run and the next ones."""
        with self.lock, self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO research_pauses VALUES(?,?)",
                (host, time.time() + max(10, min(86400, seconds))),
            )

    def map(self, jobs):
        """Run small jobs together. Return each result or its WebError, in order."""

        def safe(job):
            try:
                return job()
            except web.WebError as exc:
                return exc
            except (ValueError, KeyError, TypeError, IndexError, AttributeError):
                return web.WebError("A service sent an unexpected answer.")

        pool = ThreadPoolExecutor(WORKERS)
        try:
            return list(pool.map(safe, jobs))
        except BaseException:
            self.stopped = True
            raise
        finally:
            # Open connections end by themselves within their own time limit.
            pool.shutdown(wait=not self.stopped, cancel_futures=True)


def usage(store):
    return store.db.execute(
        "SELECT count(*),coalesce(sum(length(body)),0) FROM research_cache WHERE scope=?",
        (store.profile,),
    ).fetchone()


def clear(store):
    with store.db as db:
        db.execute("DELETE FROM research_cache WHERE scope=?", (store.profile,))
