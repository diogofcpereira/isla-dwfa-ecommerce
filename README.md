# DriveNow — um stand de carros (API + SPA)

[![CI](https://github.com/diogofcpereira/isla-dwfa-ecommerce/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/diogofcpereira/isla-dwfa-ecommerce/actions/workflows/ci.yml)

**Desenvolvimento Web Full-stack Avançado** · Mestrado em Engenharia Informática · ISLA Gaia · 2026/27 · Projeto M3

## O domínio

O DriveNow é um stand de carros. O catálogo tem marcas e viaturas (modelo, versão, ano, combustível, preço e stock) e é público. Há dois papéis: o **cliente**, qualquer utilizador autenticado, que só vê e mexe no que é seu (perfil, encomendas, entregas, avaliações e test drives); e o **gestor**, do grupo `gestores`, que gere o catálogo e vê tudo. O fluxo de negócio é a encomenda: o cliente cria-a com as linhas (viatura e quantidade) num só pedido, numa transação que verifica e desconta o stock, e depois paga-a, o que regista o pagamento e passa a encomenda de pendente a paga; pagar de novo dá 409.

Uma encomenda pendente pode cancelar-se, ou expira ao fim de 48 horas; nos dois casos o stock volta.

No M2 o DriveNow ganhou uma SPA (Vue 3 + TypeScript, em `frontend/`) com o cliente da API gerado a partir do `schema.yaml`, e arranca inteiro em contentores com `compose.prod.yaml`: PostgreSQL, a API com Gunicorn e o Nginx a servir a SPA e a fazer proxy da API.

No M3 ganhou um worker (Celery, com o Redis): o recibo segue por email depois do pagamento e a exportação das encomendas corre em segundo plano, com o progresso à vista na SPA. Cada pedido é medido e fica nos logs em JSON.

## Grupo

| Membro | Nº | Recurso individual | Ecrã na SPA | Correção de desempenho ([`docs/ficha-06.md`](docs/ficha-06.md)) |
|---|---|---|---|---|
| Diogo Pereira | `a22604547` | Delivery — entregas (`/api/v1/deliveries/`) | `/deliveries` e `/deliveries/new` (só gestores) | `GET /deliveries/`: 40,6 → 5,6 ms na BD; `GET /orders/`: 199,4 → 9,5 ms |
| Filipe Cardoso | `a22601943` | Review — avaliações (`/api/v1/reviews/`) | `/reviews` e `/reviews/moderation` (só gestores) | `GET /reviews/`: 25,4 → 8,4 ms na BD |
| Rúben Afonso | `a22605044` | TestDrive — test drives (`/api/v1/test-drives/`) | `/test-drives` | `GET /test-drives/`: 49,4 → 11,6 ms na BD |

Quem fez o quê, com links: [`docs/m1.md`](docs/m1.md), [`docs/m2.md`](docs/m2.md) e [`docs/m3.md`](docs/m3.md). As decisões: [`docs/decisions.md`](docs/decisions.md). O desenho de cada parte: [`docs/desenho/`](docs/desenho/).

## Correr como em produção (num clone limpo)

Requisitos: Docker Compose v2 e Git. Nada mais: o Python e o Node ficam dentro das imagens.

```sh
git clone https://github.com/diogofcpereira/isla-dwfa-ecommerce.git
cd isla-dwfa-ecommerce
cp .env.example .env                                                   # nunca commitar o .env
docker compose -f compose.prod.yaml up --build -d --wait               # migra e arranca tudo
docker compose -f compose.prod.yaml exec backend python manage.py seed # dados de demonstração
```

Abrir **http://localhost** (a SPA). A API está em http://localhost/api/v1/, o Swagger em http://localhost/api/docs/ e o admin em http://localhost/admin/. Porta 80 ocupada? `WEB_PORT=8080` no `.env` e http://localhost:8080. Para desligar: `docker compose -f compose.prod.yaml down` (com `-v` apaga também os dados).

| Serviço | O que faz |
|---|---|
| `db`, `redis` | PostgreSQL 16; Redis (a fila das tarefas e a cache) |
| `backend` | aplica as migrações e arranca a API com o Gunicorn |
| `worker`, `beat` | Celery: recibos e exportações; de 15 em 15 minutos, as encomendas por pagar fora do prazo |
| `web` | Nginx: a SPA e o proxy da API (o único com porta aberta) |

O compose local é HTTP: o `.env.example` traz `DJANGO_HTTPS=False`. Em `settings.prod` o HTTPS (redirect, cookies `Secure`, HSTS) está ligado por omissão.

## Ver os logs, os emails e as métricas

```sh
docker compose -f compose.prod.yaml logs -f backend    # uma linha de JSON por pedido e por evento
docker compose -f compose.prod.yaml logs -f worker     # os recibos e as exportações
```

- **Cada pedido** deixa `view`, `status`, `duration_ms`, `db_queries` e `db_ms`; os mesmos números vão no cabeçalho `Server-Timing` (no browser: DevTools → Network → Timing).
- **Eventos de negócio:** `delivery_scheduled`, `delivery_shipped`, `delivery_completed`, `receipt_sent`, `orders_exported` e `orders_expired`, só com ids.
- **Emails:** o compose local não tem servidor de email. O recibo aparece nos logs do `worker` e os avisos das entregas nos do `backend`.
- **Painel (Prometheus e Grafana):** `docker compose -f compose.prod.yaml --profile monitoring up -d --wait` e http://localhost:3000 (sem login). Os quatro alertas estão em http://localhost:9090/alerts. Para ver um a disparar: `docker compose -f compose.prod.yaml stop worker`, pagar uma encomenda e esperar cerca de dois minutos.

## Desenvolvimento

Requisitos: Python 3.13, [uv](https://docs.astral.sh/uv/), Node 22 e Docker Compose v2.

```sh
cp .env.example .env
docker compose up -d                 # o PostgreSQL 16 e o Redis 7 (projeto dwfa-grupo)
uv sync
uv run python manage.py migrate
uv run python manage.py seed
uv run python manage.py runserver    # API em http://localhost:8000 (Swagger em /api/docs/)
uv run celery -A config worker -l info   # noutro terminal: recibos e exportações

cd frontend
cp .env.example .env                 # VITE_API_URL=http://localhost:8000
npm ci
npm run dev                          # SPA em http://localhost:5173
```

Depois de mudar um serializer: `uv run python manage.py spectacular --file schema.yaml --validate` e `cd frontend && npm run gen:api` (o CI falha se o `schema.yaml` ou o `src/api/schema.d.ts` ficarem desatualizados).

Verificações (as mesmas do CI):

```sh
uv run ruff check . && uv run ruff format --check .
uv run python manage.py makemigrations --check --dry-run
uv run pytest --cov                  # cobertura: falha abaixo de 95% (na 1.ª vez: --create-db)

cd frontend
npm run type-check && npm run check:lint && npm run check:format
npm run test:coverage                # Vitest com cobertura mínima (relatório em coverage/)
npm run build
```

Testes e2e (Playwright), contra os contentores já a correr e com o `seed` feito (como no CI):

```sh
cd frontend
npx playwright install chromium      # só na primeira vez: descarrega o browser
npm run test:e2e                     # 7 testes num Chromium, contra http://localhost
```

Os testes do backend não precisam do Redis: as tarefas correm no próprio processo. Entre duas corridas dos e2e, esperar um minuto (a API aceita 10 logins por minuto).

Porta 5432 ocupada? `ports: ["5433:5432"]` no `compose.yaml` e `:5433` no `DATABASE_URL` do `.env`.

## Credenciais de demonstração

Criadas pelo `manage.py seed` (em dev e no compose local). Não são para uma produção a sério.

| Utilizador | Password | Papel |
|---|---|---|
| `gestor` | `drivenow-demo-2026` | gestor (grupo `gestores`): painel da viatura, entregas, moderação, confirmar test drives |
| `ana`, `bruno`, `carla` | `drivenow-demo-2026` | clientes, cada um com uma encomenda pendente, uma paga, uma entregue e uma cancelada |

## A SPA

| Rota | Quem | O quê |
|---|---|---|
| `/cars` | todos | catálogo com pesquisa, combustível e página no URL (`?search=golf&fuel=hybrid&page=2`) |
| `/cars/:id` | todos | detalhe; o gestor muda preço, stock e "à venda" com erros por campo |
| `/login` | todos | entrar; volta à rota pedida (`?next=`) |
| `/orders`, `/orders/new` | autenticado | as minhas encomendas (pagar, recibo, cancelar, exportar para CSV, 409); nova encomenda com pesquisa de viaturas e erros por linha |
| `/deliveries`, `/deliveries/new` | autenticado · gestor | entregas (Diogo); o gestor vê o resumo por estado e as em atraso (`?overdue=true`); `?order=12` mostra a de uma encomenda |
| `/reviews`, `/reviews/moderation` | autenticado · gestor | avaliações (Filipe); se o autor mudar o texto enquanto o gestor o lê, a moderação dá 409 |
| `/test-drives` | autenticado | test drives (Rúben) |

A sessão sobrevive a um F5 (o refresh fica no `localStorage`, o access só em memória); uma rota privada sem sessão leva ao login e de volta; um cliente numa rota de gestor vai para `/forbidden` — e a API recusa na mesma (401/403/404).

## Qualidade (extras do M2 e do M3)

Além dos pontos do enunciado, o CI garante em cada push:

| | Como | Onde se vê |
|---|---|---|
| Contrato API ↔ SPA | `schema.yaml` e `schema.d.ts` regenerados sem diferenças | jobs `test` e `frontend` |
| Cobertura de testes | backend ≥ 95% (`pytest --cov`), frontend com mínimos por métrica (`test:coverage`) | resumo de cada run · artefacto `cobertura-frontend` |
| Acessibilidade | regras no lint e testes axe-core (WCAG 2.1 AA); atalho "Saltar para o conteúdo" e foco ao mudar de ecrã | `check:lint`, `src/views/__tests__/a11y.spec.ts` |
| Arranque em contentores | clone limpo → `up --build` (com as migrações) → `seed` → `check --deploy` (HTTPS) → testes por HTTP | job `docker` |
| Segurança | `Content-Security-Policy` na SPA, imagens com as correções de segurança, relatório do Trivy | job `docker` · `frontend/nginx/` |
| Percurso no browser | 7 testes Playwright num Chromium, contra os contentores: catálogo e F5; login, sessão e `/forbidden`; encomenda → pagamento → entrega com dois utilizadores; e, no M3, recibo, exportação e cancelamento com o worker a sério, e a aplicação sem rede. Falham com um erro de JavaScript ou da CSP | job `docker` · `frontend/e2e/` · artefacto `playwright-report` se falhar |
| Aplicação instalável (M3) | manifesto e service worker: instala-se no computador ou no telemóvel e abre sem rede; os dados da API nunca ficam guardados | botão "Instalar" · `frontend/pwa/` · `e2e/offline.spec.ts` |
| Painel e alertas (M3) | métricas por view e de negócio, painel no Grafana e quatro alertas no Prometheus | `core/metrics.py` · `monitoring/` · job `docker` |

## A API

Tudo sob `/api/v1/`, com paginação (20 por página), filtros, pesquisa (`?search=`) e ordenação (`?ordering=`). Os erros seguem a RFC 9457 (`application/problem+json`, erros por campo em `errors`). O `schema.yaml` está commitado e o Swagger em `/api/docs/`.

| Recurso | Endpoints |
|---|---|
| Marcas e viaturas | `/brands/`, `/cars/` (ex.: `/cars/?fuel=electric&max_price=45000`) |
| Clientes | `/customers/` (o cliente vê e edita o seu perfil) |
| Encomendas | `/orders/` (criar com `items`; `?has_delivery=false`), `/orders/{id}/pay/`, `/cancel/`, `/receipt/`, `/order-items/` |
| Exportação | `POST /reports/orders/` (202), `/tasks/{id}/` (progresso), `/reports/orders/{id}/file/` (o CSV) |
| Pagamentos | `/payments/` (só leitura) |
| Autenticação | `/auth/token/`, `/auth/token/refresh/`, `/auth/logout/`, `/me/` |
| Entregas (Diogo) | `/deliveries/` (`?overdue=true`), `/deliveries/summary/`, `/deliveries/{id}/ship/`, `/deliveries/{id}/complete/` |
| Avaliações (Filipe) | `/reviews/` (`?customer=`), `/reviews/{id}/moderate/` |
| Test drives (Rúben) | `/test-drives/` (`?search=`), `/test-drives/{id}/confirm/`, `/decline/`, `/cancel/` |

## Declaração de IA

Usámos IA generativa (Claude, da Anthropic) como ferramenta de apoio nos três marcos:

- **M1:** o Diogo usou o Claude para preparar o guia do grupo — a divisão das tarefas e o código das partes 1 a 6 e dos três recursos individuais (Delivery, Review e TestDrive). Cada membro aplicou, leu, testou e fez commit da sua parte e do seu recurso, com o seu nome (ver [`docs/m1.md`](docs/m1.md)). O Filipe usou-o também para rever os diffs das partes 2 e 5, e o Claude Code fez uma auditoria final em modo só de leitura.
- **M2:** o Diogo usou o Claude para preparar o guião do M2 — a escolha do branch, a divisão por commits e o código de cada passo: a adaptação do frontend da Ficha 04 ao DriveNow, os ecrãs dos três recursos, as correções ao M1, os contentores, o CI e os extras. Cada membro aplicou, leu, testou e fez commit dos seus passos, com o seu nome (ver [`docs/m2.md`](docs/m2.md)).
- **M3:** o Diogo usou o Claude para preparar o guião do M3, com a divisão por commits, o desenho de cada parte ([`docs/desenho/`](docs/desenho/)) e uma proposta de código para cada passo dos três. Cada membro reviu o desenho da sua parte antes de o assinar. O que cada um fez com essa proposta, pelas suas palavras:
  - **Diogo Pereira:** Usei o Claude para preparar o guião do grupo e a proposta de código da minha parte: o desenho, a lista de encomendas mais rápida, o recibo por email no worker, o seletor de viaturas, o cancelamento e o percurso até à entrega, a expiração das encomendas por pagar, os testes e2e e as decisões do M3. Usei-o também para resolver erros do meu ambiente (uma migração por aplicar, os tipos da SPA por gerar) e para verificar o estado do repositório entre passos. Li o meu desenho, apliquei cada alteração no meu computador, corri os testes do backend e da SPA antes de cada commit e verifiquei em modo de produção a expiração das encomendas e os testes e2e. Usei-o ainda como auxílio para a escrita do texto do relatório técnico (docs/relatorio.pdf), a partir dos documentos e das medições do repositório; revi-o e confirmei os números com o docs/ficha-06.md antes de o entregar.
  - **Filipe Cardoso:** Usei o Claude como apoio no desenho da minha parte e na proposta de código da exportação das encomendas (o CSV na API e a barra de progresso na SPA), da moderação fechada, da aplicação instalável e do docs/m3.md. Usei-o também para perceber e resolver erros do meu ambiente (um nome trocado num import do config/urls.py, o types.ts gravado na pasta errada, um .env antigo que apontava o compose.prod.yaml para o projeto de desenvolvimento). Li o meu desenho, apliquei cada alteração no meu computador, corri o schema, os testes do backend e da SPA antes de cada commit, e verifiquei em modo de produção a exportação com 50 000 encomendas e a aplicação a abrir sem rede, com os dados da API fora da cache.
  - **Rúben Afonso:** Usei o Claude como apoio no desenho da minha parte, no arranque em produção com o Redis e o worker, nas mensagens da API em português, nos test drives, no painel e alertas de monitorização e no README do M3. Usei-o também para resolver erros do meu ambiente (portas ocupadas, testes lentos no WSL). Li e corrigi o meu desenho, apliquei cada alteração no meu computador, corri os testes e as verificações em modo de produção, e ensaiei o alerta dos recibos com o worker parado.
- **Como foi verificado no M2:** em cada commit, `ruff`, `pytest` (159 testes, cobertura ≥ 95%), `spectacular --validate --fail-on-warn` sem diferenças no `schema.yaml`, `gen:api` sem diferenças no `schema.d.ts`, `type-check`, `oxlint` + `eslint`, `prettier --check`, Vitest (53 testes, com cobertura mínima e axe-core) e `vite build`; no fim, o arranque num clone limpo com `docker compose -f compose.prod.yaml up --build`, `migrate` e `seed`, o `check --deploy` com HTTPS ligado (0 avisos), o Trivy nas duas imagens (0 vulnerabilidades HIGH/CRITICAL com correção), os 3 testes e2e (Playwright) e o percurso pela SPA no browser (catálogo, login com `?next=`, F5, encomenda com erro por linha, pagamento, rota de gestor → `/forbidden`, moderação, entregas e test drives), sem nenhuma violação da CSP na consola.
- **Como foi verificado no M3:** as mesmas verificações em cada commit (`pytest`: 216 testes; Vitest: 85), mais o arranque num clone limpo com o Redis e o worker, os 7 testes e2e, o `promtool check config` e o painel com um alerta a disparar.
- **Limites:** a IA não substituiu a revisão: os erros encontrados ao testar no browser (o horário ocupado vinha em inglês e sem campo, a mensagem de entrega duplicada em inglês) foram corrigidos com testes novos.
