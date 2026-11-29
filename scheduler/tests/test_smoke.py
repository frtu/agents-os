from app import __version__
from app import __main__ as entry


def test_version():
    assert __version__ == "0.1.0"


def test_main_prints_docs_urls_and_serves(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(entry.uvicorn, "run", lambda app, **kw: calls.append((app, kw)))
    monkeypatch.setenv("APP_HOST", "0.0.0.0")
    monkeypatch.setenv("APP_PORT", "8123")
    entry.main()
    out = capsys.readouterr().out
    assert "Swagger UI : http://localhost:8123/api" in out
    assert calls == [("app.api:app", {"host": "0.0.0.0", "port": 8123, "log_level": "info"})]
