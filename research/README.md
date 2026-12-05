# Trabalho de Investigação — REST vs GraphQL no DriveNow

**Pergunta.** Com 50 utilizadores em simultâneo, um só pedido GraphQL carrega o ecrã das 20
encomendas com menos de metade dos bytes dos 21 pedidos REST, sem piorar o p95?

Grupo: Diogo Pereira (a22604547), Filipe Cardoso (a22601943), Rúben Afonso (a22605044).

## As variantes

| | O ecrã pede | Onde está o código |
|---|---|---|
| **A** REST por recursos | `GET /api/v1/orders/?page=50` + um `GET /api/v1/customers/{id}/` por cliente distinto da página (20) | `shop/views.py` (a API do projeto) |
| **B** REST dedicada | `GET /api/ti/screens/orders/?page=50` | `ti/rest.py` |
| **C** GraphQL | `POST /api/ti/graphql/` com a query em `k6/screen.js` | `ti/graphql.py` (Strawberry + `DjangoOptimizerExtension`) |
| **C0** controlo | o mesmo que C, sem o optimizer: `POST /api/ti/graphql-no-opt/` | `ti/graphql.py` |

As três leem as mesmas encomendas com as mesmas permissões (`shop/queries.py`:
`visible_orders`) e o mesmo total (`order_total`, uma subquery). Os testes em
`ti/tests/test_ti_variants.py` garantem que devolvem os mesmos dados e contam as queries por ecrã.

## Reproduzir (um comando)

Requisitos: Docker Compose v2, [uv](https://docs.astral.sh/uv/) e o
[k6](https://grafana.com/docs/k6/latest/set-up/install-k6/) no PATH.

```sh
cp .env.example .env
uv sync --group research
uv run --group research python research/reproduce.py --reps 5     # rascunho: ≈ 21 min
```

O `reproduce.py` levanta o `compose.prod.yaml` com os limites do `compose.research.yaml`,
carrega os dados (`migrate`, `seed`, `seed_big`: 50 031 encomendas, semente fixa), corre o k6
nas variantes intercaladas (`run.py`), escreve os CSV (`analysis.py`) e faz as figuras a partir
dos CSV (`figures.py`). Ensaio rápido (≈ 1 min):
`… reproduce.py --reps 1 --vus 5 --warmup 3s --duration 10s`. Só refazer CSV e figuras:
`… reproduce.py --skip-env --skip-data --skip-run`.

Queries SQL por ecrã (com o PostgreSQL de desenvolvimento, `docker compose up -d`):

```sh
uv run pytest ti -s -k queries_per_screen
```

Pré-condição (Tabela I do rascunho): com o `runserver` e o volume carregado na base de dados de
desenvolvimento, `uv run python scripts/measure.py http://localhost:8000/api/v1/orders/ -u gestor
-p drivenow-demo-2026 --row gestor`, antes e depois de cada alteração; as saídas ficam em
`research/results/pre-*.txt`.

Os resultados ficam em `research/results/`: `raw/*.json` (o resumo de cada execução do k6),
`runs.csv`, `summary.csv`, `compare.csv`, `summary.md`, `queries.csv`, `fig_bytes.png` e
`fig_p95.png`.

## O PDF (`paper/`)

O artigo foi escrito no Murfy (editor de LaTeX online), na template IEEE. O PDF entregue está em
`paper/DWFSA_RascunhoTI_Diogo_Filipe_Rúben.pdf`. As tabelas e os números do texto saem dos CSV:

```sh
uv run python research/queries.py     # queries SQL por ecrã → results/queries.csv
uv run python research/tables.py      # CSV → paper/generated/ (Tabelas I e II, numeros.tex)
```

No artigo, os números do texto são os de `paper/generated/numeros.tex`, as Tabelas I e II têm os
valores de `tab_pre.tex` e `tab_variantes.tex`, e as figuras são as de `research/results/`.

## A máquina e o tempo

Medição do rascunho (05/12/2026):

| | |
|---|---|
| Máquina | Portátil com Intel Core i7-12650H, 16 threads (`nproc`), 7,6 GiB de RAM no WSL2, Ubuntu 24.04.5 LTS |
| Docker | Docker Engine 29.10.1, Compose v5.8.1 |
| Limites | backend 2 CPU / 1 GB, db 1 CPU / 1 GB (`compose.research.yaml`) |
| k6 | v2.4.0, na mesma máquina, fora dos contentores |
| Execução | 05/12/2026, N = 5 por variante (A, B, C), 50 VUs, 15 s + 60 s, intercaladas; `reproduce.py` em 21,1 min |
| Versões | Python 3.13, Django 5.2.18, DRF 3.18.3, strawberry-graphql-django 0.99.0, PostgreSQL 16, Gunicorn 27.0.1, Nginx 1.30 |
| Outras aplicações | fechadas; portátil ligado à corrente |

## Declaração de IA

O código das variantes B e C, os testes de equivalência, os scripts de medição e de análise e o
guião do rascunho foram preparados com o Claude (Anthropic). Verificação: `ruff`, `pytest` com
cobertura ≥ 95%, `schema.yaml` sem diferenças, ensaios do k6 nas quatro variantes e as medições
desta pasta, feitas pelo grupo na máquina descrita acima.
