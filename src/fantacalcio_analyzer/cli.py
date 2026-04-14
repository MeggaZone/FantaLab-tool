from __future__ import annotations

import argparse

from .analyzer import DISPLAY_METRICS, format_table, load_stats, sort_summaries, summarize_players


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Analizza statistiche calcistiche per preparare l'asta del fantacalcio."
    )
    parser.add_argument(
        "csv_path",
        help="Percorso al file CSV con le statistiche dei giocatori.",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=10,
        help="Numero di giocatori da mostrare in classifica.",
    )
    parser.add_argument(
        "--min-minutes",
        type=int,
        default=900,
        help="Minuti minimi complessivi richiesti per includere un giocatore.",
    )
    parser.add_argument(
        "--role",
        type=str,
        default="",
        help="Filtra per ruolo (POR, DIF, CEN, ATT).",
    )
    parser.add_argument(
        "--metric",
        type=str,
        default="overall_rating",
        choices=DISPLAY_METRICS,
        help="Statistica principale usata per ordinare la classifica.",
    )
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    data = load_stats(args.csv_path)
    summaries = summarize_players(data, min_minutes=args.min_minutes)
    if args.role:
        requested_role = args.role.upper()
        summaries = [summary for summary in summaries if summary.role.upper() == requested_role]

    summaries = sort_summaries(summaries, args.metric)
    print(format_table(summaries, metric=args.metric, limit=args.top))


if __name__ == "__main__":
    main()
