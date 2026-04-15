from __future__ import annotations

import sys
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
import tkinter as tk
import threading
import time

from .analyzer import (
    DISPLAY_METRICS,
    STAT_LABELS,
    build_player_description,
    build_player_profile,
    build_quick_profile,
    detect_role_errors,
    enrich_with_fantalab,
    filter_summaries,
    format_metric,
    get_roles,
    get_teams,
    load_fantalab_ceduti,
    load_fantalab_roles,
    load_stats,
    metric_value,
    sort_summaries,
    summarize_players,
)
from .models import PlayerSummary


class FantacalcioApp(tk.Tk):
    def __init__(self, default_csv: str | Path) -> None:
        super().__init__()
        self.title("Fantacalcio Draft Assistant")
        self.geometry("1480x920")
        self.minsize(1240, 760)

        self.default_csv = Path(default_csv)
        self.current_csv = self.default_csv
        self.raw_data: list[PlayerSeasonStats] = []
        self.all_summaries: list[PlayerSummary] = []
        self.filtered_summaries: list[PlayerSummary] = []
        self.selected_player: PlayerSummary | None = None

        self.role_var = tk.StringVar(value="Tutti")
        self.team_var = tk.StringVar(value="Tutte")
        self.season_var = tk.StringVar(value="Tutto lo storico")
        self.metric_var = tk.StringVar(value="overall_rating")
        self.player_var = tk.StringVar()
        self.min_minutes_var = tk.IntVar(value=0)  # Disattivato di default
        self.top_n_var = tk.IntVar(value=100)  # Mostra più giocatori di default
        
        # Per ottimizzazione ricerca
        self.search_debounce_timer: threading.Timer | None = None
        self.search_debounce_delay = 300  # ms
        self.last_season_processed = None
        self.all_ceduti_cache: set[str] = set()
        self.status_var = tk.StringVar(value="Caricamento dati...")

        self._setup_style()
        self._build_layout()
        self.load_dataset(self.default_csv)

    def _setup_style(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        
        # Tema moderno completamente ridisegnato - Dark mode ispirato
        style.configure("Root.TFrame", background="#1a1a1a")
        style.configure("Header.TFrame", background="#2d3748", relief="flat")
        style.configure("Panel.TFrame", background="#ffffff", relief="flat", borderwidth=0)
        style.configure("Card.TLabelframe", background="#f8fafc", borderwidth=2, relief="solid")
        style.configure("Card.TLabelframe.Label", background="#f8fafc", foreground="#1e293b", font=("Segoe UI Semibold", 14))
        
        # Testi moderni con gerarchia chiara
        style.configure("Title.TLabel", background="#2d3748", foreground="#ffffff", font=("Segoe UI Semibold", 28))
        style.configure("Subtitle.TLabel", background="#2d3748", foreground="#cbd5e0", font=("Segoe UI", 12))
        style.configure("App.TLabel", background="#ffffff", foreground="#374151", font=("Segoe UI Semibold", 11))
        style.configure("Status.TLabel", background="#1a1a1a", foreground="#9ca3af", font=("Segoe UI", 10))
        
        # Bottoni moderni con design flat
        style.configure("Primary.TButton", 
                       font=("Segoe UI Semibold", 11), 
                       background="#3b82f6", 
                       foreground="white",
                       borderwidth=0,
                       relief="flat",
                       padding=(16, 8))
        style.map("Primary.TButton",
                 background=[("active", "#2563eb"), ("pressed", "#1d4ed8")])
        
        style.configure("Secondary.TButton", 
                       font=("Segoe UI", 10), 
                       background="#6b7280", 
                       foreground="white",
                       borderwidth=0,
                       relief="flat",
                       padding=(12, 6))
        style.map("Secondary.TButton",
                 background=[("active", "#4b5563"), ("pressed", "#374151")])
        
        style.configure("Danger.TButton", 
                       font=("Segoe UI", 10), 
                       background="#ef4444", 
                       foreground="white",
                       borderwidth=0,
                       relief="flat",
                       padding=(12, 6))
        style.map("Danger.TButton",
                 background=[("active", "#dc2626"), ("pressed", "#b91c1c")])
        
        # Controlli moderni
        style.configure("TCombobox", 
                       font=("Segoe UI", 10),
                       fieldbackground="#ffffff",
                       borderwidth=2,
                       relief="solid",
                       padding=(10, 6))
        
        style.configure("TEntry", 
                       font=("Segoe UI", 10),
                       fieldbackground="#ffffff",
                       borderwidth=2,
                       relief="solid",
                       padding=(10, 6))
        
        style.configure("TSpinbox", 
                       font=("Segoe UI", 10),
                       fieldbackground="#ffffff",
                       borderwidth=2,
                       relief="solid",
                       padding=(10, 6))
        
        # Treeview moderna con design a righe alternate
        style.configure("Treeview.Heading", 
                       font=("Segoe UI Semibold", 11),
                       background="#e5e7eb",
                       foreground="#111827",
                       borderwidth=0,
                       relief="flat",
                       padding=(8, 6))
        style.configure("Treeview", 
                       rowheight=32, 
                       font=("Segoe UI", 10),
                       background="#ffffff",
                       fieldbackground="#ffffff",
                       borderwidth=0)
        style.map("Treeview",
                 background=[("selected", "#dbeafe")],
                 foreground=[("selected", "#1e40af")])
        
        # Separatori e bordi
        style.configure("TSeparator", background="#d1d5db")
        
        # Frame per sezioni
        style.configure("Section.TLabelframe", 
                       background="#f9fafb",
                       borderwidth=1,
                       relief="solid")
        style.configure("Section.TLabelframe.Label",
                       background="#f9fafb",
                       foreground="#374151",
                       font=("Segoe UI Semibold", 13))

    def _build_layout(self) -> None:
        # Root container con sfondo scuro
        root = ttk.Frame(self, style="Root.TFrame", padding=0)
        root.pack(fill="both", expand=True)

        # Header scuro moderno
        header = ttk.Frame(root, style="Header.TFrame", padding=(24, 20))
        header.pack(fill="x", pady=(0, 0))

        # Titolo principale prominente
        title_frame = ttk.Frame(header, style="Header.TFrame")
        title_frame.pack(anchor="w")
        ttk.Label(title_frame, text="⚽", style="Title.TLabel").pack(side="left", padx=(0, 12))
        ttk.Label(title_frame, text="Fantacalcio Draft Assistant", style="Title.TLabel").pack(side="left")
        
        # Sottotitolo
        ttk.Label(header, text="Analizza, confronta e seleziona i migliori giocatori per il tuo draft", 
                 style="Subtitle.TLabel").pack(anchor="w", pady=(8, 0))

        # Barra di stato
        self.status_var = tk.StringVar()
        status_frame = ttk.Frame(header, style="Header.TFrame")
        status_frame.pack(fill="x", pady=(16, 0))
        ttk.Label(status_frame, textvariable=self.status_var, style="Status.TLabel").pack(anchor="w")

        # Contenitore principale con padding
        main_container = ttk.Frame(root, style="Root.TFrame", padding=(20, 16))
        main_container.pack(fill="both", expand=True)

        # Barra degli strumenti organizzata in sezioni
        self._build_toolbar(main_container)

        # Separatore
        ttk.Separator(main_container, orient="horizontal").pack(fill="x", pady=(20, 20))

        # Area contenuto principale
        content = ttk.Panedwindow(main_container, orient="horizontal")
        content.pack(fill="both", expand=True)

        # Pannello sinistro - Tabella giocatori
        left_panel = ttk.LabelFrame(content, text=" 📊 Classifica Giocatori ", style="Card.TLabelframe", padding=16)
        self._build_player_table(left_panel)

        # Pannello destro - Dettagli giocatore
        right_panel = ttk.LabelFrame(content, text=" 👤 Dettagli Giocatore ", style="Card.TLabelframe", padding=16)
        self._build_player_details(right_panel)

        content.add(left_panel, weight=3)
        content.add(right_panel, weight=1)

    def _build_toolbar(self, parent) -> None:
        """Costruisce la barra degli strumenti organizzata in sezioni"""
        toolbar = ttk.Frame(parent, style="Panel.TFrame")
        toolbar.pack(fill="x", pady=(0, 0))

        # Sezione Azioni Principali
        actions_frame = ttk.LabelFrame(toolbar, text=" 🔧 Azioni ", style="Section.TLabelframe", padding=(12, 8))
        actions_frame.pack(side="left", padx=(0, 16), pady=8)
        
        ttk.Button(actions_frame, text="📂 Apri Dati", command=self.choose_csv, style="Primary.TButton").pack(side="left", padx=(0, 8))
        ttk.Button(actions_frame, text="🔍 Verifica Errori", command=self.show_role_errors, style="Secondary.TButton").pack(side="left", padx=(0, 8))
        ttk.Button(actions_frame, text="🔄 Reset Filtri", command=self.reset_filters, style="Danger.TButton").pack(side="left")

        # Sezione Filtri Base
        filters_frame = ttk.LabelFrame(toolbar, text=" 🎯 Filtri Base ", style="Section.TLabelframe", padding=(12, 8))
        filters_frame.pack(side="left", padx=(0, 16), pady=8)
        
        # Riga 1: Stagione, Ruolo, Squadra
        ttk.Label(filters_frame, text="Stagione", style="App.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=(0, 4))
        self.season_combo = ttk.Combobox(filters_frame, textvariable=self.season_var, state="readonly", width=12)
        self.season_combo.grid(row=1, column=0, sticky="ew", padx=(0, 8))
        self.season_combo.bind("<<ComboboxSelected>>", lambda _event: self.refresh_view())

        ttk.Label(filters_frame, text="Ruolo", style="App.TLabel").grid(row=0, column=1, sticky="w", padx=(0, 8), pady=(0, 4))
        self.role_combo = ttk.Combobox(filters_frame, textvariable=self.role_var, state="readonly", width=8)
        self.role_combo.grid(row=1, column=1, sticky="ew", padx=(0, 8))
        self.role_combo.bind("<<ComboboxSelected>>", lambda _event: self._update_search_results())

        ttk.Label(filters_frame, text="Squadra", style="App.TLabel").grid(row=0, column=2, sticky="w", padx=0, pady=(0, 4))
        self.team_combo = ttk.Combobox(filters_frame, textvariable=self.team_var, state="readonly", width=12)
        self.team_combo.grid(row=1, column=2, sticky="ew")
        self.team_combo.bind("<<ComboboxSelected>>", lambda _event: self._update_search_results())

        # Sezione Ordinamento e Ricerca
        search_frame = ttk.LabelFrame(toolbar, text=" 🔎 Ricerca & Ordinamento ", style="Section.TLabelframe", padding=(12, 8))
        search_frame.pack(side="left", padx=(0, 16), pady=8)
        
        # Riga 1: Statistica principale, Cerca giocatore
        ttk.Label(search_frame, text="Ordina per", style="App.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=(0, 4))
        metric_values = [f"{STAT_LABELS[key]} ({key})" for key in DISPLAY_METRICS]
        self.metric_combo = ttk.Combobox(search_frame, values=metric_values, state="readonly", width=16)
        self.metric_combo.current(0)
        self.metric_combo.grid(row=1, column=0, sticky="ew", padx=(0, 8))
        self.metric_combo.bind("<<ComboboxSelected>>", self._on_metric_changed)

        ttk.Label(search_frame, text="Cerca giocatore", style="App.TLabel").grid(row=0, column=1, sticky="w", padx=(0, 8), pady=(0, 4))
        search_entry = ttk.Entry(search_frame, textvariable=self.player_var, width=16)
        search_entry.grid(row=1, column=1, sticky="ew", padx=(0, 8))
        search_entry.bind("<KeyRelease>", lambda _event: self._debounced_search())

        # Riga 2: Minuti minimi, Top da mostrare
        ttk.Label(search_frame, text="Minuti minimi", style="App.TLabel").grid(row=2, column=0, sticky="w", padx=(0, 8), pady=(8, 4))
        self.minutes_spin = ttk.Spinbox(search_frame, from_=0, to=5000, increment=90, textvariable=self.min_minutes_var, width=8)
        self.minutes_spin.grid(row=3, column=0, sticky="ew", padx=(0, 8))
        self.minutes_spin.bind("<KeyRelease>", lambda _event: self._update_search_results())
        self.minutes_spin.bind("<FocusOut>", lambda _event: self._update_search_results())

        ttk.Label(search_frame, text="Top da mostrare", style="App.TLabel").grid(row=2, column=1, sticky="w", padx=0, pady=(8, 4))
        self.top_spin = ttk.Spinbox(search_frame, from_=5, to=500, increment=1, textvariable=self.top_n_var, width=8)
        self.top_spin.grid(row=3, column=1, sticky="ew")
        self.top_spin.bind("<KeyRelease>", lambda _event: self._update_search_results())
        self.top_spin.bind("<FocusOut>", lambda _event: self._update_search_results())

    def _build_player_table(self, parent) -> None:
        """Costruisce la tabella dei giocatori"""
        table_frame = ttk.Frame(parent, style="Panel.TFrame")
        table_frame.pack(fill="both", expand=True)
        
        self.tree = ttk.Treeview(
            table_frame,
            columns=("rank", "player", "team", "role", "minutes", "rating", "metric", "label"),
            show="headings",
            selectmode="browse",
        )
        self.tree.heading("rank", text="#", anchor="center")
        self.tree.heading("player", text="Giocatore", anchor="w")
        self.tree.heading("team", text="Squadra", anchor="w")
        self.tree.heading("role", text="Ruolo", anchor="center")
        self.tree.heading("minutes", text="Minuti", anchor="center")
        self.tree.heading("rating", text="Rating", anchor="center")
        self.tree.heading("metric", text="Metrica", anchor="center")
        self.tree.heading("label", text="Etichetta", anchor="center")
        
        self.tree.column("rank", width=50, anchor="center")
        self.tree.column("player", width=150, anchor="w")
        self.tree.column("team", width=120, anchor="w")
        self.tree.column("role", width=60, anchor="center")
        self.tree.column("minutes", width=80, anchor="center")
        self.tree.column("rating", width=70, anchor="center")
        self.tree.column("metric", width=100, anchor="center")
        self.tree.column("label", width=120, anchor="center")
        
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        self.tree.bind("<<TreeviewSelect>>", self._on_player_selected)

    def _build_player_details(self, parent) -> None:
        """Costruisce il pannello dei dettagli del giocatore"""
        self.details_text = tk.Text(parent, wrap="word", state="disabled",
                                   font=("Segoe UI", 10), bg="#f8fafc", fg="#374151",
                                   padx=8, pady=8, relief="flat", borderwidth=0)
        scrollbar = ttk.Scrollbar(parent, orient="vertical", command=self.details_text.yview)
        self.details_text.configure(yscrollcommand=scrollbar.set)

        self.details_text.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def choose_csv(self) -> None:
        selected_file = filedialog.askopenfilename(
            title="Seleziona il CSV delle statistiche",
            filetypes=[("Dataset supportati", "*.csv;*.xlsx;*.xls"), ("CSV files", "*.csv"), ("Excel files", "*.xlsx;*.xls"), ("All files", "*.*")],
            initialdir=str(self.current_csv.parent),
        )
        if not selected_file:
            return
        self.load_dataset(selected_file)

    def load_dataset(self, csv_path: str | Path) -> None:
        try:
            # Risolvi il percorso in modo assoluto
            csv_path = Path(csv_path).resolve()
            self.current_csv = csv_path
            # Carica tutti i file Excel nella cartella data
            data_dir = self.current_csv.parent
            excel_files = sorted(list(data_dir.glob("SerieA_*.xlsx")) + list(data_dir.glob("SerieA_*.xls")))
            if not excel_files:
                excel_files = [self.current_csv]
            self.raw_data = load_stats(excel_files)
            # Reset cache quando si caricano nuovi dati
            self.all_ceduti_cache.clear()
            self.last_season_processed = None
            # Non applicare Fantalab qui, lo facciamo in refresh_view per stagione
        except Exception as exc:
            messagebox.showerror("Errore caricamento", f"Impossibile caricare il CSV:\n{exc}")
            return

        from .analyzer import get_seasons
        seasons = ["Tutto lo storico", *get_seasons(self.raw_data)]
        self.season_combo["values"] = seasons
        self.role_combo["values"] = ["Tutti"]
        self.team_combo["values"] = ["Tutte"]
        self.role_var.set("Tutti")
        self.team_var.set("Tutte")
        self.player_var.set("")
        self.min_minutes_var.set(0)
        self.top_n_var.set(100)
        self.status_var.set(f"Dataset caricato: {self.current_csv}")
        self.refresh_view()

    def _debounced_search(self) -> None:
        """Debounced search per evitare chiamate troppo frequenti"""
        if self.search_debounce_timer:
            self.search_debounce_timer.cancel()
        self.search_debounce_timer = threading.Timer(self.search_debounce_delay / 1000, self._update_search_results)
        self.search_debounce_timer.start()

    def _update_search_results(self) -> None:
        """Aggiorna solo i risultati di ricerca senza ricalcolare tutto"""
        if not self.all_summaries:
            return
            
        role = "" if self.role_var.get() == "Tutti" else self.role_var.get()
        team = "" if self.team_var.get() == "Tutte" else self.team_var.get()
        metric = self.metric_var.get()
        
        try:
            min_minutes = self._safe_int(self.minutes_spin.get(), default=0)
            top_n = max(1, self._safe_int(self.top_spin.get(), default=12))
        except:
            min_minutes = self._safe_int(self.min_minutes_var.get(), default=0)
            top_n = max(1, self._safe_int(self.top_n_var.get(), default=12))

        filtered = filter_summaries(
            self.all_summaries,
            role=role,
            team=team,
            player_query=self.player_var.get(),
            min_minutes=min_minutes,
        )
        self.filtered_summaries = sort_summaries(filtered, metric)
        self._populate_table(metric, top_n)
        
        # Aggiorna status bar
        self.status_var.set(
            f"{len(self.filtered_summaries)} giocatori trovati | ordinamento: {STAT_LABELS.get(metric, metric)} | file: {self.current_csv.name}"
        )
        
        self._ensure_selected_player()
        self._render_detail()

    def refresh_view(self) -> None:
        """Ricarica tutto quando cambia stagione o dati"""
        if not self.raw_data:
            return

        season = self.season_var.get()
        
        # Ricalcola solo se è cambiata la stagione
        if season != self.last_season_processed:
            self._recalculate_summaries(season)
            self.last_season_processed = season
        
        # Aggiorna la vista con i filtri correnti
        self._update_search_results()

    def _recalculate_summaries(self, season: str) -> None:
        """Ricalcola summaries, ceduti e Fantalab solo quando necessario"""
        seasons_filter = None if season == "Tutto lo storico" else {season}
        self.all_summaries = summarize_players(self.raw_data, min_minutes=0, seasons_filter=seasons_filter)
        
        data_dir = self.current_csv.parent
        
        # Carica ceduti da TUTTI i file Fantalab disponibili (esclusione globale) - cache per performance
        if not self.all_ceduti_cache:
            for fantalab_file in sorted(data_dir.glob("Quotazioni_Fantacalcio_Stagione_*.xlsx")):
                ceduti_year = load_fantalab_ceduti(fantalab_file)
                self.all_ceduti_cache.update(ceduti_year)
        
        # SEMPRE filtra i ceduti globalmente, indipendentemente dalla stagione
        if self.all_ceduti_cache:
            self.all_summaries = [
                s for s in self.all_summaries
                if not self._is_player_ceduto(s.player_name, self.all_ceduti_cache)
            ]
        
        # Applica Fantalab per la stagione selezionata (arricchimento dati)
        if season == "Tutto lo storico":
            fantalab_path = data_dir / "Quotazioni_Fantacalcio_Stagione_2025_26.xlsx"
        else:
            year_start = season.split('-')[0]
            fantalab_path = data_dir / f"Quotazioni_Fantacalcio_Stagione_{year_start}_{year_start[2:]}{int(year_start[2:])+1}.xlsx"
        
        if fantalab_path.exists():
            fantalab_records = load_fantalab_roles(fantalab_path)
            # Non filtrare ceduti qui, già fatto globalmente
            self.all_summaries = enrich_with_fantalab(self.all_summaries, fantalab_records, None, filter_ceduti=False)
        
        # Aggiorna combo ruoli e squadre dopo Fantalab
        roles = ["Tutti", *get_roles(self.all_summaries)]
        teams = ["Tutte", *get_teams(self.all_summaries)]
        self.role_combo["values"] = roles
        self.team_combo["values"] = teams

    def reset_filters(self) -> None:
        # Cancella eventuali timer di ricerca in corso
        if self.search_debounce_timer:
            self.search_debounce_timer.cancel()
            self.search_debounce_timer = None
            
        self.season_var.set("Tutto lo storico")
        self.role_var.set("Tutti")
        self.team_var.set("Tutte")
        self.metric_var.set("overall_rating")
        self.metric_combo.current(0)
        self.player_var.set("")
        self.min_minutes_var.set(0)
        self.top_n_var.set(100)
        self.refresh_view()

    def show_role_errors(self) -> None:
        """Mostra finestra con giocatori che hanno ruoli potenzialmente sballati"""
        if not self.all_summaries:
            messagebox.showwarning("Nessun dato", "Carica prima i dati dei giocatori.")
            return

        # Rileva errori di ruolo
        errors = detect_role_errors(self.all_summaries)
        
        # Crea finestra per mostrare gli errori
        error_window = tk.Toplevel(self)
        error_window.title("Verifica Errori Sistema - Ruoli Sballati")
        error_window.geometry("900x500")
        error_window.transient(self)
        error_window.grab_set()

        # Frame principale
        main_frame = ttk.Frame(error_window, padding=10)
        main_frame.pack(fill="both", expand=True)

        # Titolo e info
        title_label = ttk.Label(main_frame, text="Giocatori con Ruoli Potenzialmente Sballati", 
                                font=("Segoe UI", 12, "bold"))
        title_label.pack(pady=(0, 10))

        info_label = ttk.Label(main_frame, text=f"Trovati {len(errors)} giocatori con discrepanze significative tra ruolo FantaLab e statistiche di gioco",
                               font=("Segoe UI", 9))
        info_label.pack(pady=(0, 10))

        # Treeview per gli errori
        columns = ("Giocatore", "Squadra", "Ruolo FantaLab", "Ruolo FBref", "Tipo Errore", "Severità", "Goal/90", "Cross/90", "Interc/90")
        tree = ttk.Treeview(main_frame, columns=columns, show="headings", height=15)

        # Configura colonne
        tree.heading("Giocatore", text="Giocatore")
        tree.heading("Squadra", text="Squadra")
        tree.heading("Ruolo FantaLab", text="Ruolo FantaLab")
        tree.heading("Ruolo FBref", text="Ruolo FBref")
        tree.heading("Tipo Errore", text="Tipo Errore")
        tree.heading("Severità", text="Severità")
        tree.heading("Goal/90", text="Goal/90")
        tree.heading("Cross/90", text="Cross/90")
        tree.heading("Interc/90", text="Interc/90")

        # Larghezze colonne
        tree.column("Giocatore", width=150)
        tree.column("Squadra", width=100)
        tree.column("Ruolo FantaLab", width=100)
        tree.column("Ruolo FBref", width=100)
        tree.column("Tipo Errore", width=200)
        tree.column("Severità", width=80)
        tree.column("Goal/90", width=70)
        tree.column("Cross/90", width=70)
        tree.column("Interc/90", width=70)

        # Scrollbar
        scrollbar = ttk.Scrollbar(main_frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)

        # Pack tree e scrollbar
        tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Popola la tabella
        for error in errors:
            tree.insert("", "end", values=(
                error["player"],
                error["team"],
                error["fantalab_role"],
                error["fbref_role"],
                error["error_type"],
                error["severity"].upper(),
                f"{error['evidence']['goals_90']:.2f}",
                f"{error['evidence']['crosses_90']:.2f}",
                f"{error['evidence']['interceptions_90']:.2f}"
            ), tags=(error["severity"],))

        # Colora per severità
        tree.tag_configure("high", background="#ffcccc")
        tree.tag_configure("medium", background="#fff3cd")
        tree.tag_configure("low", background="#fff9c4")

        # Pulsante chiusura
        close_btn = ttk.Button(main_frame, text="Chiudi", command=error_window.destroy)
        close_btn.pack(pady=(10, 0))

        # Messaggio se non ci sono errori
        if not errors:
            no_errors_label = ttk.Label(main_frame, text="Nessun errore significativo rilevato!", 
                                        font=("Segoe UI", 10, "bold"), foreground="green")
            no_errors_label.pack(pady=20)

    def _populate_table(self, metric: str, top_n: int) -> None:
        self.tree.delete(*self.tree.get_children())
        selected = self.filtered_summaries[:top_n]
        for rank, summary in enumerate(selected, start=1):
            self.tree.insert(
                "",
                "end",
                iid=self._player_key(summary),
                values=(
                    rank,
                    summary.player_name,
                    summary.team,
                    summary.role,
                    summary.total_minutes,
                    f"{summary.overall_rating:.1f}",
                    format_metric(metric, metric_value(summary, metric)),
                    summary.rating_label,
                ),
            )

    def _is_player_ceduto(self, player_name: str, ceduti_names: set[str]) -> bool:
        """Verifica se un giocatore è in lista ceduti (per nome completo o cognome)"""
        from .analyzer import normalize_player_name
        
        # Check nome completo
        normalized = normalize_player_name(player_name)
        if normalized in ceduti_names:
            return True
        
        # Check cognome (ultimo token)
        parts = player_name.split()
        if len(parts) > 1:
            surname = normalize_player_name(parts[-1])
            if surname in ceduti_names:
                return True
        
        return False

    def _ensure_selected_player(self) -> None:
        available_keys = {self._player_key(summary) for summary in self.filtered_summaries}
        if self.selected_player and self._player_key(self.selected_player) in available_keys:
            key = self._player_key(self.selected_player)
            if self.tree.exists(key):
                self.tree.selection_set(key)
                self.tree.focus(key)
            return

        self.selected_player = self.filtered_summaries[0] if self.filtered_summaries else None
        if self.selected_player and self.tree.exists(self._player_key(self.selected_player)):
            key = self._player_key(self.selected_player)
            self.tree.selection_set(key)
            self.tree.focus(key)

    def _render_detail(self) -> None:
        self.details_text.configure(state="normal")
        self.details_text.delete("1.0", "end")
        if not self.selected_player:
            self.details_text.insert("1.0", "Nessun giocatore disponibile con i filtri selezionati.")
            self.details_text.configure(state="disabled")
            return

        quick_lines = [f"{label}: {value}" for label, value in build_quick_profile(self.selected_player)]
        profile_lines = [f"{label}: {value}" for label, value in build_player_profile(self.selected_player)]
        description = build_player_description(self.selected_player)

        sections = [
            "📊 Sintesi Rapida",
            "\n".join(quick_lines),
            "",
            "🎯 Descrizione per l'Asta",
            description,
            "",
            "📈 Dettaglio Statistiche",
            "\n".join(profile_lines),
        ]
        self.details_text.insert("1.0", "\n".join(sections))
        self.details_text.configure(state="disabled")

    
    def _on_player_selected(self, _event: object) -> None:
        selection = self.tree.selection()
        if not selection:
            return

        key = selection[0]
        for summary in self.filtered_summaries:
            if self._player_key(summary) == key:
                self.selected_player = summary
                break

        self._render_detail()

    def _on_metric_changed(self, _event: object) -> None:
        selection = self.metric_combo.get()
        metric_key = selection.split("(")[-1].rstrip(")")
        self.metric_var.set(metric_key)
        self.refresh_view()

    @staticmethod
    def _safe_int(value: object, default: int) -> int:
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _player_key(summary: PlayerSummary) -> str:
        return f"{summary.player_name}|{summary.team}|{summary.role}"


def run_app(default_csv: str | Path) -> None:
    app = FantacalcioApp(default_csv=default_csv)
    app.mainloop()
