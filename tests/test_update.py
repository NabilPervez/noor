"""Settings > Get latest update (/api/update), with git and npm faked."""
from fastapi.testclient import TestClient

import api.main as m


def fake(heads, files="", log=""):
    calls = []

    def run(*cmd, timeout=300):
        calls.append(cmd)
        if cmd[:2] == ("git", "rev-parse"):
            return heads.pop(0)
        if cmd[:2] == ("git", "diff"):
            return files
        if cmd[:2] == ("git", "log"):
            return log
        return ""
    return run, calls


def test_already_latest(monkeypatch):
    run, calls = fake(["a", "a"])
    monkeypatch.setattr(m, "_run", run)
    r = TestClient(m.app).post("/api/update").json()
    assert r == {"updated": False, "commits": [], "rebuilt": False, "restart_needed": False}
    assert not any(c[0] == "npm" for c in calls)


def test_web_change_rebuilds(monkeypatch):
    run, calls = fake(["a", "b"], "web/src/App.jsx", "New look")
    monkeypatch.setattr(m, "_run", run)
    r = TestClient(m.app).post("/api/update").json()
    assert r["updated"] and r["rebuilt"] and not r["restart_needed"] and r["commits"] == ["New look"]
    assert ("npm", "--prefix", "web", "run", "build") in calls


def test_python_change_needs_restart(monkeypatch):
    run, _ = fake(["a", "b"], "rag/answer.py", "Fix")
    monkeypatch.setattr(m, "_run", run)
    r = TestClient(m.app).post("/api/update").json()
    assert r["restart_needed"] and not r["rebuilt"]
