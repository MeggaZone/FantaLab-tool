from pathlib import Path
from src.fantacalcio_analyzer.analyzer import load_stats, summarize_players, normalize_player_name, load_fantalab_ceduti

raw_data = load_stats(['data/SerieA_2024-2025.xlsx', 'data/SerieA_2025-2026.xlsx'])
summaries_2024 = summarize_players(raw_data, min_minutes=0, seasons_filter={'2024-2025'})
print('2024-2025 (prima):', len(summaries_2024))

# Carica ceduti da TUTTI i file
all_ceduti = set()
data_dir = Path('data')
for fantalab_file in sorted(data_dir.glob('Quotazioni_Fantacalcio_Stagione_*.xlsx')):
    ceduti = load_fantalab_ceduti(fantalab_file)
    all_ceduti.update(ceduti)
    print(f'  {fantalab_file.name}: {len(ceduti)} ceduti')

print(f'\nTotale ceduti combinati: {len(all_ceduti)}')

def is_ceduto(player_name, ceduti_set):
    normalized = normalize_player_name(player_name)
    if normalized in ceduti_set:
        return True
    parts = player_name.split()
    if len(parts) > 1:
        surname = normalize_player_name(parts[-1])
        if surname in ceduti_set:
            return True
    return False

summaries_filtered = [s for s in summaries_2024 if not is_ceduto(s.player_name, all_ceduti)]
print('2024-2025 (dopo filtro globale ceduti):', len(summaries_filtered))

print('\nRicerca:')
for name in ['Kvaratskhelia', 'Retegui', 'Lookman']:
    found = [p for p in summaries_filtered if name.lower() in p.player_name.lower()]
    status = 'TROVATO' if found else 'ESCLUSO'
    print(f'  {name}: {status}')

