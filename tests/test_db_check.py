import sys
import types

import pytest

from app import config


@pytest.fixture(autouse=True)
def db(monkeypatch):
    """app.db needs httpx; where it is not installed use a stand-in module for these tests only."""
    try:
        import httpx  # noqa: F401
    except ImportError:
        stub = types.ModuleType("httpx")

        class HTTPError(Exception):
            pass

        class ConnectError(HTTPError):
            pass
        stub.HTTPError, stub.ConnectError, stub.Client = HTTPError, ConnectError, object
        monkeypatch.setitem(sys.modules, "httpx", stub)
    sys.modules.pop("app.db", None)
    import app.db as module
    yield module
    sys.modules.pop("app.db", None)


class Resp:
    def __init__(self, code, text=""):
        self.status_code, self.text = code, text


def setup(monkeypatch, url="https://abc.supabase.co", key="k"):
    monkeypatch.setattr(config, "SUPABASE_URL", url)
    monkeypatch.setattr(config, "SUPABASE_SERVICE_KEY", key)


def fake_client(responses):
    class C:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get(self, url, **k):
            r = responses["table" if "/rest/v1/" in url else "bucket"]
            if isinstance(r, Exception):
                raise r
            return r
    return C


def test_not_configured(monkeypatch, db):
    setup(monkeypatch, "", "")
    out = db.check()
    assert not out["enabled"] and "not both set" in out["problem"]


def test_bad_url(monkeypatch, db):
    setup(monkeypatch, "https://supabase.com/dashboard/project/abc")
    assert "looks wrong" in db.check()["problem"]


def test_all_good(monkeypatch, db):
    setup(monkeypatch)
    monkeypatch.setattr(db.httpx, "Client", fake_client({"table": Resp(200), "bucket": Resp(200)}))
    out = db.check()
    assert out["ok"] and out["table"] and out["bucket"] and out["problem"] is None


def test_wrong_key(monkeypatch, db):
    setup(monkeypatch)
    monkeypatch.setattr(db.httpx, "Client", fake_client({"table": Resp(401), "bucket": Resp(200)}))
    out = db.check()
    assert not out["ok"] and "service_role" in out["problem"]


def test_missing_table(monkeypatch, db):
    setup(monkeypatch)
    monkeypatch.setattr(db.httpx, "Client", fake_client({"table": Resp(404, "PGRST205"), "bucket": Resp(200)}))
    assert "schema.sql" in db.check()["problem"]


def test_missing_bucket(monkeypatch, db):
    setup(monkeypatch)
    monkeypatch.setattr(db.httpx, "Client", fake_client({"table": Resp(200), "bucket": Resp(404)}))
    out = db.check()
    assert not out["ok"] and "bucket" in out["problem"]


def test_unreachable(monkeypatch, db):
    setup(monkeypatch)
    monkeypatch.setattr(db.httpx, "Client", fake_client({"table": db.httpx.ConnectError("boom"), "bucket": Resp(200)}))
    assert "Could not reach" in db.check()["problem"]
