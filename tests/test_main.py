import asyncio

import pytest

from service import catalog, main


def test_scheduler_survives_unknown_error(monkeypatch):
    calls, sleeps = [], []

    def refresh():
        calls.append(1)
        raise OSError("예상 밖 오류")

    async def sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) == 3:
            raise asyncio.CancelledError

    monkeypatch.setattr(main, "refresh", refresh)
    monkeypatch.setattr(main.asyncio, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(main.scheduler())
    assert sleeps == [0, main.DAY, main.DAY] and len(calls) == 2


def test_api_bootstrap_delays_first_refresh(monkeypatch):
    class EmptyDB:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def execute(self, *_):
            return self

        def fetchone(self):
            return None

    def no_csv(_):
        raise FileNotFoundError

    fetched = []
    monkeypatch.setenv("DATA_GO_KR_KEY", "fake")
    monkeypatch.setattr(catalog.psycopg, "connect", lambda *_, **__: EmptyDB())
    monkeypatch.setattr(catalog, "csv_rows", no_csv)
    monkeypatch.setattr(catalog, "refresh", lambda: fetched.append(1))
    assert catalog.init() is True and fetched == [1]

    delays = []

    async def scheduler(delay=0):
        delays.append(delay)

    async def start():
        async with main.lifespan(main.app):
            await asyncio.sleep(0)

    monkeypatch.setattr(main, "scheduler", scheduler)
    for loaded in (True, False):
        monkeypatch.setattr(main, "init", lambda loaded=loaded: loaded)
        asyncio.run(start())
    assert delays == [main.DAY, 0]
