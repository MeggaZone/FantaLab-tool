from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class PlayerSeasonStats:
    player_name: str
    team: str
    role: str
    season: str
    matches: int
    minutes_played: int
    goals: int
    assists: int
    shots: int
    shots_on_target: int
    key_passes: int
    expected_goals: float
    expected_assists: float
    yellow_cards: int
    red_cards: int
    clean_sheets: int
    fouls_committed: int
    fouls_drawn: int
    crosses: int
    penalties_won: int
    penalties_conceded: int
    own_goals: int
    interceptions: int
    tackles_won: int


@dataclass(slots=True)
class PlayerSummary:
    player_name: str
    team: str
    role: str
    fbref_role: str
    mantra_role: str
    fvm: float
    seasons_considered: int
    total_matches: int
    total_minutes: int
    availability_index: float
    teams_by_season: dict[str, str]
    goals_per_90: float
    assists_per_90: float
    goal_contributions_per_90: float
    shots_per_90: float
    shots_on_target_per_90: float
    key_passes_per_90: float
    xg_per_90: float
    xa_per_90: float
    clean_sheets_per_90: float
    disciplinary_penalty_per_90: float
    fouls_drawn_per_90: float
    fouls_committed_per_90: float
    crosses_per_90: float
    penalties_won_per_90: float
    penalties_conceded_per_90: float
    own_goals_per_90: float
    interceptions_per_90: float
    tackles_won_per_90: float
    fantasy_score: float
    bargain_index: float
    overall_rating: float
    rating_label: str


@dataclass(slots=True)
class AnalysisCandidate:
    analysis_key: str
    title: str
    player_name: str
    team: str
    role: str
    score: float
    summary: str
