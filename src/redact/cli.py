import argparse


def build_parser() -> argparse.ArgumentParser:
    return argparse.ArgumentParser(prog="redact", description="Redact text across PDFs.")


def main(argv: list[str] | None = None) -> int:
    build_parser().parse_args(argv)
    return 0
