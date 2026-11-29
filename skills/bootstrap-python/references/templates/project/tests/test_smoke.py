from {{PACKAGE}} import __version__
from {{PACKAGE}}.__main__ import main


def test_version():
    assert __version__ == "0.1.0"


def test_main_runs(capsys):
    main()
    assert "{{PROJECT_NAME}}" in capsys.readouterr().out
