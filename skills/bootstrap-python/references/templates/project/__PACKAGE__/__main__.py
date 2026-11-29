"""Entry point: `uv run {{PROJECT_NAME}}` or `python -m {{PACKAGE}}`."""

from {{PACKAGE}} import __version__


def main() -> None:
    print(f"{{PROJECT_NAME}} {__version__}")


if __name__ == "__main__":
    main()
