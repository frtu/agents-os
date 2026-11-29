"""Entry point: `uv run scheduler` or `python -m app`."""

from app import __version__


def main() -> None:
    print(f"scheduler {__version__}")


if __name__ == "__main__":
    main()
