#!/usr/bin/env python3
"""Backtest completo da Estratégia V1.0 em dados CSV históricos.

Aceita CSV no padrão football-data com cabeçalho (Div, Date, Time, HomeTeam,
AwayTeam, FTHG, FTAG, ...), mas também tolera arquivos SEM cabeçalho quando as
colunas seguem a ordem tradicional desse dataset.
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from collections import Counter
from typing import Any, Dict, List, Optional

BACKTEST_CSV = Path("backtest_v1.csv")
ODD_PADRAO = 1.65

LEAGUE_CODE_MAP = {
    "I1": "Serie A",
    "P1": "Primeira Liga",
    "SP1": "La Liga",
}

OUTPUT_FIELDS = [
    "liga",
    "rodada",
    "mandante",
    "visitante",
    "pos_mandante",
    "pos_visitante",
    "placar_final",
    "green_red",
    "padrao_0x1_0x2_1x2",
    "odd_considerada",
    "lucro_prejuizo",
]


@dataclass
class TeamState:
    """Estado acumulado do time antes de cada jogo."""

    team: str
    points: int = 0
    played: int = 0
    wins: int = 0
    draws: int = 0
    losses: int = 0
    goals_for: int = 0
    goals_against: int = 0

    @property
    def points_pct(self) -> float:
        total = self.played * 3
        return self.points / total if total else 0.0

    @property
    def goals_pg(self) -> float:
        return self.goals_for / self.played if self.played else 0.0

    @property
    def losses_pct(self) -> float:
        return self.losses / self.played if self.played else 0.0

    @property
    def goal_diff(self) -> int:
        return self.goals_for - self.goals_against


@dataclass
class MatchRow:
    liga: str
    dt: datetime
    mandante: str
    visitante: str
    gols_mandante: int
    gols_visitante: int
    odd_visitante: float


@dataclass
class BetResult:
    liga: str
    rodada: int
    mandante: str
    visitante: str
    pos_mandante: int
    pos_visitante: int
    placar_final: str
    green_red: str
    padrao: str
    odd_considerada: float
    lucro_prejuizo: float


def _parse_datetime(date_raw: str, time_raw: str) -> datetime:
    for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y %H.%M"):
        try:
            return datetime.strptime(f"{date_raw} {time_raw}", fmt)
        except ValueError:
            continue
    return datetime.strptime(date_raw, "%d/%m/%Y")


def _to_float(text: str) -> Optional[float]:
    try:
        val = float(text.replace(",", "."))
        return val
    except ValueError:
        return None


def _extract_away_odds(named: Dict[str, str], raw: List[str]) -> float:
    """Extrai odd visitante por prioridade em colunas comuns.

    Com cabeçalho: usa AvgA/PSA/B365A/etc.
    Sem cabeçalho: tenta índices clássicos do football-data.
    """
    for key in ("AvgA", "PSA", "B365A", "BFEA", "MaxA", "AvgCA", "PSCA", "B365CA"):
        val = (named.get(key) or "").strip()
        if not val:
            continue
        odd = _to_float(val)
        if odd and odd > 1.01:
            return odd

    # Fallback posicional para linha sem header (ordem football-data clássica).
    for idx in (52, 25, 107, 86):
        if idx < len(raw):
            odd = _to_float(raw[idx].strip())
            if odd and odd > 1.01:
                return odd

    return ODD_PADRAO


def _extract_b365a(named: Dict[str, str], raw: List[str]) -> Optional[float]:
    """Extrai odd de abertura B365A (vitória visitante).

    Com cabeçalho usa campo B365A, sem cabeçalho usa índice posicional clássico.
    """
    if named:
        val = (named.get("B365A") or "").strip()
        odd = _to_float(val) if val else None
        if odd and odd > 1.01:
            return odd

    if len(raw) > 25:
        odd = _to_float(raw[25].strip())
        if odd and odd > 1.01:
            return odd

    return None


def _build_named_row(row: List[str], header_index: Dict[str, int]) -> Dict[str, str]:
    return {k: row[i] if i < len(row) else "" for k, i in header_index.items()}


def _row_has_header(first_row: List[str]) -> bool:
    head = [c.strip() for c in first_row]
    return len(head) >= 7 and head[0] == "Div" and "HomeTeam" in head and "AwayTeam" in head


def carregar_dados(csv_path: Path, season_start_year: Optional[int] = None) -> Dict[str, List[MatchRow]]:
    """Carrega dados do CSV (com ou sem cabeçalho) e normaliza por liga."""
    leagues: Dict[str, List[MatchRow]] = {name: [] for name in LEAGUE_CODE_MAP.values()}

    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        rows = list(reader)

    if not rows:
        return leagues

    header_index: Dict[str, int] = {}
    start = 0
    if _row_has_header(rows[0]):
        header_index = {col.strip(): i for i, col in enumerate(rows[0]) if col.strip()}
        start = 1

    for raw in rows[start:]:
        if not raw:
            continue

        named = _build_named_row(raw, header_index) if header_index else {}

        div = (named.get("Div") if header_index else raw[0]).strip() if raw else ""
        liga = LEAGUE_CODE_MAP.get(div)
        if not liga:
            continue

        date_raw = (named.get("Date") if header_index else (raw[1] if len(raw) > 1 else "")).strip()
        time_raw = (named.get("Time") if header_index else (raw[2] if len(raw) > 2 else "00:00")).strip()
        home = (named.get("HomeTeam") if header_index else (raw[3] if len(raw) > 3 else "")).strip()
        away = (named.get("AwayTeam") if header_index else (raw[4] if len(raw) > 4 else "")).strip()
        fthg = (named.get("FTHG") if header_index else (raw[5] if len(raw) > 5 else "")).strip()
        ftag = (named.get("FTAG") if header_index else (raw[6] if len(raw) > 6 else "")).strip()

        if not (date_raw and home and away and fthg and ftag):
            continue

        dt = _parse_datetime(date_raw, time_raw or "00:00")
        if season_start_year is not None:
            season_end = season_start_year + 1
            valid = (
                (dt.year == season_start_year and dt.month >= 7)
                or (dt.year == season_end and dt.month <= 6)
            )
            if not valid:
                continue

        leagues[liga].append(
            MatchRow(
                liga=liga,
                dt=dt,
                mandante=home,
                visitante=away,
                gols_mandante=int(float(fthg)),
                gols_visitante=int(float(ftag)),
                odd_visitante=_extract_away_odds(named, raw),
            )
        )

    for liga in leagues:
        leagues[liga].sort(key=lambda m: m.dt)

    return leagues


def analisar_visitante_b365a(csv_path: Path, season_start_year: Optional[int] = None) -> str:
    """Filtra jogos com B365A <= 1.70 e resume desempenho do visitante."""
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))

    if not rows:
        return "Arquivo vazio."

    header_index: Dict[str, int] = {}
    start = 0
    if _row_has_header(rows[0]):
        header_index = {col.strip(): i for i, col in enumerate(rows[0]) if col.strip()}
        start = 1

    total = 0
    away_wins = 0
    draws = 0
    away_losses = 0
    placares = Counter()

    for raw in rows[start:]:
        if not raw:
            continue
        named = _build_named_row(raw, header_index) if header_index else {}

        date_raw = (named.get("Date") if header_index else (raw[1] if len(raw) > 1 else "")).strip()
        time_raw = (named.get("Time") if header_index else (raw[2] if len(raw) > 2 else "00:00")).strip()
        fthg = (named.get("FTHG") if header_index else (raw[5] if len(raw) > 5 else "")).strip()
        ftag = (named.get("FTAG") if header_index else (raw[6] if len(raw) > 6 else "")).strip()

        if not (date_raw and fthg and ftag):
            continue

        dt = _parse_datetime(date_raw, time_raw or "00:00")
        if season_start_year is not None:
            season_end = season_start_year + 1
            valid = (
                (dt.year == season_start_year and dt.month >= 7)
                or (dt.year == season_end and dt.month <= 6)
            )
            if not valid:
                continue

        b365a = _extract_b365a(named, raw)
        if b365a is None or b365a > 1.70:
            continue

        hg = int(float(fthg))
        ag = int(float(ftag))

        total += 1
        if ag > hg:
            away_wins += 1
        elif ag == hg:
            draws += 1
        else:
            away_losses += 1
        placares[f"{hg}x{ag}"] += 1

    hit_pct = (away_wins / total * 100.0) if total else 0.0
    comuns = placares.most_common(8)

    lines = [
        "=== FILTRO B365A <= 1.70 (VISITANTE) ===",
        f"Total de jogos encontrados: {total}",
        f"Vitórias do visitante: {away_wins}",
        f"Empates: {draws}",
        f"Derrotas do visitante: {away_losses}",
        f"Percentual de acerto (vitórias/total): {hit_pct:.2f}%",
        "Placares mais comuns:",
    ]
    if comuns:
        for placar, qtd in comuns:
            lines.append(f"- {placar}: {qtd}")
    else:
        lines.append("- Nenhum jogo no filtro.")

    return "\n".join(lines)


def _positions(states: Dict[str, TeamState]) -> Dict[str, int]:
    ranking = sorted(
        states.values(),
        key=lambda t: (t.points, t.goal_diff, t.goals_for, t.team),
        reverse=True,
    )
    return {team.team: i + 1 for i, team in enumerate(ranking)}


def _apply_result(states: Dict[str, TeamState], m: MatchRow) -> None:
    home = states[m.mandante]
    away = states[m.visitante]
    hg, ag = m.gols_mandante, m.gols_visitante

    home.played += 1
    away.played += 1
    home.goals_for += hg
    home.goals_against += ag
    away.goals_for += ag
    away.goals_against += hg

    if hg > ag:
        home.wins += 1
        away.losses += 1
        home.points += 3
    elif ag > hg:
        away.wins += 1
        home.losses += 1
        away.points += 3
    else:
        home.draws += 1
        away.draws += 1
        home.points += 1
        away.points += 1


def _padrao_placar(hg: int, ag: int) -> str:
    return "SIM" if (hg, ag) in {(0, 1), (0, 2), (1, 2)} else "NAO"


def aplicar_estrategia(leagues_data: Dict[str, List[MatchRow]]) -> List[BetResult]:
    """Aplica critérios V1.0 usando estado pré-jogo."""
    selected: List[BetResult] = []

    for liga, matches in leagues_data.items():
        if not matches:
            continue

        states: Dict[str, TeamState] = {}
        for m in matches:
            states.setdefault(m.mandante, TeamState(m.mandante))
            states.setdefault(m.visitante, TeamState(m.visitante))

        for m in matches:
            home = states[m.mandante]
            away = states[m.visitante]
            positions = _positions(states)
            league_size = len(states)
            pos_home = positions.get(m.mandante, league_size)
            pos_away = positions.get(m.visitante, league_size)
            rodada = max(home.played, away.played) + 1

            cond_visitante = (
                pos_away <= 3
                and away.points_pct >= 0.65
                and away.goals_pg >= 1.7
                and away.losses <= 2
            )
            cond_mandante = (
                pos_home >= (league_size - 4 + 1)
                and home.goals_pg < 1.0
                and home.losses_pct >= 0.60
            )

            if cond_visitante and cond_mandante:
                green_red = "GREEN" if m.gols_visitante > m.gols_mandante else "RED"
                lucro = (m.odd_visitante - 1.0) if green_red == "GREEN" else -1.0
                selected.append(
                    BetResult(
                        liga=liga,
                        rodada=rodada,
                        mandante=m.mandante,
                        visitante=m.visitante,
                        pos_mandante=pos_home,
                        pos_visitante=pos_away,
                        placar_final=f"{m.gols_mandante}x{m.gols_visitante}",
                        green_red=green_red,
                        padrao=_padrao_placar(m.gols_mandante, m.gols_visitante),
                        odd_considerada=m.odd_visitante,
                        lucro_prejuizo=lucro,
                    )
                )

            _apply_result(states, m)

    return selected


def calcular_resultados(selected: List[BetResult]) -> Dict[str, Any]:
    total = len(selected)
    greens = sum(1 for s in selected if s.green_red == "GREEN")
    reds = sum(1 for s in selected if s.green_red == "RED")
    lucro = sum(s.lucro_prejuizo for s in selected)
    acerto_pct = (greens / total * 100.0) if total else 0.0
    roi_pct = (lucro / total * 100.0) if total else 0.0

    streak = 0
    max_streak = 0
    for s in selected:
        if s.green_red == "RED":
            streak += 1
            max_streak = max(max_streak, streak)
        else:
            streak = 0

    pattern_counts = {"0x1": 0, "0x2": 0, "1x2": 0}
    for s in selected:
        if s.placar_final in pattern_counts:
            pattern_counts[s.placar_final] += 1

    by_league: Dict[str, Dict[str, Any]] = {}
    for s in selected:
        st = by_league.setdefault(s.liga, {"total": 0, "greens": 0, "reds": 0, "lucro": 0.0, "padrao": 0})
        st["total"] += 1
        st["greens"] += 1 if s.green_red == "GREEN" else 0
        st["reds"] += 1 if s.green_red == "RED" else 0
        st["lucro"] += s.lucro_prejuizo
        st["padrao"] += 1 if s.padrao == "SIM" else 0

    for st in by_league.values():
        n = st["total"]
        st["acerto_pct"] = (st["greens"] / n * 100.0) if n else 0.0
        st["roi_pct"] = (st["lucro"] / n * 100.0) if n else 0.0
        st["padrao_pct"] = (st["padrao"] / n * 100.0) if n else 0.0

    return {
        "total": total,
        "greens": greens,
        "reds": reds,
        "acerto_pct": acerto_pct,
        "roi_pct": roi_pct,
        "lucro_total": lucro,
        "drawdown_seq": max_streak,
        "pattern_counts": pattern_counts,
        "by_league": by_league,
    }


def _save_csv(path: Path, selected: List[BetResult]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_FIELDS)
        writer.writeheader()
        for s in selected:
            writer.writerow(
                {
                    "liga": s.liga,
                    "rodada": s.rodada,
                    "mandante": s.mandante,
                    "visitante": s.visitante,
                    "pos_mandante": s.pos_mandante,
                    "pos_visitante": s.pos_visitante,
                    "placar_final": s.placar_final,
                    "green_red": s.green_red,
                    "padrao_0x1_0x2_1x2": s.padrao,
                    "odd_considerada": f"{s.odd_considerada:.2f}",
                    "lucro_prejuizo": f"{s.lucro_prejuizo:.2f}",
                }
            )


def gerar_relatorio(selected: List[BetResult], summary: Dict[str, Any]) -> str:
    total = summary["total"]
    padrao_total = sum(summary["pattern_counts"].values())
    padrao_pct = (padrao_total / total * 100.0) if total else 0.0

    lines = [
        "=== RELATÓRIO FINAL - BACKTEST V1.0 ===",
        f"Total de jogos selecionados: {summary['total']}",
        f"Total de Greens: {summary['greens']}",
        f"Total de Reds: {summary['reds']}",
        f"Percentual de acerto: {summary['acerto_pct']:.2f}%",
        f"ROI (%): {summary['roi_pct']:.2f}%",
        f"Lucro acumulado: {summary['lucro_total']:.2f}u",
        f"Maior sequência de perdas (drawdown): {summary['drawdown_seq']}",
        "",
        "Padrão esperado (0x1 / 0x2 / 1x2):",
        f"- 0x1: {summary['pattern_counts']['0x1']}",
        f"- 0x2: {summary['pattern_counts']['0x2']}",
        f"- 1x2: {summary['pattern_counts']['1x2']}",
        f"- Percentual total dentro do padrão: {padrao_pct:.2f}%",
        "",
        "Estatísticas por liga:",
    ]

    for liga, st in summary["by_league"].items():
        lines.append(
            f"- {liga}: jogos={st['total']}, greens={st['greens']}, reds={st['reds']}, "
            f"acerto={st['acerto_pct']:.2f}%, ROI={st['roi_pct']:.2f}%, "
            f"lucro={st['lucro']:.2f}u, padrão={st['padrao_pct']:.2f}%"
        )

    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Backtest completo da Estratégia V1.0")
    parser.add_argument("--csv-input", type=Path, required=True)
    parser.add_argument("--season-start-year", type=int, help="Ex.: 2025 para temporada 2025/26")
    parser.add_argument("--output-csv", type=Path, default=BACKTEST_CSV)
    parser.add_argument(
        "--modo",
        choices=["backtest", "filtro-b365a"],
        default="backtest",
        help="backtest completo ou apenas análise de jogos com B365A <= 1.70",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()

    if not args.csv_input.exists():
        raise SystemExit(f"Arquivo de entrada não encontrado: {args.csv_input}")

    if args.modo == "filtro-b365a":
        print(analisar_visitante_b365a(args.csv_input, args.season_start_year))
        return

    data = carregar_dados(args.csv_input, args.season_start_year)
    selected = aplicar_estrategia(data)
    _save_csv(args.output_csv, selected)
    summary = calcular_resultados(selected)
    print(gerar_relatorio(selected, summary))
    print(f"\nArquivo salvo: {args.output_csv}")


if __name__ == "__main__":
    main()
