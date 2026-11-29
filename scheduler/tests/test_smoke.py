from app import __version__
from app.__main__ import main


def test_version():
    assert __version__ == "0.1.0"


def test_main_runs(capsys):
    main()
    assert "scheduler" in capsys.readouterr().out
