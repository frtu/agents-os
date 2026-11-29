from {{PACKAGE}} import __version__
{{#API}}
from {{PACKAGE}} import __main__ as entry
{{/API}}
{{^API}}
from {{PACKAGE}}.__main__ import main
{{/API}}


def test_version():
    assert __version__ == "0.1.0"
{{^API}}


def test_main_runs(capsys):
    main()
    assert "{{PROJECT_NAME}}" in capsys.readouterr().out
{{/API}}
{{#API}}


def test_main_prints_docs_urls_and_serves(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(entry.uvicorn, "run", lambda app, **kw: calls.append((app, kw)))
    monkeypatch.setenv("APP_HOST", "0.0.0.0")
    monkeypatch.setenv("APP_PORT", "8123")
    entry.main()
    out = capsys.readouterr().out
    assert "Swagger UI : http://localhost:8123/api" in out
    assert calls == [("{{PACKAGE}}.api:app", {"host": "0.0.0.0", "port": 8123, "log_level": "info"})]
{{/API}}
