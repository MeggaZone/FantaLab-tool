from __future__ import annotations

import sys
from pathlib import Path

from src.fantacalcio_analyzer.cli import main as cli_main
from src.fantacalcio_analyzer.gui import run_app


def main() -> None:
    # Usa il percorso assoluto dello script per trovare la cartella data
    script_dir = Path(__file__).parent
    default_csv = script_dir / "data" / "SerieA_2025-2026.xlsx"
    if len(sys.argv) > 1:
        cli_main()
        return
    run_app(default_csv=default_csv)


if __name__ == "__main__":
    main()
