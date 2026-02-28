# Backtest Completo da Estratégia V1.0

Este projeto executa backtest nas ligas:
- Serie A (`I1`)
- Primeira Liga (`P1`)
- La Liga (`SP1`)

## Entrada de dados
O script lê CSV histórico no estilo football-data e suporta:
1. **Com cabeçalho** (`Div,Date,Time,HomeTeam,...`).
2. **Sem cabeçalho**, desde que as colunas estejam na ordem padrão football-data.

## Estratégia V1.0
### Visitante (super favorito)
- Top 3 no momento do jogo
- Aproveitamento >= 65%
- Média de gols >= 1.7
- Máximo 2 derrotas

### Mandante (time fraco)
- Entre últimos 4
- Média de gols < 1.0
- Derrotas >= 60%

## Regras de simulação
- Stake fixa de 1 unidade na vitória visitante.
- Usa odd histórica visitante (`AvgA`, `PSA`, `B365A`, etc.).
- Se não houver odd válida, usa `1.65`.
- Critérios calculados sempre no pré-jogo (estado até a partida anterior).

## Funções principais
- `carregar_dados()`
- `aplicar_estrategia()`
- `calcular_resultados()`
- `gerar_relatorio()`

## Saídas
- `backtest_v1.csv` com jogos selecionados e PnL.
- Relatório final com total, greens, reds, acerto, ROI, lucro, drawdown, padrões e stats por liga.

## Execução
```bash
python betting_opportunities.py --csv-input sample_matches.csv --season-start-year 2025 --output-csv backtest_v1.csv
```


## Análise direta do filtro B365A
Use este modo para responder rapidamente:
- total de jogos com `B365A <= 1.70`
- vitórias/empates/derrotas do visitante
- acerto e placares mais comuns

```bash
python betting_opportunities.py --csv-input seu_arquivo.csv --season-start-year 2025 --modo filtro-b365a
```
