from __future__ import annotations

import sys
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
import tkinter as tk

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
        self.all_summaries: list[PlayerSummary] = []
        self.filtered_summaries: list[PlayerSummary] = []
        self.selected_player: PlayerSummary | None = None

        self.role_var = tk.StringVar(value="Tutti")
        self.team_var = tk.StringVar(value="Tutte")
        self.metric_var = tk.StringVar(value="overall_rating")
        self.player_var = tk.StringVar()
        self.min_minutes_var = tk.IntVar(value=0)  # Disattivato di default
        self.top_n_var = tk.IntVar(value=100)  # Mostra più giocatori di default
        self.status_var = tk.StringVar(value="Caricamento dati...")

        self._setup_style()
        self._build_layout()
        self.load_dataset(self.default_csv)

    def _setup_style(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Root.TFrame", background="#f5f1e8")
        style.configure("Panel.TFrame", background="#fffaf1")
        style.configure("Card.TLabelframe", background="#fffaf1", borderwidth=1)
        style.configure("Card.TLabelframe.Label", background="#fffaf1", foreground="#243119", font=("Segoe UI Semibold", 11))
        style.configure("App.TLabel", background="#fffaf1", foreground="#1e2930", font=("Segoe UI", 10))
        style.configure("Heading.TLabel", background="#f5f1e8", foreground="#1a2a16", font=("Segoe UI Semibold", 20))
        style.configure("Status.TLabel", background="#f5f1e8", foreground="#455449", font=("Segoe UI", 9))
        style.configure("Accent.TButton", font=("Segoe UI Semibold", 10))
        style.configure("Treeview.Heading", font=("Segoe UI Semibold", 10))
        style.configure("Treeview", rowheight=26, font=("Segoe UI", 9))

    def _build_layout(self) -> None:
        root = ttk.Frame(self, style="Root.TFrame", padding=14)
        root.pack(fill="both", expand=True)

        header = ttk.Frame(root, style="Root.TFrame")
        header.pack(fill="x", pady=(0, 10))
        ttk.Label(header, text="Fantacalcio Draft Assistant", style="Heading.TLabel").pack(anchor="w")
        ttk.Label(
            header,
            text="Classifiche, filtri avanzati e lettura grafica delle statistiche dei giocatori.",
            style="Status.TLabel",
        ).pack(anchor="w", pady=(2, 0))

        controls = ttk.Frame(root, style="Panel.TFrame", padding=12)
        controls.pack(fill="x", pady=(0, 10))
        for index in range(6):
            controls.columnconfigure(index, weight=1)

        ttk.Button(controls, text="Apri CSV", command=self.choose_csv, style="Accent.TButton").grid(row=0, column=0, sticky="ew", padx=4, pady=4)
        ttk.Button(controls, text="Verifica Errori Sistema", command=self.show_role_errors).grid(row=0, column=1, sticky="ew", padx=4, pady=4)
        ttk.Button(controls, text="Reset Filtri", command=self.reset_filters).grid(row=0, column=2, sticky="ew", padx=4, pady=4)

        ttk.Label(controls, text="Ruolo", style="App.TLabel").grid(row=1, column=0, sticky="w", padx=4, pady=(10, 2))
        self.role_combo = ttk.Combobox(controls, textvariable=self.role_var, state="readonly")
        self.role_combo.grid(row=2, column=0, sticky="ew", padx=4)
        self.role_combo.bind("<<ComboboxSelected>>", lambda _event: self.refresh_view())

        ttk.Label(controls, text="Squadra", style="App.TLabel").grid(row=1, column=1, sticky="w", padx=4, pady=(10, 2))
        self.team_combo = ttk.Combobox(controls, textvariable=self.team_var, state="readonly")
        self.team_combo.grid(row=2, column=1, sticky="ew", padx=4)
        self.team_combo.bind("<<ComboboxSelected>>", lambda _event: self.refresh_view())

        ttk.Label(controls, text="Statistica principale", style="App.TLabel").grid(row=1, column=2, sticky="w", padx=4, pady=(10, 2))
        metric_values = [f"{STAT_LABELS[key]} ({key})" for key in DISPLAY_METRICS]
        self.metric_combo = ttk.Combobox(controls, values=metric_values, state="readonly")
        self.metric_combo.current(0)
        self.metric_combo.grid(row=2, column=2, sticky="ew", padx=4)
        self.metric_combo.bind("<<ComboboxSelected>>", self._on_metric_changed)

        ttk.Label(controls, text="Cerca giocatore", style="App.TLabel").grid(row=1, column=3, sticky="w", padx=4, pady=(10, 2))
        search_entry = ttk.Entry(controls, textvariable=self.player_var)
        search_entry.grid(row=2, column=3, sticky="ew", padx=4)
        search_entry.bind("<KeyRelease>", lambda _event: self.refresh_view())

        ttk.Label(controls, text="Minuti minimi", style="App.TLabel").grid(row=1, column=4, sticky="w", padx=4, pady=(10, 2))
        self.minutes_spin = ttk.Spinbox(controls, from_=0, to=5000, increment=90, textvariable=self.min_minutes_var, width=10)
        self.minutes_spin.grid(row=2, column=4, sticky="ew", padx=4)
        self.minutes_spin.bind("<KeyRelease>", lambda _event: self.refresh_view())
        self.minutes_spin.bind("<FocusOut>", lambda _event: self.refresh_view())

        ttk.Label(controls, text="Top da mostrare", style="App.TLabel").grid(row=1, column=5, sticky="w", padx=4, pady=(10, 2))
        self.top_spin = ttk.Spinbox(controls, from_=5, to=500, increment=1, textvariable=self.top_n_var, width=10)
        self.top_spin.grid(row=2, column=5, sticky="ew", padx=4)
        self.top_spin.bind("<KeyRelease>", lambda _event: self.refresh_view())
        self.top_spin.bind("<FocusOut>", lambda _event: self.refresh_view())

        content = ttk.Panedwindow(root, orient="horizontal")
        content.pack(fill="both", expand=True)

        left_panel = ttk.Frame(content, style="Panel.TFrame", padding=10)
        right_panel = ttk.Frame(content, style="Panel.TFrame", padding=10)
        content.add(left_panel, weight=3)
        content.add(right_panel, weight=1)

        table_frame = ttk.LabelFrame(left_panel, text="Classifica Giocatori", style="Card.TLabelframe", padding=8)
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
        self.tree.column("rank", width=40, anchor="center")
        self.tree.column("player", width=200, anchor="w")
        self.tree.column("team", width=120, anchor="w")
        self.tree.column("role", width=60, anchor="center")
        self.tree.column("minutes", width=80, anchor="center")
        self.tree.column("rating", width=80, anchor="center")
        self.tree.column("metric", width=100, anchor="center")
        self.tree.column("label", width=100, anchor="center")
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        scrollbar.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.bind("<<TreeviewSelect>>", self._on_player_selected)

        detail_frame = ttk.LabelFrame(right_panel, text="Dettagli Giocatore", style="Card.TLabelframe", padding=8)
        detail_frame.pack(fill="both", expand=True)
        self.detail_text = tk.Text(detail_frame, wrap="word", height=25, state="disabled", font=("Segoe UI", 9))
        self.detail_text.pack(fill="both", expand=True)

        footer = ttk.Frame(root, style="Root.TFrame")
        footer.pack(fill="x", pady=(8, 0))
        ttk.Label(footer, textvariable=self.status_var, style="Status.TLabel").pack(anchor="w")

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
            self.current_csv = Path(csv_path)
            raw_data = load_stats(self.current_csv)
            self.all_summaries = summarize_players(raw_data, min_minutes=0)
            
            fantalab_path = self.current_csv.parent / "Quotazioni_Fantacalcio_Stagione_2025_26.xlsx"
            if fantalab_path.exists():
                fantalab_records = load_fantalab_roles(fantalab_path)
                ceduti_names = load_fantalab_ceduti(fantalab_path)
                self.all_summaries = enrich_with_fantalab(self.all_summaries, fantalab_records, ceduti_names)
        except Exception as exc:
            messagebox.showerror("Errore caricamento", f"Impossibile caricare il CSV:\n{exc}")
            return

        roles = ["Tutti", *get_roles(self.all_summaries)]
        teams = ["Tutte", *get_teams(self.all_summaries)]
        self.role_combo["values"] = roles
        self.team_combo["values"] = teams
        self.role_var.set("Tutti")
        self.team_var.set("Tutte")
        self.player_var.set("")
        self.min_minutes_var.set(0)
        self.top_n_var.set(100)
        self.status_var.set(f"Dataset caricato: {self.current_csv}")
        self.refresh_view()

    def refresh_view(self) -> None:
        if not self.all_summaries:
            return

        role = "" if self.role_var.get() == "Tutti" else self.role_var.get()
        team = "" if self.team_var.get() == "Tutte" else self.team_var.get()
        metric = self.metric_var.get()
        
        # Leggi direttamente dagli Spinbox per forzare l'aggiornamento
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
        self._ensure_selected_player()
        self._render_detail()

        self.status_var.set(
            f"{len(self.filtered_summaries)} giocatori trovati | ordinamento: {STAT_LABELS.get(metric, metric)} | file: {self.current_csv.name}"
        )

    def reset_filters(self) -> None:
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
        self.detail_text.configure(state="normal")
        self.detail_text.delete("1.0", "end")
        if not self.selected_player:
            self.detail_text.insert("1.0", "Nessun giocatore disponibile con i filtri selezionati.")
            self.detail_text.configure(state="disabled")
            return

        quick_lines = [f"{label}: {value}" for label, value in build_quick_profile(self.selected_player)]
        profile_lines = [f"{label}: {value}" for label, value in build_player_profile(self.selected_player)]
        description = build_player_description(self.selected_player)

        sections = [
            "Sintesi Rapida",
            "\n".join(quick_lines),
            "",
            "Descrizione per l'Asta",
            description,
            "",
            "Dettaglio Statistiche",
            "\n".join(profile_lines),
        ]
        self.detail_text.insert("1.0", "\n".join(sections))
        self.detail_text.configure(state="disabled")

    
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
