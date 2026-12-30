# Trabalho de Investigação — REST vs GraphQL no DriveNow

**Pergunta.** Com vários utilizadores em simultâneo, um só pedido GraphQL carrega o ecrã das 20
encomendas com menos de metade dos bytes dos 21 pedidos REST, sem piorar o p95? Responde-se com o
mesmo peso para 10 e para 50 utilizadores.

Grupo: Diogo Pereira (a22604547), Filipe Cardoso (a22601943), Rúben Afonso (a22605044).
Artigo: `paper/DWFSA_ArtigoFinalTI_Diogo_Filipe_Rúben.pdf` (fonte em `paper/artigo.tex`). Resultados: [`results/summary.md`](results/summary.md).

## Reproduzir (um comando)

Requisitos: Docker Compose v2, [uv](https://docs.astral.sh/uv/) e o
[k6](https://grafana.com/docs/k6/latest/set-up/install-k6/) no PATH. A porta 80 tem de estar livre.

```sh
cp .env.example .env
uv sync --group research
uv run --group research python research/reproduce.py --ensaio   # tudo em pequeno: ≈ 7 min
uv run --group research python research/reproduce.py --fresh    # o artigo: N = 20, ≈ 6 h 20
```

O ensaio escreve em `research/ensaio/` e não toca nos resultados. Se a corrida parar a meio, o mesmo
comando **sem** `--fresh` continua onde ficou. Só refazer os CSV, as figuras e as tabelas a partir
das execuções guardadas em `results/raw/`:

```sh
uv run --group research python research/reproduce.py --only-results
```

No fim, `docker compose -f compose.prod.yaml -f compose.research.yaml down -v` apaga os contentores
e o volume das medições. O projeto Compose chama-se `drivenow-ti`: não toca nos dados do projeto.

## As variantes

| | O ecrã da lista pede | O ecrã do detalhe pede | Código |
|---|---|---|---|
| **A** REST por recursos | `GET /api/v1/orders/?page=50` + 20 × `GET /api/v1/customers/{id}/` | a encomenda, o cliente e cada viatura | `shop/views.py` |
| **B** REST dedicada | `GET /api/ti/screens/orders/?page=50` | `GET /api/ti/screens/orders/{id}/` | `ti/rest.py` |
| **C** GraphQL | `POST /api/ti/graphql/` | o mesmo URL, outra query | `ti/graphql.py` |
| **C0** GraphQL sem optimizer | `POST /api/ti/graphql-no-opt/` | o mesmo URL, outra query | `ti/graphql.py` |

As quatro leem as mesmas encomendas com as mesmas permissões (`visible_orders`) e o mesmo total
(`order_total`), ambos em `shop/queries.py`. Os testes em `ti/tests/` garantem que devolvem os mesmos
dados nos dois ecrãs: `uv run pytest ti`.

## Os cenários

| Cenário | Ecrã | Utilizadores | Variantes | Aquecimento + medição | Papel |
|---|---|---|---|---|---|
| `lista-10` | lista | 10 | A, B, C, C0 | 15 s + 60 s | principal |
| `lista-50` | lista | 50 | A, B, C, C0 | 15 s + 60 s | principal |
| `detalhe-10` | detalhe | 10 | A, B, C | 15 s + 60 s | segundo ecrã |
| `lista-1` | lista | 1 | A, B, C, C0 | 5 s + 30 s | controlo sem fila |

O plano (cenários, N e limiares de decisão) está todo em `plan.py`.

## Que ficheiro faz o quê

| Script | Escreve em `results/` |
|---|---|
| `precondition.py` | `pre.csv`, `pre-*.txt`: a listagem antes, com subquery e com índice, em produção |
| `queries.py` | `queries.csv`: pedidos, queries SQL e tempo por camada de cada ecrã, sem carga |
| `loc.py` | `loc.csv`: linhas de código do servidor por variante e por ecrã |
| `run.py` (k6: `k6/screen.js`, CPU: `cpu.py`) | `raw/<cenário>/<variante>-<rep>.json`, `run-config.json` |
| `analysis.py` | `runs.csv`, `summary.csv`, `compare.csv`, `verdicts.csv`, `summary.md` |
| `figures.py` | `fig_*.png`, a partir dos CSV |
| `tables.py` | `paper/generated/*.tex` e os números dentro de `paper/artigo.tex` |

Nenhum número do artigo é escrito à mão: em `paper/artigo.tex`, tudo o que está entre
`% <gerado:…>` e `% </gerado:…>` vem do `tables.py`.

## A máquina e o tempo

| | |
|---|---|
| Máquina | Portátil com Intel Core i7-12650H, 16 threads (`nproc`), 7,6 GiB de RAM no WSL2, Ubuntu 24.04.5 LTS |
| Docker | Docker Engine 29.10.1, Compose v5.8.1 |
| Limites | backend 2 CPU / 1 GB, db 1 CPU / 1 GB (`compose.research.yaml`) |
| k6 | v2.4.0, na mesma máquina, fora dos contentores |
| Versões | Python 3.13, Django 5.2.18, DRF 3.18.3, strawberry-graphql-django 0.99.0, PostgreSQL 16, Gunicorn 27.0.1, Nginx 1.30 |
| Execução | DATA-DA-CORRIDA, N = 20, 300 execuções intercaladas; `reproduce.py` em TEMPO-DA-CORRIDA |
| Outras aplicações | fechadas; portátil ligado à corrente, suspensão desligada |

## Declaração de IA

O código das variantes e dos testes, os scripts de medição e de análise e o guião do trabalho foram
preparados com o Claude (Anthropic). Verificação: `ruff`, `pytest` com cobertura ≥ 95%,
`schema.yaml` sem diferenças, um ensaio completo antes da corrida e as medições desta pasta, feitas
pelo grupo na máquina descrita acima.
