from __future__ import annotations

import csv
import math
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path
from statistics import mean
from typing import Callable, Iterable

import pandas as pd

from .models import AnalysisCandidate, PlayerSeasonStats, PlayerSummary

MINUTES_PER_MATCH = 90

STAT_LABELS = {
    "overall_rating": "Valutazione Generale",
    "bargain_index": "Indice Affare",
    "fantasy_score": "Score Fantacalcio",
    "goals_per_90": "Goal / 90",
    "assists_per_90": "Assist / 90",
    "goal_contributions_per_90": "Bonus Totali / 90",
    "shots_per_90": "Tiri / 90",
    "shots_on_target_per_90": "Tiri in Porta / 90",
    "key_passes_per_90": "Passaggi Chiave / 90",
    "xg_per_90": "xG / 90",
    "xa_per_90": "xA / 90",
    "clean_sheets_per_90": "Clean Sheet / 90",
    "availability_index": "Indice Disponibilita'",
    "disciplinary_penalty_per_90": "Malus Disciplinare / 90",
    "crosses_per_90": "Cross / 90",
    "fouls_drawn_per_90": "Falli Subiti / 90",
    "penalties_won_per_90": "Rigori Procurati / 90",
    "interceptions_per_90": "Intercetti / 90",
    "tackles_won_per_90": "Contrasti Vinti / 90",
}

ROLE_WEIGHTS = {
    "ATT": {
        "goals_per_90": 0.24,
        "assists_per_90": 0.12,
        "shots_on_target_per_90": 0.16,
        "xg_per_90": 0.16,
        "xa_per_90": 0.06,
        "key_passes_per_90": 0.08,
        "availability_index": 0.10,
        "goal_contributions_per_90": 0.08,
        "fouls_drawn_per_90": 0.06,
    },
    "CEN": {
        "goals_per_90": 0.12,
        "assists_per_90": 0.18,
        "shots_on_target_per_90": 0.10,
        "xg_per_90": 0.09,
        "xa_per_90": 0.14,
        "key_passes_per_90": 0.17,
        "availability_index": 0.10,
        "goal_contributions_per_90": 0.06,
        "clean_sheets_per_90": 0.04,
        "crosses_per_90": 0.07,
        "fouls_drawn_per_90": 0.04,
    },
    "DIF": {
        "goals_per_90": 0.08,
        "assists_per_90": 0.14,
        "shots_on_target_per_90": 0.06,
        "xg_per_90": 0.06,
        "xa_per_90": 0.08,
        "key_passes_per_90": 0.12,
        "availability_index": 0.18,
        "goal_contributions_per_90": 0.04,
        "clean_sheets_per_90": 0.24,
        "interceptions_per_90": 0.10,
        "tackles_won_per_90": 0.08,
    },
    "POR": {
        "clean_sheets_per_90": 0.40,
        "availability_index": 0.20,
        "key_passes_per_90": 0.10,
        "interceptions_per_90": 0.15,
        "tackles_won_per_90": 0.10,
        "disciplinary_penalty_per_90": -0.05,  # Malus disciplinare
    },
}

DISPLAY_METRICS = [
    "overall_rating",
    "bargain_index",
    "fantasy_score",
    "goals_per_90",
    "assists_per_90",
    "goal_contributions_per_90",
    "shots_per_90",
    "shots_on_target_per_90",
    "key_passes_per_90",
    "xg_per_90",
    "xa_per_90",
    "clean_sheets_per_90",
    "availability_index",
    "crosses_per_90",
    "fouls_drawn_per_90",
    "interceptions_per_90",
    "tackles_won_per_90",
]


def _safe_per_90(value: float, minutes_played: int) -> float:
    if minutes_played <= 0:
        return 0.0
    return value * MINUTES_PER_MATCH / minutes_played


def load_stats(paths: str | Path | list[str | Path]) -> list[PlayerSeasonStats]:
    if isinstance(paths, (str, Path)):
        paths = [paths]
    all_records = []
    for path in paths:
        source_path = Path(path)
        suffix = source_path.suffix.lower()
        if suffix == ".csv":
            all_records.extend(_load_stats_from_csv(source_path))
        elif suffix in {".xlsx", ".xlsm", ".xls"}:
            all_records.extend(_load_stats_from_excel(source_path))
        else:
            raise ValueError(f"Formato file non supportato: {source_path.suffix}")
    return all_records


def _load_stats_from_csv(csv_path: str | Path) -> list[PlayerSeasonStats]:
    records: list[PlayerSeasonStats] = []
    with Path(csv_path).open("r", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        for row in reader:
            records.append(
                PlayerSeasonStats(
                    player_name=row["player_name"].strip(),
                    team=row["team"].strip(),
                    role=row["role"].strip(),
                    season=row["season"].strip(),
                    matches=int(row["matches"]),
                    minutes_played=int(row["minutes_played"]),
                    goals=int(row["goals"]),
                    assists=int(row["assists"]),
                    shots=int(row["shots"]),
                    shots_on_target=int(row["shots_on_target"]),
                    key_passes=int(row["key_passes"]),
                    expected_goals=float(row["expected_goals"]),
                    expected_assists=float(row["expected_assists"]),
                    yellow_cards=int(row["yellow_cards"]),
                    red_cards=int(row["red_cards"]),
                    clean_sheets=int(row["clean_sheets"]),
                    fouls_committed=int(row.get("fouls_committed", 0)),
                    fouls_drawn=int(row.get("fouls_drawn", 0)),
                    crosses=int(row.get("crosses", 0)),
                    penalties_won=int(row.get("penalties_won", 0)),
                    penalties_conceded=int(row.get("penalties_conceded", 0)),
                    own_goals=int(row.get("own_goals", 0)),
                    interceptions=int(row.get("interceptions", 0)),
                    tackles_won=int(row.get("tackles_won", 0)),
                )
            )
    return records


def _load_stats_from_excel(excel_path: str | Path) -> list[PlayerSeasonStats]:
    workbook = pd.ExcelFile(excel_path)
    
    stats_sheet = _find_sheet(workbook.sheet_names, ["stats", "general"])
    if not stats_sheet:
        raise ValueError("Nel file Excel non trovo un foglio simile a 'Stats general'.")

    general = pd.read_excel(workbook, sheet_name=stats_sheet, header=2)
    general = _clean_fbref_sheet(general)
    general["role"] = general["Pos"].map(_map_fbref_position)

    shooting_sheet = _find_sheet(workbook.sheet_names, ["shoot"])
    shooting = pd.DataFrame()
    if shooting_sheet:
        shooting = pd.read_excel(workbook, sheet_name=shooting_sheet, header=2)
        shooting = _clean_fbref_sheet(shooting)

    misc_sheet = _find_sheet(workbook.sheet_names, ["misc"])
    misc = pd.DataFrame()
    if misc_sheet:
        misc = pd.read_excel(workbook, sheet_name=misc_sheet, header=2)
        misc = _clean_fbref_sheet(misc)

    merge_keys = ["Player", "Squad", "Pos"]
    merged = general.copy()
    if not shooting.empty:
        shooting_columns = [column for column in ["Sh", "SoT"] if column in shooting.columns]
        merged = merged.merge(shooting[merge_keys + shooting_columns], on=merge_keys, how="left")
    if not misc.empty:
        misc_columns = [column for column in ["Crs", "Fld", "Fls", "PKwon", "PKcon", "OG", "Int", "TklW"] if column in misc.columns]
        merged = merged.merge(misc[merge_keys + misc_columns], on=merge_keys, how="left")

    season = _extract_season_from_filename(excel_path)
    records: list[PlayerSeasonStats] = []
    for row in merged.to_dict(orient="records"):
        player_name = _clean_text(row.get("Player"))
        team = _clean_text(row.get("Squad"))
        role = _clean_text(row.get("role"))
        if not player_name or not team or not role:
            continue

        records.append(
            PlayerSeasonStats(
                player_name=player_name,
                team=team,
                role=role,
                season=season,
                matches=_to_int(row.get("MP")),
                minutes_played=_to_int(row.get("Min")),
                goals=_to_int(row.get("Gls")),
                assists=_to_int(row.get("Ast")),
                shots=_to_int(row.get("Sh")),
                shots_on_target=_to_int(row.get("SoT")),
                key_passes=_estimate_key_passes(row),
                expected_goals=_to_float(row.get("xG")),
                expected_assists=_to_float(row.get("xAG")),
                yellow_cards=_to_int(row.get("CrdY")),
                red_cards=_to_int(row.get("CrdR")),
                clean_sheets=_to_int(row.get("CS")),
                fouls_committed=_to_int(row.get("Fls")),
                fouls_drawn=_to_int(row.get("Fld")),
                crosses=_to_int(row.get("Crs")),
                penalties_won=_to_int(row.get("PKwon")),
                penalties_conceded=_to_int(row.get("PKcon")),
                own_goals=_to_int(row.get("OG")),
                interceptions=_to_int(row.get("Int")),
                tackles_won=_to_int(row.get("TklW")),
            )
        )
    
    return records


def _clean_fbref_sheet(dataframe: pd.DataFrame) -> pd.DataFrame:
    cleaned = dataframe.loc[dataframe["Player"].notna()].copy()
    cleaned = cleaned.loc[cleaned["Player"].astype(str).str.strip().ne("Player")]
    cleaned = cleaned.loc[cleaned["Squad"].astype(str).str.strip().ne("Squad")]
    return cleaned


def summarize_players(
    seasons: Iterable[PlayerSeasonStats],
    min_minutes: int = 0,
    seasons_filter: set[str] | None = None,
) -> list[PlayerSummary]:
    if seasons_filter:
        seasons = [s for s in seasons if s.season in seasons_filter]
    grouped: dict[str, list[PlayerSeasonStats]] = defaultdict(list)
    for season in seasons:
        grouped[season.player_name].append(season)

    summaries: list[PlayerSummary] = []
    for player_name, entries in grouped.items():
        teams_by_season = defaultdict(set)
        for entry in entries:
            teams_by_season[entry.season].add(entry.team)
        teams_by_season = {season: " / ".join(sorted(teams)) for season, teams in teams_by_season.items()}
        
        teams = sorted({entry.team for entry in entries})
        fbref_roles = [normalize_role(entry.role) for entry in entries]
        fbref_role = max(set(fbref_roles), key=fbref_roles.count)
        team = " / ".join(teams)
        role = fbref_role
        total_matches = sum(entry.matches for entry in entries)
        total_minutes = sum(entry.minutes_played for entry in entries)
        if total_minutes < min_minutes:
            continue

        total_goals = sum(entry.goals for entry in entries)
        total_assists = sum(entry.assists for entry in entries)
        total_shots = sum(entry.shots for entry in entries)
        total_shots_on_target = sum(entry.shots_on_target for entry in entries)
        total_key_passes = sum(entry.key_passes for entry in entries)
        total_xg = sum(entry.expected_goals for entry in entries)
        total_xa = sum(entry.expected_assists for entry in entries)
        total_yellow = sum(entry.yellow_cards for entry in entries)
        total_red = sum(entry.red_cards for entry in entries)
        total_clean_sheets = sum(entry.clean_sheets for entry in entries)
        total_fouls_committed = sum(entry.fouls_committed for entry in entries)
        total_fouls_drawn = sum(entry.fouls_drawn for entry in entries)
        total_crosses = sum(entry.crosses for entry in entries)
        total_penalties_won = sum(entry.penalties_won for entry in entries)
        total_penalties_conceded = sum(entry.penalties_conceded for entry in entries)
        total_own_goals = sum(entry.own_goals for entry in entries)
        total_interceptions = sum(entry.interceptions for entry in entries)
        total_tackles_won = sum(entry.tackles_won for entry in entries)
        availability_index = min(total_minutes / (len(entries) * 3000), 1.0)

        goals_per_90 = _safe_per_90(total_goals, total_minutes)
        assists_per_90 = _safe_per_90(total_assists, total_minutes)
        goal_contributions_per_90 = _safe_per_90(total_goals + total_assists, total_minutes)
        shots_per_90 = _safe_per_90(total_shots, total_minutes)
        shots_on_target_per_90 = _safe_per_90(total_shots_on_target, total_minutes)
        key_passes_per_90 = _safe_per_90(total_key_passes, total_minutes)
        xg_per_90 = _safe_per_90(total_xg, total_minutes)
        xa_per_90 = _safe_per_90(total_xa, total_minutes)
        clean_sheets_per_90 = _safe_per_90(total_clean_sheets, total_minutes)
        disciplinary_penalty_per_90 = _safe_per_90(total_yellow + total_red * 3, total_minutes)
        fouls_drawn_per_90 = _safe_per_90(total_fouls_drawn, total_minutes)
        fouls_committed_per_90 = _safe_per_90(total_fouls_committed, total_minutes)
        crosses_per_90 = _safe_per_90(total_crosses, total_minutes)
        penalties_won_per_90 = _safe_per_90(total_penalties_won, total_minutes)
        penalties_conceded_per_90 = _safe_per_90(total_penalties_conceded, total_minutes)
        own_goals_per_90 = _safe_per_90(total_own_goals, total_minutes)
        interceptions_per_90 = _safe_per_90(total_interceptions, total_minutes)
        tackles_won_per_90 = _safe_per_90(total_tackles_won, total_minutes)

        fantasy_score = (
            goals_per_90 * 5.0
            + assists_per_90 * 4.0
            + shots_on_target_per_90 * 1.2
            + key_passes_per_90 * 0.8
            + xg_per_90 * 1.5
            + xa_per_90 * 1.1
            + fouls_drawn_per_90 * 0.35
            + crosses_per_90 * 0.15
            + penalties_won_per_90 * 2.5
            + interceptions_per_90 * _defensive_action_weight(role)
            + tackles_won_per_90 * (_defensive_action_weight(role) * 0.85)
            + clean_sheets_per_90 * _clean_sheet_weight(role)
            + availability_index * 1.6
            - disciplinary_penalty_per_90 * 0.7
            - penalties_conceded_per_90 * 1.8
            - own_goals_per_90 * 2.6
            - fouls_committed_per_90 * 0.12
        )

        summaries.append(
            PlayerSummary(
                player_name=player_name,
                team=team,
                role=role,
                fbref_role=fbref_role,
                mantra_role="",
                fvm=0.0,
                seasons_considered=len(entries),
                total_matches=total_matches,
                total_minutes=total_minutes,
                availability_index=availability_index,
                teams_by_season=teams_by_season,
                goals_per_90=goals_per_90,
                assists_per_90=assists_per_90,
                goal_contributions_per_90=goal_contributions_per_90,
                shots_per_90=shots_per_90,
                shots_on_target_per_90=shots_on_target_per_90,
                key_passes_per_90=key_passes_per_90,
                xg_per_90=xg_per_90,
                xa_per_90=xa_per_90,
                clean_sheets_per_90=clean_sheets_per_90,
                disciplinary_penalty_per_90=disciplinary_penalty_per_90,
                fouls_drawn_per_90=fouls_drawn_per_90,
                fouls_committed_per_90=fouls_committed_per_90,
                crosses_per_90=crosses_per_90,
                penalties_won_per_90=penalties_won_per_90,
                penalties_conceded_per_90=penalties_conceded_per_90,
                own_goals_per_90=own_goals_per_90,
                interceptions_per_90=interceptions_per_90,
                tackles_won_per_90=tackles_won_per_90,
                fantasy_score=fantasy_score,
                bargain_index=0.0,
                overall_rating=0.0,
                rating_label="Da valutare",
            )
        )

    _apply_overall_ratings(summaries)
    return sorted(summaries, key=lambda summary: summary.overall_rating, reverse=True)


def _find_sheet(sheet_names: list[str], terms: list[str]) -> str:
    normalized_terms = [term.lower() for term in terms]
    
    # Prima cerca match esatti con tutti i termini
    for sheet_name in sheet_names:
        lowered = sheet_name.lower()
        if all(term in lowered for term in normalized_terms):
            return sheet_name
    
    # Poi cerca match parziali
    for sheet_name in sheet_names:
        lowered = sheet_name.lower()
        if any(term in lowered for term in normalized_terms):
            return sheet_name
    
    # Se non trova nulla, prova mapping specifico per FBref
    sheet_mapping = {
        "stats": ["stats general", "general", "stats"],
        "shoot": ["shooting stats", "shooting", "shoot"],
        "misc": ["miscellaneous stats", "miscellaneous", "misc"],
    }
    
    for term in terms:
        term_lower = term.lower()
        if term_lower in sheet_mapping:
            for sheet_name in sheet_names:
                if sheet_name.lower() in sheet_mapping[term_lower]:
                    return sheet_name
    
    return ""


def _map_fbref_position(position: object) -> str:
    raw = _clean_text(position).upper()
    
    # Gestisci posizioni multiple come 'DC,C', 'C,A', etc.
    positions = [pos.strip() for pos in raw.split(",")]
    
    # Priorità: Portieri > Difensori > Centrocampisti > Attaccanti
    if "POR" in positions:
        return "POR"
    elif "DC" in positions:
        return "DIF"
    elif "C" in positions:
        return "CEN"
    elif "A" in positions:
        return "ATT"
    
    # Fallback: prendi il primo token
    first = positions[0].split()[0] if positions else ""
    mapping = {
        "POR": "POR",
        "DC": "DIF",
        "C": "CEN",
        "A": "ATT",
    }
    return mapping.get(first, normalize_role(first))


def _extract_season_from_filename(path: str | Path) -> str:
    stem = Path(path).stem
    parts = stem.replace("_", "-").split("-")
    years = [p for p in parts if p.isdigit() and len(p) == 4]
    if len(years) >= 2:
        return f"{years[0]}-{years[1]}"
    return stem


def _clean_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and pd.isna(value):
        return ""
    return str(value).replace("\xa0", " ").strip()


def _to_int(value: object) -> int:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return 0
    
    # Normalizza stringhe
    if isinstance(value, str):
        value_str = value.strip()
        if not value_str:
            return 0
        # Se la stringa è in formato italiano con virgola, converti a punto
        if "," in value_str:
            value_str = value_str.replace(",", ".")
        value = float(value_str)

    # Converti a float se necessario
    if not isinstance(value, float):
        value = float(value)

    # Se è un numero tra 0 e 100 con separatore decimale, significa migliaia
    # Esempi: 1.63 = 1630, 2.3 = 2300, 12.5 = 12500
    if 0 < value < 100:
        # Controlla se ha decimali non nulli
        if value != int(value):
            return int(round(value * 1000))
    
    return int(round(value))


def _to_float(value: object) -> float:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return 0.0
    if isinstance(value, str):
        value = value.replace(",", "").strip()
        if not value:
            return 0.0
    return float(value)


def _estimate_key_passes(row: dict[str, object]) -> int:
    if "KP" in row:
        return _to_int(row.get("KP"))
    crosses = _to_int(row.get("Crs"))
    fouls_drawn = _to_int(row.get("Fld"))
    return int(round(crosses * 0.35 + fouls_drawn * 0.15))


def load_fantalab_roles(path: str | Path) -> list[dict[str, object]]:
    dataframe = pd.read_excel(path, sheet_name="Tutti", header=1)
    dataframe = dataframe.loc[dataframe["Nome"].notna()].copy()
    records: list[dict[str, object]] = []
    for row in dataframe.to_dict(orient="records"):
        name = _clean_text(row.get("Nome"))
        if not name:
            continue
        records.append(
            {
                "name": name,
                "normalized_name": normalize_player_name(name),
                "team": _clean_text(row.get("Squadra")),
                "role": _clean_text(row.get("R")).upper(),
                "mantra_role": _clean_text(row.get("RM")),
                "fvm": _to_float(row.get("FVM")),
            }
        )
    return records


def load_fantalab_ceduti(path: str | Path) -> set[str]:
    """Carica l'elenco dei giocatori ceduti dal foglio 'Ceduti'
    Ritorna sia i cognomi normalizzati che i nomi completi normalizzati"""
    try:
        dataframe = pd.read_excel(path, sheet_name="Ceduti", header=1)
        dataframe = dataframe.loc[dataframe["Nome"].notna()].copy()
        ceduti_names = set()
        for row in dataframe.to_dict(orient="records"):
            name = _clean_text(row.get("Nome"))
            if name:
                # Aggiungi il nome normalizzato completo
                ceduti_names.add(normalize_player_name(name))
                # Aggiungi il cognome normalizzato (ultimo token)
                parts = name.split()
                if len(parts) > 1:
                    surname = normalize_player_name(parts[-1])
                    ceduti_names.add(surname)
        return ceduti_names
    except Exception:
        return set()


def enrich_with_fantalab(
    summaries: Iterable[PlayerSummary],
    fantalab_records: Iterable[dict[str, object]],
    ceduti_names: set[str] | None = None,
    filter_ceduti: bool = True,
) -> list[PlayerSummary]:
    records = list(fantalab_records)
    ceduti_set = ceduti_names or set()
    enriched: list[PlayerSummary] = []
    
    for summary in summaries:
        # Filtra giocatori ceduti solo se richiesto
        if filter_ceduti:
            summary_normalized = normalize_player_name(summary.player_name)
            # Check nome completo
            if summary_normalized in ceduti_set:
                continue
            # Check cognome (ultimo token del nome)
            name_parts = summary.player_name.split()
            if len(name_parts) > 1:
                surname_normalized = normalize_player_name(name_parts[-1])
                if surname_normalized in ceduti_set:
                    continue
        
        match = _match_fantalab_record(summary, records)
        if match:
            # Usa il ruolo FantaLab come fonte di verità, non quello FBref
            summary.role = normalize_fantalab_role(str(match["role"]))
            summary.mantra_role = str(match["mantra_role"])
            summary.fvm = float(match["fvm"])
            # Usa solo la squadra attuale da Fantalab
            summary.team = str(match["team"])
        else:
            # Mantieni il ruolo FBref originale se non c'è match Fantalab
            summary.role = summary.role
            summary.mantra_role = ""
            summary.fvm = 0.0
        summary.bargain_index = _calculate_bargain_index(summary)
        enriched.append(summary)

    _apply_overall_ratings(enriched)
    return sorted(enriched, key=lambda summary: summary.overall_rating, reverse=True)


def normalize_player_name(name: str) -> str:
    """Normalizza il nome del giocatore rimuovendo accenti e caratteri speciali"""
    if not name:
        return ""
    
    # Rimuovi accenti e caratteri speciali
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    normalized = (
        ascii_name.lower()
        .replace(".", " ")
        .replace("-", " ")
        .replace("'", " ")
        .replace("/", " ")
        .replace(",", " ")
    )
    tokens = [token for token in normalized.split() if token and token not in {"jr", "sr"}]
    if not tokens:
        return ""
    return " ".join(tokens)


def normalize_fantalab_role(role: str) -> str:
    mapping = {
        "P": "POR", "POR": "POR",
        "DS": "DIF", "DC": "DIF", "D": "DIF",
        "C": "CEN", "M": "CEN", "T": "CEN",
        "A": "ATT", "W": "ATT", "E": "ATT", "S": "ATT"
    }
    
    # Gestisci ruoli multipli: prendi il primo ruolo
    roles = [r.strip().upper() for r in role.split(",")]
    first_role = roles[0] if roles else role.strip().upper()
    
    return mapping.get(first_role, first_role)


def _match_fantalab_record(summary: PlayerSummary, records: list[dict[str, object]]) -> dict[str, object] | None:
    target = normalize_player_name(summary.player_name)
    summary_teams = {chunk.strip().lower() for chunk in summary.team.split("/")}
    target_tokens = target.split()

    # 1. Cerca match esatto prima
    exact_candidates = [record for record in records if record["normalized_name"] == target]
    if exact_candidates:
        for candidate in exact_candidates:
            if str(candidate["team"]).lower() in summary_teams:
                return candidate
        return exact_candidates[0]

    # 2. Matching fuzzy potenziato con più strategie
    best_match: dict[str, object] | None = None
    best_score = 0.0
    
    for record in records:
        fanta_name = str(record["normalized_name"])
        fanta_tokens = fanta_name.split()
        
        # Score base di similarità
        score = SequenceMatcher(None, target, fanta_name).ratio()
        
        # Strategie di matching multiple
        if target_tokens and fanta_tokens:
            fbref_surname = target_tokens[-1]  # Prendi l'ultimo token come cognome
            fbref_name = target_tokens[0] if len(target_tokens) > 1 else ""
            
            # Strategia 1: Cognome FBref contenuto nel nome Fantalab (priorità alta)
            if fbref_surname in fanta_name:
                score += 0.40  # Aumentato da 0.30
            
            # Strategia 2: Cognome coincide esattamente con qualsiasi token Fantalab
            for fanta_token in fanta_tokens:
                if fbref_surname == fanta_token:
                    score += 0.35  # Aumentato da 0.20
                    break
            
            # Strategia 3: Inversione nome/cognome (es: "paz nicolas" vs "nicolas paz")
            if len(fanta_tokens) >= 2:
                if fbref_surname == fanta_tokens[0] and fbref_name == fanta_tokens[1]:
                    score += 0.50  # Bonus massimo per inversione
            
            # Strategia 4: Nomi abbreviati tipo "Paz N." vs "Nicolás Paz"
            if len(fanta_tokens) == 2 and len(target_tokens) >= 2:
                # Controlla se il cognome corrisponde e l'iniziale del nome
                if (fbref_surname == fanta_tokens[0] and 
                    fbref_name[0] == fanta_tokens[1][0]):
                    score += 0.45
                elif (fbref_surname == fanta_tokens[1] and 
                      fbref_name[0] == fanta_tokens[0][0]):
                    score += 0.45
            
            # Strategia 5: Stesse iniziali nome e cognome
            if (fbref_name and len(fanta_tokens) >= 2 and
                fbref_name[0] == fanta_tokens[0][0] and
                fbref_surname[0] == fanta_tokens[-1][0]):
                score += 0.10
        
        # Bonus per squadra corrispondente
        if str(record["team"]).lower() in summary_teams:
            score += 0.20  # Aumentato da 0.15
        
        # Aggiorna best match
        if score > best_score:
            best_score = score
            best_match = record
    
    # Abbasso la soglia per accettare più match
    return best_match if best_score >= 0.50 else None


def detect_role_errors(summaries: list[PlayerSummary]) -> list[dict[str, object]]:
    """Identifica giocatori con ruoli potenzialmente sballati basandosi su statistiche"""
    errors = []
    
    for summary in summaries:
        fbref_roles = [r.strip().upper() for r in summary.fbref_role.split(",")]
        fantalab_roles = [r.strip().upper() for r in summary.role.split(",")]
        
        # Converti in categorie principali
        def get_category(roles):
            categories = set()
            for role in roles:
                if role in ["P", "POR"]:
                    categories.add("POR")
                elif role in ["DS", "DC", "D", "DIF"]:
                    categories.add("DIF")
                elif role in ["C", "M", "T", "CEN"]:
                    categories.add("CEN")
                elif role in ["A", "W", "E", "S", "ATT"]:
                    categories.add("ATT")
            return categories
        
        fbref_categories = get_category(fbref_roles)
        fantalab_categories = get_category(fantalab_roles)
        
        # Controlla discrepanze significative
        error_type = ""
        severity = "low"
        
        # Difensore che gioca principalmente attacco
        if "DIF" in fantalab_categories and "ATT" in fbref_categories:
            if summary.crosses_per_90 > 2.0 and summary.goal_contributions_per_90 > 0.5:
                error_type = "Difensore gioca come attacco"
                severity = "high"
        
        # Attaccante che gioca principalmente difesa
        elif "ATT" in fantalab_categories and "DIF" in fbref_categories:
            if summary.interceptions_per_90 > 1.5 and summary.tackles_won_per_90 > 1.0:
                error_type = "Attaccante gioca come difensore"
                severity = "high"
        
        # Centrocampista con statistiche da attaccante
        elif "CEN" in fantalab_categories and "ATT" in fbref_categories:
            if summary.goals_per_90 > 0.8 and summary.shots_on_target_per_90 > 2.0:
                error_type = "Centrocampista con statistiche da attaccante"
                severity = "medium"
        
        # Difensore con statistiche da centrocampista
        elif "DIF" in fantalab_categories and "CEN" in fbref_categories:
            if summary.key_passes_per_90 > 1.5 and summary.crosses_per_90 > 1.0:
                error_type = "Difensore gioca a centrocampo"
                severity = "medium"
        
        # Giocatori specifici noti per ruoli sbagliati
        player_lower = summary.player_name.lower()
        if "cambio" in player_lower or "dimarco" in player_lower:
            if summary.role == "DIF" and summary.crosses_per_90 > 1.5:
                error_type = "Terzino che gioca come esterno attacco"
                severity = "high"
        
        if error_type:
            errors.append({
                "player": summary.player_name,
                "team": summary.team,
                "fantalab_role": summary.role,
                "fbref_role": summary.fbref_role,
                "error_type": error_type,
                "severity": severity,
                "evidence": {
                    "goals_90": summary.goals_per_90,
                    "assists_90": summary.assists_per_90,
                    "crosses_90": summary.crosses_per_90,
                    "interceptions_90": summary.interceptions_per_90,
                    "tackles_90": summary.tackles_won_per_90
                }
            })
    
    # Ordina per severità
    severity_order = {"high": 0, "medium": 1, "low": 2}
    errors.sort(key=lambda x: (severity_order.get(x["severity"], 3), x["player"]))
    
    return errors

def _calculate_bargain_index(summary: PlayerSummary) -> float:
    if summary.fvm <= 0:
        return 0.0

    if summary.role == "DIF":
        production = summary.crosses_per_90 + summary.interceptions_per_90 + summary.tackles_won_per_90
    elif summary.role == "CEN":
        production = summary.shots_on_target_per_90 + summary.crosses_per_90 + summary.goal_contributions_per_90
    elif summary.role == "ATT":
        production = summary.shots_on_target_per_90 + summary.penalties_won_per_90 + summary.goal_contributions_per_90
    else:
        production = summary.clean_sheets_per_90 + summary.availability_index

    return round((production * 100) / summary.fvm, 2)


def normalize_role(role: str) -> str:
    normalized_role = role.strip().upper()
    mapping = {
        "GK": "POR",
        "POR": "POR",
        "DEF": "DIF",
        "DIF": "DIF",
        "MID": "CEN",
        "CEN": "CEN",
        "ATT": "ATT",
        "FWD": "ATT",
    }
    return mapping.get(normalized_role, normalized_role)


def filter_summaries(
    summaries: Iterable[PlayerSummary],
    *,
    role: str = "",
    team: str = "",
    player_query: str = "",
    min_minutes: int = 0,
) -> list[PlayerSummary]:
    normalized_role = normalize_role(role) if role else ""
    normalized_query = player_query.strip().lower()

    filtered = []
    for summary in summaries:
        if normalized_role and summary.role != normalized_role:
            continue
        if team and summary.team != team:
            continue
        if normalized_query and normalized_query not in summary.player_name.lower():
            continue
        if summary.total_minutes < min_minutes:
            continue
        filtered.append(summary)
    return filtered


def sort_summaries(
    summaries: Iterable[PlayerSummary],
    metric: str,
    descending: bool = True,
) -> list[PlayerSummary]:
    key = metric if metric in STAT_LABELS else "overall_rating"
    reverse = descending and key != "disciplinary_penalty_per_90"
    return sorted(summaries, key=lambda summary: getattr(summary, key), reverse=reverse)


def get_teams(summaries: Iterable[PlayerSummary]) -> list[str]:
    return sorted({summary.team for summary in summaries})


def get_roles(summaries: Iterable[PlayerSummary]) -> list[str]:
    return sorted({summary.role for summary in summaries})


def get_seasons(seasons: Iterable[PlayerSeasonStats]) -> list[str]:
    return sorted({season.season for season in seasons})


def metric_value(summary: PlayerSummary, metric: str) -> float:
    return getattr(summary, metric)


def format_metric(metric: str, value: float) -> str:
    if metric == "overall_rating":
        return f"{value:.1f}/100"
    if metric == "availability_index":
        return f"{value * 100:.0f}%"
    return f"{value:.2f}"


def format_table(summaries: Iterable[PlayerSummary], metric: str = "overall_rating", limit: int = 10) -> str:
    selected = list(summaries)[:limit]
    if not selected:
        return "Nessun giocatore trovato con i filtri correnti."

    metric_header = STAT_LABELS.get(metric, metric)
    headers = ["Rank", "Giocatore", "Squadra", "Ruolo", "Min", "Rating", metric_header]
    rows = []
    for index, summary in enumerate(selected, start=1):
        rows.append(
            [
                str(index),
                summary.player_name,
                summary.team,
                summary.role,
                str(summary.total_minutes),
                f"{summary.overall_rating:.1f}",
                format_metric(metric, metric_value(summary, metric)),
            ]
        )

    col_widths = [len(header) for header in headers]
    for row in rows:
        for index, value in enumerate(row):
            col_widths[index] = max(col_widths[index], len(value))

    def build_row(values: list[str]) -> str:
        return " | ".join(value.ljust(col_widths[index]) for index, value in enumerate(values))

    separator = "-+-".join("-" * width for width in col_widths)
    table = [build_row(headers), separator]
    table.extend(build_row(row) for row in rows)
    return "\n".join(table)


def build_quick_profile(summary: PlayerSummary) -> list[tuple[str, str]]:
    profile = [
        ("Verdetto", _draft_verdict(summary)),
        ("Fascia", f"{summary.rating_label} ({summary.overall_rating:.1f}/100)"),
        ("Ruolo Asta", f"{summary.role} | {summary.mantra_role or '-'}"),
        ("FVM", f"{summary.fvm:.0f}" if summary.fvm else "n.d."),
        ("Indice Affare", f"{summary.bargain_index:.2f}" if summary.bargain_index else "n.d."),
        ("Affidabilita'", _availability_label(summary)),
    ]

    if summary.role == "ATT":
        profile.extend(
            [
                ("Bonus attesi", f"{summary.goal_contributions_per_90:.2f} bonus/90"),
                ("Pericolosita'", f"{summary.shots_on_target_per_90:.2f} tiri in porta/90"),
                ("Contributo offensivo", f"{summary.fouls_drawn_per_90:.2f} falli subiti/90"),
            ]
        )
    elif summary.role == "CEN":
        profile.extend(
            [
                ("Bonus attesi", f"{summary.goal_contributions_per_90:.2f} bonus/90"),
                ("Spinta offensiva", f"{summary.crosses_per_90:.2f} cross/90"),
                ("Qualita' gioco", f"{summary.key_passes_per_90:.2f} giocate chiave/90"),
            ]
        )
    elif summary.role == "DIF":
        profile.extend(
            [
                ("Tenuta difensiva", f"{summary.clean_sheets_per_90:.2f} clean sheet/90"),
                ("Spinta laterale", f"{summary.crosses_per_90:.2f} cross/90"),
                ("Recupero palla", f"{summary.interceptions_per_90:.2f} intercetti/90"),
            ]
        )
    else:
        profile.extend(
            [
                ("Tenuta", f"{summary.clean_sheets_per_90:.2f} clean sheet/90"),
                ("Disponibilita'", f"{summary.availability_index * 100:.0f}% disponibilita'"),
                ("Rischio malus", f"{summary.disciplinary_penalty_per_90:.2f} malus/90"),
            ]
        )

    return profile


def build_crossed_analyses(summaries: Iterable[PlayerSummary]) -> dict[str, list[AnalysisCandidate]]:
    players = list(summaries)
    return {
        "assist_call": find_assist_call_candidates(players),
        "sniper_luck": find_sniper_luck_candidates(players),
        "discipline_reliability": find_discipline_reliability_candidates(players),
        "defender_bonus_bug": find_defender_bonus_bugs(players),
        "midfielder_striker_bug": find_midfielder_striker_bugs(players),
    }


def find_assist_call_candidates(
    summaries: Iterable[PlayerSummary],
    limit: int = 8,
) -> list[AnalysisCandidate]:
    candidates: list[AnalysisCandidate] = []
    for summary in summaries:
        if summary.role not in {"DIF", "CEN"}:
            continue
        if summary.crosses_per_90 < 2.5:
            continue

        score = summary.crosses_per_90 * 1.45 + summary.key_passes_per_90 * 0.8 - summary.assists_per_90 * 1.6
        sentence = (
            f"Crossa {summary.crosses_per_90:.2f} volte ogni 90 minuti ma converte solo {summary.assists_per_90:.2f} assist/90: "
            "profilo da bonus potenzialmente sottostimato."
        )
        candidates.append(
            AnalysisCandidate(
                analysis_key="assist_call",
                title="Indice Chiamata Assist",
                player_name=summary.player_name,
                team=summary.team,
                role=summary.role,
                score=round(score, 2),
                summary=sentence,
            )
        )

    return sorted(candidates, key=lambda candidate: candidate.score, reverse=True)[:limit]


def find_sniper_luck_candidates(
    summaries: Iterable[PlayerSummary],
    limit: int = 8,
) -> list[AnalysisCandidate]:
    candidates: list[AnalysisCandidate] = []
    for summary in summaries:
        if summary.role not in {"ATT", "CEN"}:
            continue
        if summary.shots_on_target_per_90 < 1.0:
            continue

        conversion_rate = summary.goals_per_90 / summary.shots_on_target_per_90 if summary.shots_on_target_per_90 else 0.0
        score = summary.shots_on_target_per_90 * 2.2 + summary.shots_per_90 * 0.35 - summary.goals_per_90 * 1.8 - conversion_rate * 1.5
        sentence = (
            f"Centra la porta {summary.shots_on_target_per_90:.2f} volte ogni 90 minuti ma produce solo {summary.goals_per_90:.2f} gol/90: "
            "potenziale bomber in sottoperformance."
        )
        candidates.append(
            AnalysisCandidate(
                analysis_key="sniper_luck",
                title="Indice Cecchino Sfortunato",
                player_name=summary.player_name,
                team=summary.team,
                role=summary.role,
                score=round(score, 2),
                summary=sentence,
            )
        )

    return sorted(candidates, key=lambda candidate: candidate.score, reverse=True)[:limit]


def find_discipline_reliability_candidates(
    summaries: Iterable[PlayerSummary],
    limit: int = 8,
) -> list[AnalysisCandidate]:
    candidates: list[AnalysisCandidate] = []
    for summary in summaries:
        if summary.role != "DIF":
            continue
        if summary.total_minutes < 900:
            continue

        score = (
            summary.tackles_won_per_90 * 2.0
            + summary.interceptions_per_90 * 1.4
            + summary.availability_index * 0.8
            - summary.disciplinary_penalty_per_90 * 2.6
            - summary.penalties_conceded_per_90 * 2.0
        )
        sentence = (
            f"Unisce {summary.tackles_won_per_90:.2f} contrasti vinti/90 e {summary.interceptions_per_90:.2f} intercetti/90 "
            f"con un malus disciplinare di soli {summary.disciplinary_penalty_per_90:.2f}/90."
        )
        candidates.append(
            AnalysisCandidate(
                analysis_key="discipline_reliability",
                title="Indice Affidabilita' Disciplinare",
                player_name=summary.player_name,
                team=summary.team,
                role=summary.role,
                score=round(score, 2),
                summary=sentence,
            )
        )

    return sorted(candidates, key=lambda candidate: candidate.score, reverse=True)[:limit]


def find_defender_bonus_bugs(
    summaries: Iterable[PlayerSummary],
    limit: int = 8,
) -> list[AnalysisCandidate]:
    candidates: list[AnalysisCandidate] = []
    for summary in summaries:
        if summary.role != "DIF" or summary.fbref_role != "CEN":
            continue
        score = summary.crosses_per_90 * 1.8 + summary.key_passes_per_90 * 1.1 + summary.assists_per_90 * 1.5
        candidates.append(
            AnalysisCandidate(
                analysis_key="defender_bonus_bug",
                title="Difensori Bonus",
                player_name=summary.player_name,
                team=summary.team,
                role=summary.role,
                score=round(score, 2),
                summary=(
                    f"Difensore per il fantacalcio ma centrocampista per FBref: "
                    f"{summary.crosses_per_90:.2f} cross/90 e {summary.assists_per_90:.2f} assist/90."
                ),
            )
        )
    return sorted(candidates, key=lambda candidate: candidate.score, reverse=True)[:limit]


def find_midfielder_striker_bugs(
    summaries: Iterable[PlayerSummary],
    limit: int = 8,
) -> list[AnalysisCandidate]:
    candidates: list[AnalysisCandidate] = []
    for summary in summaries:
        if summary.role != "CEN" or summary.fbref_role != "ATT":
            continue
        score = summary.shots_on_target_per_90 * 2.0 + summary.goal_contributions_per_90 * 1.6 + summary.penalties_won_per_90
        candidates.append(
            AnalysisCandidate(
                analysis_key="midfielder_striker_bug",
                title="Centrocampisti Offensivi",
                player_name=summary.player_name,
                team=summary.team,
                role=summary.role,
                score=round(score, 2),
                summary=(
                    f"Centrocampista per il fantacalcio ma attaccante per FBref: "
                    f"{summary.shots_on_target_per_90:.2f} tiri in porta/90 e {summary.goal_contributions_per_90:.2f} bonus/90."
                ),
            )
        )
    return sorted(candidates, key=lambda candidate: candidate.score, reverse=True)[:limit]


def build_player_description(summary: PlayerSummary) -> str:
    strengths = _player_strengths(summary)
    warnings = _player_warnings(summary)

    if summary.role == "ATT":
        opening = f"{summary.player_name} e' un attaccante {summary.rating_label.lower()} per il fantacalcio."
    elif summary.role == "CEN":
        opening = f"{summary.player_name} e' un centrocampista {summary.rating_label.lower()}, utile se cerchi equilibrio tra bonus e continuita'."
    elif summary.role == "DIF":
        opening = f"{summary.player_name} e' un difensore {summary.rating_label.lower()}, da leggere sia per solidita' sia per contributo offensivo."
    else:
        opening = f"{summary.player_name} e' un portiere {summary.rating_label.lower()}, con valore legato soprattutto a continuita' e pulizia difensiva."

    body = f"Punti forti: {', '.join(strengths)}."
    if warnings:
        body += f" Attenzione a {', '.join(warnings)}."

    recommendation = _draft_recommendation(summary)
    return f"{opening} {body} {recommendation}"


def _translate_fantalab_role(role: str) -> str:
    """Traduce il ruolo Fantalab in italiano completo"""
    role_mapping = {
        "A": "Punta attacco",
        "C": "Centrocampista", 
        "D": "Difensore",
        "P": "Portiere",
        "W": "Esterno di attacco",
        "T": "Trequartista",
        "E": "Esterno sinistro",
        "S": "Esterno destro",
        "M": "Mediano",
        "DS": "Difensore sinistro",
        "DC": "Difensore centrale",
    }
    return role_mapping.get(role, role or "-")

def _analyze_versatility(fantalab_role: str, fbref_role: str) -> tuple[str, str]:
    """Analizza la versatilità confrontando ruoli Fantalab e FBref"""
    # Estrai tutti i ruoli dal Fantalab
    fantalab_roles = [r.strip().upper() for r in fantalab_role.split(",")]
    
    # Estrai tutti i ruoli dal FBref
    fbref_roles = [r.strip().upper() for r in fbref_role.split(",")]
    
    # Traduci in categorie principali
    def get_category(role):
        if role in ["P", "POR"]:
            return "POR"
        elif role in ["DS", "DC", "D", "DIF"]:
            return "DIF"
        elif role in ["C", "M", "T", "CEN"]:
            return "CEN"
        elif role in ["A", "W", "E", "S", "ATT"]:
            return "ATT"
        return role
    
    fantalab_categories = set(get_category(r) for r in fantalab_roles)
    fbref_categories = set(get_category(r) for r in fbref_roles)
    
    # Ruolo principale (primo ruolo Fantalab)
    main_role = _translate_fantalab_role(fantalab_roles[0])
    
    # Verifica versatilità importante
    versatility_note = ""
    if len(fantalab_categories) > 1 or len(fbref_categories) > 1:
        # Difensore che gioca anche a centrocampo
        if "DIF" in fantalab_categories and "CEN" in fbref_categories:
            versatility_note = f"**Versatile: {main_role} che può giocare anche a Centrocampo**"
        # Centrocampista che gioca anche attacco
        elif "CEN" in fantalab_categories and "ATT" in fbref_categories:
            versatility_note = f"**Versatile: {main_role} che può giocare anche ad Attacco**"
        # Trequartista che gioca anche attacco
        elif "T" in fantalab_roles and "ATT" in fbref_categories:
            versatility_note = f"**Versatile: Trequartista che può giocare anche ad Attacco**"
        # Altra versatilità
        else:
            all_categories = fantalab_categories.union(fbref_categories)
            if len(all_categories) > 1:
                versatility_note = f"**Versatile: {main_role} - Gioca anche in altri ruoli**"
    
    return main_role, versatility_note

def build_player_profile(summary: PlayerSummary) -> list[tuple[str, str]]:
    # Analizza versatilità confrontando ruoli Fantalab e FBref
    main_role, versatility_note = _analyze_versatility(summary.role, summary.fbref_role)
    
    profile = [
        ("Giocatore", summary.player_name),
        ("Squadra", summary.team),
        ("Ruolo", main_role),
        ("Ruolo originale Fantalab", _translate_fantalab_role(summary.role)),
        ("FVM", f"{summary.fvm:.0f}" if summary.fvm else "n.d."),
        ("Indice Affare", f"{summary.bargain_index:.2f}" if summary.bargain_index else "n.d."),
        ("Stagioni", str(summary.seasons_considered)),
        ("Partite", str(summary.total_matches)),
        ("Minuti", str(summary.total_minutes)),
        ("Valutazione generale", f"{summary.overall_rating:.1f}/100 ({summary.rating_label})"),
        ("Score fantacalcio", f"{summary.fantasy_score:.2f}"),
        ("Disponibilità", f"{summary.availability_index * 100:.0f}%"),
    ]
    
    # Aggiungi squadre storiche se più stagioni
    if len(summary.teams_by_season) > 1:
        historical_teams = "; ".join(f"{season}: {team}" for season, team in sorted(summary.teams_by_season.items()))
        profile.append(("Squadre storiche", historical_teams))
    
    profile.extend([
        ("Goal / 90", f"{summary.goals_per_90:.2f}"),
        ("Assist / 90", f"{summary.assists_per_90:.2f}"),
        ("Bonus / 90", f"{summary.goal_contributions_per_90:.2f}"),
        ("Tiri / 90", f"{summary.shots_per_90:.2f}"),
        ("Tiri in porta / 90", f"{summary.shots_on_target_per_90:.2f}"),
        ("Passaggi chiave / 90", f"{summary.key_passes_per_90:.2f}"),
        ("xG / 90", f"{summary.xg_per_90:.2f}"),
        ("xA / 90", f"{summary.xa_per_90:.2f}"),
        ("Cross / 90", f"{summary.crosses_per_90:.2f}"),
        ("Falli subiti / 90", f"{summary.fouls_drawn_per_90:.2f}"),
        ("Falli commessi / 90", f"{summary.fouls_committed_per_90:.2f}"),
        ("Rigori procurati / 90", f"{summary.penalties_won_per_90:.2f}"),
        ("Rigori concessi / 90", f"{summary.penalties_conceded_per_90:.2f}"),
        ("Autogol / 90", f"{summary.own_goals_per_90:.2f}"),
    ])
    
    # Aggiungi "Clean sheet / 90" solo per i portieri
    if summary.role == "POR":
        profile.insert(-1, ("Clean sheet / 90", f"{summary.clean_sheets_per_90:.2f}"))
    
    # Aggiungi nota di versatilità se presente
    if versatility_note:
        profile.append(("Versatilità", versatility_note))
    
    profile.extend([
        ("Intercetti / 90", f"{summary.interceptions_per_90:.2f}"),
        ("Contrasti vinti / 90", f"{summary.tackles_won_per_90:.2f}"),
        ("Malus disciplinare / 90", f"{summary.disciplinary_penalty_per_90:.2f}"),
    ])
    
    return profile


def _clean_sheet_weight(role: str) -> float:
    if role == "POR":
        return 3.0
    if role == "DIF":
        return 1.8
    if role == "CEN":
        return 0.5
    return 0.0


def _defensive_action_weight(role: str) -> float:
    if role == "DIF":
        return 0.55
    if role == "CEN":
        return 0.25
    return 0.05


def _draft_verdict(summary: PlayerSummary) -> str:
    if summary.overall_rating >= 82:
        return "Priorita' alta: profilo da prendere appena il prezzo resta sostenibile."
    if summary.overall_rating >= 68:
        return "Profilo solido: nome affidabile da seguire con attenzione."
    if summary.overall_rating >= 55:
        return "Scommessa sensata: buono se resta in fascia prezzo corretta."
    return "Profilo secondario: da prendere solo se occasione o copertura."


def _availability_label(summary: PlayerSummary) -> str:
    if summary.availability_index >= 0.8:
        return "Alta"
    if summary.availability_index >= 0.6:
        return "Media"
    return "Bassa"


def _player_strengths(summary: PlayerSummary) -> list[str]:
    strengths: list[str] = []
    if summary.goal_contributions_per_90 >= 0.55:
        strengths.append("alto potenziale bonus")
    if summary.shots_on_target_per_90 >= 1.0:
        strengths.append("buona presenza offensiva")
    if summary.key_passes_per_90 >= 1.4:
        strengths.append("ottima creazione di gioco")
    if summary.crosses_per_90 >= 3.0:
        strengths.append("volume alto di cross")
    if summary.clean_sheets_per_90 >= 0.35:
        strengths.append("buona base da clean sheet")
    if summary.interceptions_per_90 >= 1.3 or summary.tackles_won_per_90 >= 1.3:
        strengths.append("buon impatto difensivo")
    if summary.fouls_drawn_per_90 >= 1.8:
        strengths.append("capacita' di procurarsi situazioni utili")
    if summary.availability_index >= 0.75:
        strengths.append("continuita' di impiego")
    if not strengths:
        strengths.append("profilo equilibrato")
    return strengths[:3]


def _player_warnings(summary: PlayerSummary) -> list[str]:
    warnings: list[str] = []
    if summary.availability_index < 0.55:
        warnings.append("minutaggio non ancora pienamente affidabile")
    if summary.disciplinary_penalty_per_90 >= 0.35:
        warnings.append("rischio cartellini")
    if summary.penalties_conceded_per_90 > 0.03:
        warnings.append("rischio rigori causati")
    if summary.own_goals_per_90 > 0.015:
        warnings.append("episodi negativi pesanti")
    if summary.role == "ATT" and summary.shots_per_90 < 1.6:
        warnings.append("volume di tiro limitato")
    if summary.role == "CEN" and summary.goal_contributions_per_90 < 0.22:
        warnings.append("bonus non frequenti")
    if summary.role == "DIF" and summary.clean_sheets_per_90 < 0.2:
        warnings.append("base difensiva non fortissima")
    return warnings[:2]


def _draft_recommendation(summary: PlayerSummary) -> str:
    if summary.overall_rating >= 82:
        return "In asta e' un nome da cerchiare subito."
    if summary.overall_rating >= 68:
        return "Ha senso inseguirlo come titolare credibile nel suo ruolo."
    if summary.overall_rating >= 55:
        return "Meglio prenderlo a prezzo controllato, senza strapagare."
    return "Meglio considerarlo solo come ultima scelta o copertura."


def _apply_overall_ratings(summaries: list[PlayerSummary]) -> None:
    grouped: dict[str, list[PlayerSummary]] = defaultdict(list)
    for summary in summaries:
        grouped[summary.role].append(summary)

    global_players = list(summaries)
    for role, players in grouped.items():
        weights = ROLE_WEIGHTS.get(role, ROLE_WEIGHTS["ATT"])
        # Usa solo percentile per ruolo, non confrontare tra ruoli diversi
        role_confidence = 1.0  # 100% confidence nel ruolo per evitare confronti cross-ruolo

        for summary in players:
            weighted_score = 0.0
            total_weight = 0.0
            for metric, weight in weights.items():
                # Usa SOLO percentile per ruolo, non globale
                role_percentile = _percentile_rank(players, lambda player, metric_name=metric: getattr(player, metric_name), summary)
                weighted_score += role_percentile * weight
                total_weight += abs(weight)  # Usa valore assoluto per includere pesi negativi

            scaled_score = (weighted_score / total_weight) * 100 if total_weight else 0.0
            # Correzione drastica per i portieri per evitare rating artificialmente alti
            if role == "POR":
                scaled_score *= 0.65  # Riduce drasticamente il score base
                adjustment_factor = 0.10
                # Malus aggiuntivo per portieri con troppe presenze ma poche parate
                if summary.availability_index > 0.95 and summary.clean_sheets_per_90 < 0.5:
                    scaled_score *= 0.85
            else:
                adjustment_factor = 0.24
            
            score_adjustment = _fantasy_score_adjustment(summary.fantasy_score, global_players)
            discipline_bonus = max(0.0, 1.0 - summary.disciplinary_penalty_per_90)
            summary.overall_rating = round(max(0.0, min(100.0, scaled_score * (0.72 if role != "POR" else 0.60) + score_adjustment * adjustment_factor + discipline_bonus * 4)), 1)
            summary.rating_label = _rating_label(summary.overall_rating)


def _percentile_rank(
    players: list[PlayerSummary],
    accessor: Callable[[PlayerSummary], float],
    current_player: PlayerSummary,
) -> float:
    values = sorted(accessor(player) for player in players)
    current_value = accessor(current_player)
    if len(values) == 1:
        return 0.5

    below_or_equal = sum(1 for value in values if value <= current_value)
    return (below_or_equal - 1) / (len(values) - 1)


def _fantasy_score_adjustment(current_score: float, players: list[PlayerSummary]) -> float:
    scores = [player.fantasy_score for player in players]
    average_score = mean(scores)
    variance = mean((score - average_score) ** 2 for score in scores)
    std_dev = math.sqrt(variance) if variance > 0 else 1.0
    z_score = (current_score - average_score) / std_dev
    return max(0.0, min(1.0, 0.5 + z_score / 4))


def _rating_label(overall_rating: float) -> str:
    if overall_rating >= 85:
        return "Top assoluto"
    if overall_rating >= 75:
        return "Prima fascia"
    if overall_rating >= 65:
        return "Affidabile"
    if overall_rating >= 55:
        return "Scommessa interessante"
    return "Seconda linea"
