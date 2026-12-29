# Decisões · Decisions

PT: uma linha por decisão — o quê, porquê, alternativa rejeitada. Cresce ficha a ficha; o M1/M2/M3 avaliam este ficheiro.
EN: one line per decision — what, why, rejected alternative. Grows ficha by ficha; M1/M2/M3 grade this file.

## Esqueleto · Skeleton

- **`AUTH_USER_MODEL = "accounts.User"` desde o dia zero** — trocar depois da primeira migração obriga a reescrever o histórico; um `AbstractUser` vazio não custa nada. · Declared on day zero; swapping later means rewriting migration history; an empty `AbstractUser` is free.
- **Settings por ambiente (`base/dev/test/prod`) com `django-environ`** — o mesmo código em todos os ambientes, só as variáveis mudam (12-factor); segredos fora do git. · Same code everywhere, only env vars change; secrets stay out of git.
- **`/api/health/` devolve 503, não 500, com a base de dados em baixo** — é o código que um load balancer lê como "tira esta instância de rotação". · 503 is what a load balancer reads as "take this instance out of rotation".

## Ficha 02 — modelos · models

1. **on_delete:** Em `OrderItem.product` usei PROTECT. Se um produto já foi vendido, não pode ser apagado, senão as encomendas antigas ficavam com linhas sem produto. Para tirar um produto da loja usar `is_active=False`.

2. **Constraint:** Criámos `uq_orderitem_order_product` para não haver duas linhas com o mesmo produtto na mesma encomenda. Se o cliente quer mais unidades, aumenta-se a `quantity`. Assim o total e o stock não são contados duas vezes.

3. **JSONB:** Usei so num campo, `Payment.gateway_response`. Guarda a resposta do serviço de pagamento (MB WAY, cartão), que muda de formato conforme o serviço. So serve para consultar em caso de problema e nunca filtramos por ele. O resto dos dados ficou em colunas normais.

## Ficha 02 — API

Ao comentar a linha de prefetch_related, o valor retornado foram 82 queries.
1. **Campo só de leitura** : unit_price é read-only porque o servidor copia o preço do produto no momento da compra; o cliente não pode escolher quanto paga.

2. **Paginação**: PageNumberPagination com 20 por página, porque as listas são pequenas e o frontend precisa do total para mostrar o número de páginas.

3. **Versionamento**: a versão vai no caminho (/api/v1/), para uma versão 2 poder conviver com a 1 sem partir clientes antigos.

**Lista de encomendas** (20 por página): 3 queries com prefetch_related; 82 queries sem prefetch_related

## Ficha 03 - Papéis e propriedade

## Parte 1 

1. Tempos de vida: access 30 min, refresh 1 dia, com rotação e blacklist — o access é curto
porque a expiração é a única revogação gratuita de um JWT; o refresh dura um dia para o
utilizador não ter de fazer login a cada meia hora; cada refresh devolve um novo e o antigo vai
para a blacklist, por isso um refresh já usado deixa de servir (repetido → 401).
Rejeitado: access de 1 dia — um token roubado valeria um dia inteiro.

2. Onde a SPA guarda os tokens: access em memória, refresh no localStorage — a SPA
(localhost:5173) e a API (localhost:8000) estão em origens diferentes e o token vai no
cabeçalho Authorization, por isso não há CSRF; o access em memória desaparece ao fechar o
separador; o risco de um XSS roubar o refresh é reduzido pelo tempo de vida curto, pela
rotação e pela CSP. Rejeitado: cookie HttpOnly — protege do XSS, mas traz de volta o CSRF e
obriga a configurar cookies entre origens.

## Parte 2

1. Papéis com Group, não com campos no User — o grupo gestores é criado pela migração "shop/0002_group_gestores", por isso existe em todos os ambientes; promover alguém a gestor
faz-se no admin, sem deploy. Rejeitado: is_staff, que é para o admin, não para o negócio.

2. Catálogo público — categorias e produtos leem-se sem login (AllowAny /
IsGestorOrReadOnly com leitura aberta), porque a loja tem de mostrar produtos a visitantes.

3. Encomenda alheia dá 404, não 403 — o get_queryset filtra por dono, por isso a encomenda
nem é encontrada; um 403 confirmaria que ela existe.

4. O dono vem do login — customer é só de leitura no OrderSerializer e é preenchido no
perform_create; nas linhas, validate_order recusa encomendas de outros clientes.

Lista de encomendas: 4 queries (eram 3 na Ficha 02) — a quarta é a verificação do grupo
em is_gestor(); não cresce com o número de encomendas.

**Matriz endpoint × papel**
```text
Endpoint	                                  anónimo	cliente	                      gestor	              Mecanismo
GET /categories/	                            200	      200	                        200	                  AllowAny
GET /products/	                                200	      200	                        200	                  IsGestorOrReadOnly (leitura aberta)
POST /products/	                                401	      403	                        201	                  IsGestorOrReadOnly
PATCH/DELETE /products/{id}/	                401	      403	                        200/204	              IsGestorOrReadOnly
GET /orders/	                                401	      200, só as suas	            200, todas	          filtro no get_queryset
GET /orders/{id}/ (sua)	                        401	      200	                        200	                  filtro + IsOwnerOrGestor
GET /orders/{id}/ (de outro)	                401	      404	                        200	                  filtro → 404
POST /orders/	                                401	      201, dono = eu	            201, dono  = eu   	  perform_create + customer read-only
PATCH /orders/{id}/ {"status": ...} (sua)	    401	      200, status ignorado	        200, status ignorado  read_only_fields
POST /orders/{id}/pay/ (sua, pendente)	        401	      200	                        200	                  get_object + IsOwnerOrGestor
POST /orders/{id}/pay/ (de outro)	            401	      404	                        200	                  filtro → 404
GET /order-items/	                            401	      200, só das suas encomendas	200, todas	          filtro no get_queryset
POST /order-items/ (encomenda sua)	            401	      201	                        201                   validate_order
POST /order-items/ (encomenda de outro)	        401	      400	                        201	                  validate_order
GET /me/	                                    401	      200	                        200	                  IsAuthenticated
```

## Parte 3

1. CORS com lista explícita — só CORS_ALLOWED_ORIGINS (lida do .env; em dev
http://localhost:5173) pode ler respostas da API num browser, e só em /api/.... O
CorsMiddleware é o primeiro do MIDDLEWARE, porque o preflight OPTIONS não traz token.
O CORS protege utilizadores num browser, não a API: quem a protege é o JWT e as permissões.
Rejeitado: CORS_ALLOW_ALL_ORIGINS = True — qualquer site podia ler a API em nome do utilizador.

2. Throttling no login: 10 tentativas por minuto por IP (ThrottledTokenView, scope auth) —
a 11.ª recebe 429 antes de a password ser verificada, o que torna a força bruta impraticável.
Rejeitado: bloquear a conta ao fim de N tentativas — um atacante podia trancar qualquer
utilizador só por saber o nome dele.

3. Passwords: Argon2, mínimo 12 caracteres — Argon2 é o algoritmo recomendado (lento e
exigente em memória, de propósito); o PBKDF2 fica em segundo para os hashes antigos
continuarem a funcionar e serem convertidos no próximo login. Nos testes fica o MD5, só por
ser rápido. Rejeitado: tirar o PBKDF2 — as contas existentes deixavam de conseguir entrar.

4. check --deploy com 0 avisos (com config.settings.prod) — havia dois: W021
(resolvido com SECURE_HSTS_PRELOAD = True) e drf_spectacular.W002 (resolvido descrevendo
a resposta da MeView com @extend_schema).Em produção, SECRET_KEY e ALLOWED_HOSTS não têm valor por omissão: sem elas a app não arranca.

5. Campos do servidor só de leitura — customer, status, created_at (encomendas),
total e unit_price nunca vêm do cliente; um PATCH {"status": "paid"} é aceite mas
ignorado (testado em test_owner_cannot_change_status).

## Parte 4

1. A matriz é testada — shop/tests/test_auth.py tem um teste parametrizado por linha da
matriz (@pytest.mark.parametrize com anónimo, cliente e gestor): 22 casos. Os utilizadores
são autenticados com force_authenticate, para os testes de permissões não dependerem do
login JWT (que tem os seus próprios testes). Total do projeto: 37 testes (eram 10 na Ficha 02).

2. Tirando o filtro do get_queryset, falham os seguintes 3 testes: 

```text
================================================================================================= 
short test summary info 
=================================================================================================
FAILED shop/tests/test_auth.py::test_list_orders_by_role[customer-200-1] - assert 2 == 1
FAILED shop/tests/test_auth.py::test_other_customers_order_is_404[get-] - assert 403 == 404
FAILED shop/tests/test_auth.py::test_other_customers_order_is_404[post-pay/] - assert 403 == 404
```

Conclusão: o IsOwnerOrGestor sozinho ainda impede ver o detalhe e pagar a encomenda de
outro, mas responde 403, o que confirma que ela existe, e deixa a lista aberta. São precisas
as duas camadas: o filtro (404 e lista fechada) e a permissão por objeto (defesa extra). O
filtro foi reposto.

## Fichas 02–03 — Filipe

Decisões do fork individual que diferem das do Diogo:

- **JSONB em `Product.attributes`:** guardei os atributos que variam por categoria (cor, tamanho, voltagem) num JSONB, porque não têm um esquema fixo e não eram filtrados; rejeitei uma tabela EAV ou colunas por categoria, mais caras para nenhum ganho, e adiei um `GinIndex` até haver uma query que o justifique.
- **Índice composto `(customer, created_at)` em `Order`:** indexei a query mais frequente da loja, "as minhas encomendas, mais recentes primeiro"; rejeitei um índice só em `customer`, que obrigava a ordenar as encomendas à parte.
- **Erros no formato RFC 9457 desde a Ficha 02:** um `EXCEPTION_HANDLER` dá a todos os erros DRF o mesmo envelope (`type`, `title`, `status`, `errors`), para o cliente tratar 400, 404, 409 e 429 da mesma forma; rejeitei o formato por omissão do DRF, que muda de forma conforme o erro (no M1, a parte 5 adotou este formato para o grupo).
- **`cancel` além do `pay`, ambos em `services.py` com `select_for_update`:** as duas transições de estado bloqueiam a linha numa transação, para que dois pedidos concorrentes não mudem a mesma encomenda duas vezes; rejeitei mudar o estado na vista ou por `PATCH {"status": ...}`, sem bloqueio.
- **Tokens da SPA só em memória, incluindo o refresh:** o `localStorage` é legível por qualquer script da página e fica exposto a XSS, por isso aceitei o custo de um novo login ao recarregar; rejeitei o refresh no `localStorage` e deixei como evolução um cookie HttpOnly, Secure e SameSite, com proteção CSRF.
- **Filtro por dono também em `Customer`, `OrderItem` e `Payment`:** apliquei o padrão das encomendas (gestor vê tudo, cliente só os seus, 404 nos alheios), porque estes endpoints expunham dados de outros clientes; rejeitei protegê-los só com a permissão por objeto, que deixa a lista aberta e responde 403.
- **Linha numa encomenda alheia → 404:** um cliente que tenta acrescentar uma linha à encomenda de outro recebe 404, como em qualquer objeto alheio, para não confirmar que a encomenda existe; rejeitei um erro de validação 400.
- **`POST /orders/` de um gestor sem perfil de cliente → 400:** uma encomenda pertence sempre a um cliente, e um gestor não é cliente; rejeitei criar automaticamente um perfil de cliente para o gestor.
- **`MeSerializer` para documentar `/me/`:** a resposta passa a ter um esquema no Swagger, o que elimina o aviso `drf_spectacular.W002` do `check --deploy`; rejeitei deixar a resposta sem esquema e silenciar o aviso.

## Fichas 02–03 — Rúben

Decisões do meu fork individual (escritas na altura com os nomes da loja: `Product`, `Category`).

### Ficha 02 — Modelos e API

- **`Product.category` com `PROTECT`:** impede apagar uma categoria que ainda tem produtos, para não perder o catálogo por engano. Rejeitei `CASCADE` porque apagava os produtos todos de uma vez.
- **`UniqueConstraint` no `sku` e `CheckConstraint` no `price`:** a base de dados garante SKUs únicos e preços não negativos, mesmo quando a escrita não passa por um formulário ou por um serializer.
- **Sem JSONB:** os dados da loja (produtos, categorias, encomendas, pagamentos) têm estrutura fixa e relações claras, por isso usei colunas tipadas e chaves estrangeiras. Rejeitei JSONB porque perdia as constraints e a validação da base de dados.
- **Campos só de leitura:** IDs, datas, estado da encomenda, total e preço unitário são definidos pelo servidor, para o cliente não poder alterar dados derivados.
- **Paginação com `PageNumberPagination` (20 por página):** evita devolver todos os registos numa só resposta. Para listas muito grandes eu escolheria `CursorPagination`, que não conta todos os registos mas precisa de uma ordenação estável (por exemplo `created_at` e `id`).
- **Versionamento com o prefixo `/api/v1/`:** fica claro nos URLs e permite lançar uma `v2` com alterações incompatíveis sem partir quem usa a `v1`.
- **N+1 na listagem de encomendas:** uso `select_related`, `prefetch_related` e `annotate`, e o teste limita a listagem a 3 queries.
- **Validação em duas camadas:** o serializer dá erros claros antes de escrever, e as constraints da base de dados mantêm a integridade por qualquer caminho (ORM, scripts, admin).
- **Stock concorrente:** uma `CheckConstraint` não compara o stock de outra tabela, por isso o produto deve ser bloqueado com `select_for_update()` numa transação e o stock revalidado antes de o atualizar.

### Ficha 03 — Autenticação e autorização

- **JWT com access de 30 minutos e refresh de 1 dia, rotativo, com o token antigo na blacklist:** um token roubado dura pouco, e um refresh já usado deixa de servir.
- **Tokens na SPA:** o access fica em memória e o refresh no `localStorage`. Evito guardar o access em armazenamento persistente, mas a proteção contra XSS continua a ser necessária.
- **Papéis pelo grupo `gestores`, criado por migração de dados:** o grupo existe em qualquer base de dados nova, sem passos manuais. Rejeitei um campo `is_manager` no utilizador para não duplicar o que os grupos do Django já fazem.
- **Catálogo público para leitura:** só a escrita é reservada aos gestores.
- **Cliente da encomenda definido pelo servidor:** o cliente não escolhe a quem pertence a encomenda, e só vê e paga as suas.
- **`404` para uma encomenda alheia:** o `get_queryset` filtra por utilizador. Com `403` a resposta confirmaria que a encomenda existe, e assim evita-se a enumeração de IDs.
- **`401` vs `403`:** `401` quando não há autenticação válida, `403` quando há autenticação mas falta autorização.
- **CORS não é segurança:** é aplicado pelo browser e não bloqueia `curl` nem scripts. A proteção real vem da autenticação, das permissões por papel e por objeto, do queryset filtrado e da validação dos dados.

## M1 — Domínio DriveNow (stand de carros)

1. **Domínio:** O projeto representa o DriveNow, um stand de automóveis onde os clientes podem encomendar e pagar viaturas, enquanto os gestores ficam responsáveis pela gestão de marcas, viaturas e encomendas. Foi rejeitada a manutenção da loja genérica das fichas, optando-se por um domínio próprio com as mesmas seis entidades.

2. **Entidades:** `Category` foi substituída por `Brand` e `Product` por `Car`, que inclui marca, código, modelo, versão, ano, combustível, preço e stock. As restantes entidades (`Customer`, `Order`, `OrderItem` e `Payment`) mantiveram-se. Os nomes continuam em inglês e a aplicação mantém-se como `shop`, conforme permitido pelo enunciado.

3. **Migrações:** Foi eliminada a migração `0001_initial_domain` e criada uma nova `0001_initial`, uma vez que não existiam dados a preservar (FAQ do M1). A `0002_group_gestores` foi atualizada para depender da nova migração. Quem tiver uma base de dados antiga deverá recriá-la com `docker compose down -v`.

4. **Stock das viaturas:** `Car.stock` representa as unidades disponíveis de uma versão, e não viaturas individuais identificadas por VIN. Assim, são possíveis encomendas de várias unidades, como frotas empresariais, aproveitando o mecanismo `add_item` com `select_for_update`. Foi rejeitada a abordagem de uma linha por viatura física, que obrigaria a quantidades iguais a 1.

5. **Regras na base de dados:** Foram criadas as restrições `ck_car_price_gte_0`, `ck_car_year_gte_1990`, `uq_orderitem_order_car` e `ck_orderitem_quantity_gte_1`, para garantir a validade dos preços, anos, quantidades e evitar viaturas repetidas na mesma encomenda. Foram também adicionados os índices `ix_car_brand_active` e `ix_car_fuel_price`, para otimizar pesquisas por marca, combustível e preço.

6. **Estados e pagamentos:** As encomendas seguem o fluxo pendente → paga → entregue, podendo também ser canceladas. Os métodos de pagamento disponíveis são transferência bancária, financiamento, cartão e MB WAY.

7. **Gestão de marcas:** O endpoint `/brands/` passou a utilizar `IsGestorOrReadOnly`, permitindo aos gestores adicionar marcas, enquanto a consulta continua pública.

8. **Viaturas retiradas:** Uma viatura com `is_active=False` deixa de poder ser encomendada. Esta validação é feita em `OrderItemSerializer.validate_car`, devolvendo erro 400. A viatura mantém-se nas encomendas antigas graças ao `PROTECT`, preservando o histórico.

## M1 — Núcleo (fluxo, API completa, erros, auth e dados)

9. **Encomenda criada com as linhas no mesmo pedido:** `POST /orders/` recebe `items` e o `services.create_order` cria tudo numa transação; se uma linha falha (viatura retirada, sem stock), nada fica gravado e o stock volta ao que era (`test_create_order_rolls_back_when_stock_runs_out`). Uma encomenda sem linhas ou com a mesma viatura em duas linhas é recusada com 400. Rejeitado: criar a encomenda vazia e acrescentar linhas depois — deixava encomendas a meio se a segunda chamada falhasse.
10. **Pagar cria o `Payment`:** `POST /orders/{id}/pay/ {"method": ...}` bloqueia a encomenda (`select_for_update`), confirma que está pendente e tem linhas, grava o pagamento com o total e passa a encomenda a paga; pagar de novo dá 409. Rejeitado: só mudar o estado — o pagamento ficava sem registo e o `/payments/` vazio.
11. **Falta de stock é 409, não 500:** `OutOfStock` passou a ser um `Conflict`; o serializer dá 400 no caso normal e o serviço, com a viatura bloqueada, dá 409 no caso concorrente (dois clientes a comprar a última unidade).
12. **O stock acompanha as encomendas:** mudar a quantidade de uma linha acerta o stock pela diferença, apagar uma linha ou uma encomenda pendente devolve as unidades. Numa linha que já existe só a quantidade muda (trocar de viatura = apagar e criar).
13. **Encomenda paga não muda:** apagar, acrescentar ou alterar linhas de uma encomenda que já não está pendente dá 409. Sem isto, apagar uma encomenda paga rebentava com um 500 (o `Payment` protege-a com `PROTECT`).
14. **Um viewset por entidade:** `/customers/` (listar, ver e editar o próprio perfil; sem POST nem DELETE, porque o perfil nasce com a primeira encomenda) e `/payments/` (só leitura; um pagamento só nasce no `pay`). O `gateway_response` não sai na API: é diagnóstico interno.
15. **Erros com a forma da RFC 9457:** `core.exceptions.problem_details_handler` responde `application/problem+json` com `type`, `title`, `status`, `detail` e `instance`; os erros de validação vão em `errors`, campo a campo, e o `code` do simplejwt mantém-se. Rejeitado: o formato por omissão do DRF, que muda de forma conforme o erro.
16. **Logout:** `POST /auth/logout/ {"refresh": ...}` põe o refresh na blacklist (`TokenBlacklistView`); o access ainda vale até expirar, por isso tem só 30 minutos. Não exige o access token: quem tem o refresh pode sempre desistir dele.
17. **Dados de demonstração:** `manage.py seed` cria o catálogo de 20 viaturas (uma retirada de venda), o gestor `gestor`, os clientes `ana`, `bruno` e `carla` com uma encomenda em cada estado, e mais clientes e encomendas ao acaso. Usa os mesmos serviços da API, por isso o stock e os pagamentos ficam coerentes; pode correr várias vezes sem duplicar. A password de demonstração (`drivenow-demo-2026`) só existe em dev.
18. **Sem N+1:** cada lista tem um teste em `shop/tests/test_queries.py` com 25 objetos: catálogo em ≤ 3 queries (count + lista), listas autenticadas em ≤ 3 ou 4 (mais a query do `is_gestor()` e, nas encomendas, a das linhas).

## M1 — Matriz endpoint × papel

Cada linha está testada em `shop/tests/test_auth.py` (por papel) ou nos testes indicados. 401 = quem és? · 403 = podes? · 404 = existe para ti? · 409 = o estado não deixa.

| Endpoint | anónimo | cliente | gestor | Mecanismo |
|---|---|---|---|---|
| `GET /brands/`, `GET /cars/` | 200 | 200 | 200 | `IsGestorOrReadOnly` (leitura aberta) |
| `POST/PATCH/DELETE /brands/` | 401 | 403 | 201/200/204 | `IsGestorOrReadOnly` |
| `POST/PATCH/DELETE /cars/` | 401 | 403 | 201/200/204 | `IsGestorOrReadOnly` |
| `GET /customers/` | 401 | 200, só o seu | 200, todos | filtro no `get_queryset` |
| `GET/PATCH /customers/{id}/` (seu) | 401 | 200 (`user` ignorado) | 200 | filtro + `IsProfileOwnerOrGestor` |
| `GET /customers/{id}/` (de outro) | 401 | 404 | 200 | filtro → 404 |
| `POST/DELETE /customers/` | 401 | 405 | 405 | sem create/destroy no viewset |
| `GET /orders/` | 401 | 200, só as suas | 200, todas | filtro no `get_queryset` |
| `GET /orders/{id}/` (de outro) | 401 | 404 | 200 | filtro → 404 |
| `GET /orders/{id}/` (sua) | 401 | 200 | 200 | filtro + `IsOwnerOrGestor` |
| `POST /orders/` com `items` | 401 | 201, dono = eu | 201, dono = eu | `perform_create` + `create_order` |
| `POST /orders/` com uma linha inválida | 401 | 400, nada criado | 400, nada criado | transação (`test_flow.py`) |
| `PATCH /orders/{id}/ {"status": ...}` (sua) | 401 | 200, status ignorado | 200, status ignorado | `read_only_fields` |
| `DELETE /orders/{id}/` (pendente) | 401 | 204 (sua) / 404 (de outro) | 204 | filtro + `delete_order` |
| `DELETE /orders/{id}/` (paga) | 401 | 409 | 409 | `ensure_pending` (`test_stock.py`) |
| `POST /orders/{id}/pay/` (sua, pendente) | 401 | 200, cria o Payment | 200 | `pay_order` |
| `POST /orders/{id}/pay/` (já paga) | 401 | 409 | 409 | `pay_order` |
| `POST /orders/{id}/pay/` (de outro) | 401 | 404 | 200 | filtro → 404 |
| `GET /order-items/` | 401 | 200, só das suas encomendas | 200, todas | filtro no `get_queryset` |
| `GET /order-items/{id}/` (de outro) | 401 | 404 | 200 | filtro → 404 |
| `POST /order-items/` (encomenda sua, pendente) | 401 | 201, stock descontado | 201 | `validate_order` + `add_item` |
| `POST /order-items/` (encomenda de outro) | 401 | 400 | 201 | `validate_order` |
| `PATCH/DELETE /order-items/{id}/` (pendente) | 401 | 200/204, stock acertado | 200/204 | `change_quantity` / `remove_item` |
| `POST/PATCH/DELETE /order-items/` (encomenda paga) | 401 | 409 | 409 | `ensure_pending` |
| `GET /payments/` | 401 | 200, só os seus | 200, todos | filtro no `get_queryset` |
| `GET /payments/{id}/` (de outro) | 401 | 404 | 200 | filtro → 404 |
| `POST /payments/` | 401 | 405 | 405 | `ReadOnlyModelViewSet` |
| `GET /me/` | 401 | 200 | 200 | `IsAuthenticated` |
| `POST /auth/token/` | 200 com credenciais válidas; 401 sem elas; 429 à 11.ª tentativa no mesmo minuto | 200 | 200 | `ThrottledTokenView` |
| `POST /auth/token/refresh/` | 200 com um refresh válido; 401 se inválido ou na blacklist | 200 | 200 | `TokenRefreshView` com rotação |
| `POST /auth/logout/` | 200 com um refresh válido | 200 | 200 | `TokenBlacklistView` |
| `DELETE /deliveries/{id}/` | 401 | 403 | 405 | sem DELETE no viewset (a entrega fica no histórico); o DRF verifica a autenticação e as permissões antes do método, por isso o cliente recebe 403 e só o gestor chega ao 405 |

## M1 — Recursos individuais

Um recurso por membro, cada um na sua app Django (`deliveries`, `reviews`, `testdrives`), para cada app ter as suas migrações e não haver conflitos no `shop`. Cada subsecção tem as decisões do recurso e as suas linhas da matriz endpoint × papel, testadas em `<app>/tests/`.

### Delivery — entrega da viatura (Diogo)

19. **Só encomendas pagas, uma entrega por encomenda:** `Delivery.order` é um `OneToOneField` com `PROTECT`, e o `validate_order` recusa encomendas que não estejam pagas (400). Rejeitado: uma FK com várias entregas por encomenda, que complicava saber quando a encomenda fica entregue.
20. **O estado só muda por ações:** `POST /deliveries/{id}/ship/` (agendada → em trânsito) e `/complete/` (→ entregue) são serviços com `select_for_update`, e repetir dá 409. O `complete` passa a encomenda a `delivered` na mesma transação. Rejeitado: `PATCH {"status": ...}`, que deixava saltar estados e esquecer a encomenda. Uma entrega concluída já não se altera (409), porque é o registo do que aconteceu; e dois pedidos simultâneos para a mesma encomenda dão 400, e não 500, porque o `IntegrityError` da `OneToOneField` é convertido num erro de validação.
21. **`ck_delivery_delivered_at_matches_status`:** a base de dados garante que só uma entrega concluída tem `delivered_at`, e que todas as concluídas o têm.
22. **Leitura para o cliente, escrita para o gestor:** `IsAuthenticated` + `IsGestorOrReadOnly` + `IsDeliveryOwnerOrGestor`, com o filtro no `get_queryset` (404 nas entregas de outros). Não há DELETE: a entrega fica no histórico da encomenda.

| Endpoint | anónimo | cliente | gestor | Mecanismo |
|---|---|---|---|---|
| `GET /deliveries/` | 401 | 200, só as das suas encomendas | 200, todas | filtro no `get_queryset` |
| `GET /deliveries/{id}/` (de outro) | 401 | 404 | 200 | filtro → 404 |
| `POST/PATCH /deliveries/` | 401 | 403 | 201/200; 400 se a encomenda não estiver paga ou já tiver entrega | `IsGestorOrReadOnly` + `validate_order` |
| `PATCH /deliveries/{id}/` (concluída) | 401 | 403 | 409 | `perform_update` |
| `POST /deliveries/{id}/ship/`, `/complete/` | 401 | 403 | 200; 409 se repetido | `IsGestorOrReadOnly` + serviços |

### Review — avaliação da viatura (Filipe)

23. **Só avalia quem comprou:** o `ReviewSerializer.validate` procura uma linha dessa viatura numa encomenda paga ou entregue do cliente; sem compra, 400. Rejeitado: deixar qualquer cliente avaliar, que abria a porta a avaliações falsas.
24. **Uma avaliação por cliente e viatura:** `uq_review_car_customer` na base de dados e a mesma verificação no serializer, para responder 400 em vez de rebentar com um `IntegrityError`. A nota vai de 1 a 5 (`ck_review_rating_1_5`).
25. **Moderação:** as avaliações nascem pendentes e só o gestor as aprova ou oculta (`POST /reviews/{id}/moderate/`, `IsGestor`); uma avaliação editada volta a pendente. **Correção M2:** quando é o gestor a editar (ex.: tirar um dado pessoal do comentário), o estado mantém-se - já é ele quem modera. Rejeitado: obrigar o gestor a moderar de novo o que ele próprio acabou de corrigir. O público vê só as aprovadas; o cliente vê também as suas.
26. **Leitura pública, escrita do autor:** `IsAuthenticatedOrReadOnly` + `IsReviewAuthorOrGestor`. Numa avaliação aprovada de outro, o cliente leva 403 (ela é pública); numa pendente de outro, 404 (nem a vê). **M2:** `?customer=<id>` filtra as avaliações de um cliente (o ecrã "As minhas avaliações" da SPA); não expõe nada de novo porque o filtro corre depois do `get_queryset` e só devolve o que o utilizador já pode ver (`test_customer_filter_lists_only_my_reviews`).

| Endpoint | anónimo | cliente | gestor | Mecanismo |
|---|---|---|---|---|
| `GET /reviews/` | 200, só as aprovadas | 200, as aprovadas e as suas | 200, todas | filtro no `get_queryset` |
| `GET /reviews/{id}/` (pendente ou oculta de outro) | 404 | 404 | 200 | filtro → 404 |
| `POST /reviews/` | 401 | 201 se comprou; 400 se não comprou ou se repetir | 201 se comprou | `validate` |
| `PATCH/DELETE /reviews/{id}/` (sua) | 401 | 200 (volta a pendente) / 204 | 200/204 | `IsReviewAuthorOrGestor` |
| `PATCH/DELETE /reviews/{id}/` (aprovada, de outro) | 401 | 403 | 200 (o estado mantém-se)/204 | `IsReviewAuthorOrGestor` + `perform_update` |
| `PATCH/DELETE /reviews/{id}/` (pendente ou oculta de outro) | 401 | 404 | 200/204 | filtro → 404 |
| `POST /reviews/{id}/moderate/` | 401 | 403 | 200 | `IsGestor` |

### TestDrive — marcação de test drive (Rúben)

27. **Horários de hora a hora, um por viatura:** o `validate_scheduled_for` exige uma data no futuro e à hora certa (hh:00), e a `uq_testdrive_car_slot_active` é uma `UniqueConstraint` condicional, só para pedidos e confirmados: cancelar ou recusar liberta o horário. Rejeitado: uma `UniqueConstraint` simples, que deixava o horário ocupado para sempre.
28. **Dois clientes ao mesmo tempo:** o serializer dá 400 no caso normal; se dois pedidos passarem juntos, a constraint apanha o segundo e o `book_test_drive` responde 409 em vez de 500. **Correção do M2:** `validators = []` no `TestDriveSerializer` — o DRF gerava sozinho um `UniqueTogetherValidator` a partir da constraint, que respondia antes do `validate()`, em inglês e sem campo; agora o horário ocupado vem em `errors.scheduled_for`, que a SPA mostra ao lado do dia e da hora.
29. **O estado só muda por ações:** confirmar e recusar (só o gestor, `IsGestor`) a partir de um pedido; cancelar (o dono ou o gestor) a partir de um pedido ou de um confirmado; o resto dá 409. Não há PUT/PATCH nem DELETE: muda-se de horário cancelando e marcando de novo.
30. **Cada um vê os seus:** filtro no `get_queryset` + `IsTestDriveOwnerOrGestor`, por isso as marcações de outros dão 404. **Correção do M2:** a lista tem pesquisa (`?search=`) pela marca, modelo, versão e código da viatura, pelo cliente e pelas notas (`search_fields`); o schema já anunciava o `?search=`, porque o `SearchFilter` é um backend global, mas sem `search_fields` a API ignorava-o. Testado em `test_search_test_drives_by_car_customer_and_notes`.

| Endpoint | anónimo | cliente | gestor | Mecanismo |
|---|---|---|---|---|
| `GET /test-drives/` (e `?search=`) | 401 | 200, só os seus | 200, todos | filtro no `get_queryset` + `search_fields` |
| `GET /test-drives/{id}/` (de outro) | 401 | 404 | 200 | filtro → 404 |
| `PUT/PATCH/DELETE /test-drives/{id}/` | 401 | 405 | 405 | sem update nem destroy no viewset; o `IsAuthenticated` responde primeiro ao anónimo |
| `POST /test-drives/` | 401 | 201; 400 no passado, fora da hora certa, viatura retirada ou horário ocupado | 201 | `validate` + `uq_testdrive_car_slot_active` |
| `POST /test-drives/{id}/confirm/`, `/decline/` | 401 | 403 | 200; 409 se já não estiver pedido | `IsGestor` + serviços |
| `POST /test-drives/{id}/cancel/` | 401 | 200 (seu) / 404 (de outro); 409 se já não estiver ativo | 200 | filtro + `IsTestDriveOwnerOrGestor` |

## M2 — SPA, sessão e contentores

O frontend é o da Ficha 04 (`frontend/`, importado do branch `ficha-04-spa` sem o resto desse branch, que ainda tinha o domínio antigo e a Ficha 05), adaptado ao DriveNow.

31. **Cliente gerado a partir do OpenAPI:** `npm run gen:api` gera `frontend/src/api/schema.d.ts` a partir do `schema.yaml` (openapi-typescript), e o `openapi-fetch` usa esses tipos em todos os pedidos: um URL, um parâmetro ou um campo errado é um erro de compilação. Não há tipos da API escritos à mão — o `types.ts` só dá nomes curtos aos gerados. Ligámos `COMPONENT_SPLIT_REQUEST` no drf-spectacular para o TypeScript distinguir o corpo do pedido (`OrderRequest`) da resposta (`Order`, com `id`, `status` e `total` só de leitura). Rejeitado: tipos à mão, que deixam de bater certo com a API sem ninguém dar por isso.
32. **O `schema.yaml` e o `schema.d.ts` não podem ficar para trás:** o CI regenera os dois e falha com `git diff --exit-code` se mudarem (extra do M2). Apanhou um caso real: o `validators = []` do `TestDriveSerializer` mudava o schema.
33. **Sessão:** o access (30 min) fica só em memória e o refresh no `localStorage`, para um F5 não pedir login — a decisão da Ficha 03, mantida. O arranque (`bootstrap`) renova o access antes de montar a app, por isso o guard já sabe quem está autenticado na primeira navegação. Um 401 renova o access uma vez e repete o pedido; duas renovações em paralelo esperam pela mesma promise, porque o refresh roda e o antigo vai para a blacklist. "Sair" chama `POST /auth/logout/` (blacklist); uma sessão que expira sozinha leva ao login com o aviso "a tua sessão expirou". Só um 401 na renovação acaba a sessão: com a API parada (502/504) o refresh fica guardado e um F5 recupera-a. Rejeitado: cookie HttpOnly, que trazia de volta o CSRF.
34. **Guard:** `meta.requiresAuth` manda para `/login?next=<rota>` e o login volta lá (só caminhos internos, contra open redirect); `meta.requiresGestor` manda um cliente para `/forbidden`. O guard protege o ecrã; os dados protege-os a API, que continua a responder 401/403/404 a quem chamar o URL à mão.
35. **Erros por campo e os 4 estados:** a API devolve Problem Details (RFC 9457) com `errors` por campo; o `ApiError` lê `field('price')` e, nas encomendas, `lines('items')` (erros por linha, que o DRF manda como `{"1": {"quantity": [...]}}`). O `AsyncState` mostra a carregar · erro com "Tentar de novo" · vazio · dados em todos os ecrãs que carregam listas. Rejeitado: um alerta genérico "dados inválidos", que não diz ao utilizador o que corrigir.
36. **O estado da lista vive no URL:** pesquisa, filtros e página são `?search=&status=&page=` — um F5, o botão voltar ou um link partilhado mostram a mesma lista; pesquisar volta à página 1.
37. **Mesma origem em produção, CORS só em dev:** no `compose.prod.yaml`, o Nginx serve a SPA e faz proxy de `/api/` e `/admin/` para o Gunicorn, por isso o browser fala com uma só origem (`http://localhost`) e não há pedidos CORS; a SPA é compilada com `VITE_API_URL=""` (pedidos relativos). Em dev, a SPA (5173) fala com o runserver (8000) e o `CORS_ALLOWED_ORIGINS` continua a valer. Rejeitado: expor o Gunicorn noutra porta e abrir o CORS em produção.
38. **Nginx:** `try_files $uri $uri/ /index.html` para um F5 em `/cars/7` não dar 404; `/assets/` com cache de 1 ano (os ficheiros têm hash no nome) e o `index.html` com `no-cache`, para um deploy novo chegar logo; gzip; cabeçalhos de segurança num ficheiro incluído em cada `location` (um `add_header` numa `location` anula os herdados do `server`). Os estáticos do Django (admin) vêm de um volume partilhado com o backend, que os copia ao arrancar. O endereço do backend vai numa variável com `resolver 127.0.0.11 valid=10s` (o Nginx volta a resolver o IP depois de um `restart backend`) e `proxy_connect_timeout 5s` (com a API parada, a SPA mostra o erro com "Tentar de novo" em segundos).
39. **Imagem da API:** multi-stage com o uv (dependências numa camada própria, em cache enquanto o `uv.lock` não muda), Gunicorn com 3 workers, utilizador sem privilégios, `collectstatic` no build e ao arrancar. As migrações e o seed corriam-se à mão (`compose exec backend …`), como pedia o enunciado do M2; no M3 as migrações passaram para o arranque (decisão 51). O `factory-boy` passou para as dependências principais, porque o `seed` corre na imagem de produção.
40. **HTTPS em `settings.prod` ligado por omissão:** `DJANGO_HTTPS` (por omissão `True`) liga o redirect para HTTPS, os cookies `Secure` e o HSTS; o `.env.example` põe `False` para o compose local, que é HTTP. Um esquecimento nunca deixa uma produção a sério sem HTTPS, e o CI corre `check --deploy` com `DJANGO_HTTPS=True` (0 avisos). Rejeitado: tirar as regras do `prod.py` para o compose funcionar.
41. **Um projeto Compose para cada ficheiro:** `name: dwfa-grupo` no `compose.yaml` e `name: drivenow-prod` no `compose.prod.yaml` (o `COMPOSE_PROJECT_NAME` saiu do `.env.example`), para o compose de produção não reaproveitar o contentor nem o volume da base de dados de dev.
42. **CI com três jobs:** `test` (o backend do M1, o nome ficou igual por ser o check obrigatório do `main`; com a cobertura, decisão 44), `frontend` (gen:api sem diferenças, type-check, lint com regras de acessibilidade, formatação, Vitest com cobertura e build) e `docker` (extra: constrói as imagens, sobe o `compose.prod.yaml`, migra, semeia e testa por HTTP a SPA, um F5 numa rota, a API, o login e os cabeçalhos, incluindo a CSP; depois os testes e2e num browser, decisão 49; no fim, o relatório do Trivy).
43. **Bibliotecas novas:** `gunicorn` (servidor WSGI de produção; o `runserver` não é para isso) e `pytest-cov` (cobertura, só em dev); no frontend, além das da Ficha 04 (`openapi-fetch`, `openapi-typescript`, Pinia, Vue Router, Vitest), `@vitest/coverage-v8` (cobertura), `eslint-plugin-vuejs-accessibility` (regras de acessibilidade no lint), `axe-core` (testes de acessibilidade) e `@playwright/test` (testes e2e), todas só de desenvolvimento: nenhuma vai para o browser.
44. **Cobertura de testes com mínimo no CI (extra):** o backend falha abaixo de 95% (`[tool.coverage.report] fail_under` no `pyproject.toml`; mede o código da aplicação, sem testes, migrações nem settings; estava em 97%) e o frontend abaixo de 75% de linhas e instruções e 65% de ramos e funções (`vitest.config.ts`; estava em 83/73/75%). O resumo de cada run mostra as duas tabelas, e o relatório HTML do frontend fica nos artefactos. Os mínimos ficam abaixo do valor atual para travar descidas sem obrigar a testar código trivial. Rejeitado: só mostrar a percentagem, sem mínimo, que não impede ninguém de a deixar cair.
45. **Acessibilidade verificada (extra):** `eslint-plugin-vuejs-accessibility` no `check:lint` (labels, `alt`, roles; aceitamos o `<label>` que envolve o campo, que é HTML válido e acessível) e testes `axe-core` (WCAG 2.1 A e AA, sem o contraste, que o jsdom não calcula) nos ecrãs com formulários e listas, com os erros da API já à vista. Na moldura da app: o atalho "Saltar para o conteúdo" e, ao mudar de ecrã, o foco passa para o conteúdo, para o leitor de ecrã anunciar a página nova (numa SPA o browser não o faz); mudar só a pesquisa ou a página da lista não tira o foco do campo. Rejeitado: verificar à mão, ecrã a ecrã, que não apanha regressões.
46. **Segurança das imagens e do browser (extra):** a SPA envia `Content-Security-Policy` só com a própria origem (`default-src 'self'`, sem `unsafe-inline`: o build do Vite não tem scripts nem estilos inline) e `Cross-Origin-Opener-Policy: same-origin`; um script injetado ou de outro site não corre. A CSP não se aplica a `/api/` nem a `/admin/`, porque o Swagger carrega a interface de uma CDN. As imagens aplicam as correções de segurança publicadas depois da imagem base (`apt-get upgrade`, `apk upgrade`), a da API sai sem o `pip`, e o Nginx passou para a linha 1.30 (a 1.28 deixou de ser corrigida). O job `docker` corre o Trivy nas duas imagens (vulnerabilidades HIGH e CRITICAL com correção disponível: 0 quando o fizemos) e põe a tabela no resumo do run. Só relatório, de propósito: sai um CVE novo quase todos os dias, e o CI não deve ficar vermelho por isso na véspera de uma entrega. Rejeitado: falhar o CI com cada CVE novo.
47. **Entregas em atraso e resumo do gestor (extra):** uma entrega está em atraso quando ainda não foi entregue e a data prevista já passou. A API calcula-o num só sítio (`overdue_q()` em `deliveries/filters.py`), usado pelo filtro `?overdue=true`, pelo campo `is_overdue` e por `GET /deliveries/summary/`, que conta as entregas por estado e as em atraso numa só query (`COUNT … FILTER`), sobre o que o utilizador pode ver (o cliente só conta as suas). Na SPA, o gestor vê os quatro números no topo de `/deliveries`; cada um abre a lista já filtrada (o filtro fica no URL) e o atraso fica a vermelho. A API continua a recusar datas no passado: o atraso acontece com o tempo, por isso o `seed` põe uma entrega por concluir com a data de ontem, para o painel ter o que mostrar. Rejeitado: calcular os números na SPA, que só tem uma página de 20 entregas.
48. **Email ao cliente em cada passo da entrega (extra):** agendada (com a data, na hora de Lisboa, e a morada), saiu do stand e entregue (`deliveries/notifications.py`). As views chamam-no com `transaction.on_commit`: o email só sai depois de a mudança estar gravada, e um pedido recusado (400, 409) não avisa ninguém; um servidor de email em baixo fica no log e não estraga a resposta da API. Em dev e no compose local os emails vão para a consola (`docker compose -f compose.prod.yaml logs backend`); num deploy a sério basta `EMAIL_BACKEND=…smtp.EmailBackend` e o servidor no `.env`. O `seed` usa os serviços diretamente e não envia emails. Rejeitado: enviar dentro da transação, que avisava o cliente de mudanças que depois eram desfeitas.
49. **Testes e2e num browser a sério (extra):** três testes Playwright (`frontend/e2e/`) num Chromium, contra os contentores do `compose.prod.yaml` com o seed, no job `docker`: o catálogo com pesquisa, detalhe e F5; a rota privada → login → volta, a sessão depois de um F5 e um cliente numa rota de gestor → `/forbidden`; e o fluxo inteiro com dois utilizadores ao mesmo tempo (a Ana encomenda e paga; o gestor agenda, expede e conclui a entrega; a Ana vê-a entregue). Cada teste falha se a página tiver um erro de JavaScript ou uma violação da CSP. Se falhar, o run guarda o relatório com o trace (o passo a passo com a rede e a consola). Correm um de cada vez e sem repetições automáticas: um teste instável é para corrigir. Rejeitado: só testes com o `fetch` simulado, que não apanham um erro no Nginx, na CSP ou entre a SPA e a API.

## M3 — tarefas assíncronas, desempenho e observabilidade

O Celery é o da Ficha 05 (tag [`ficha-05`](https://github.com/diogofcpereira/isla-dwfa-ecommerce/tree/ficha-05), que ainda tinha o domínio antigo), adaptado ao DriveNow; o middleware de medição e os logs são os da Ficha 06, que entrou no `main` antes do resto do M3.

50. **Celery com Redis, só para o que não cabe num pedido:** o recibo por email (depende de um servidor que pode falhar) e a exportação para CSV (segundos com 50 000 encomendas). O Redis `/0` tem a fila e os resultados e o `/1` a cache, para limpar uma sem apagar a outra. `appendonly yes`: um recibo na fila sobrevive a um restart do Redis. Rejeitado: threads dentro do Gunicorn, que se perdem num restart e não se repetem; RabbitMQ, mais um serviço quando já precisávamos de uma cache partilhada.
51. **Migrações no arranque do `backend`, e só lá:** `migrate && collectstatic && gunicorn`. Se uma migração falhar, o contentor pára e nunca se serve código novo sobre tabelas antigas. O `worker` e o `beat` são a mesma imagem com outro comando e esperam pelo `backend` saudável. Rejeitado: um serviço `migrate` à parte, porque o `up --wait` de algumas versões do Compose dá erro quando um contentor termina, mesmo com sucesso. Com mais do que uma réplica do `backend`, passava a ser um passo do deploy.
52. **Health check com o Redis:** `/api/health/` faz uma leitura ao PostgreSQL e outra ao Redis e diz qual falhou; 503 se algum não responder. Sem Redis não há login (o limite de tentativas vive na cache), por isso o contentor não está pronto. O catálogo continua a responder.
53. **O recibo sai uma vez:** a tarefa bloqueia o `Payment` (`select_for_update`), sai se `receipt_sent_at` já estiver preenchido, envia e preenche-o, tudo na mesma transação. O broker entrega a mensagem pelo menos uma vez; duas entregas dão um email. Limite conhecido: se o processo morrer entre o envio e o commit, a repetição envia um segundo recibo; preferimos um recibo a mais a nenhum. Repete-se só com erros transitórios (SMTP, rede), 3 vezes, com espera crescente.
54. **Enfileirar depois do commit:** `transaction.on_commit`; dentro da transação, o worker podia procurar um pagamento que ainda não existia. Se o Redis estiver em baixo nesse instante, o pagamento fica feito (200, em menos de um segundo: por omissão, o Celery insistia durante 19 segundos e acabava num 500), o erro vai para o log e o cliente pode pedir o recibo outra vez (`POST /orders/{id}/receipt/`; 409 se já saiu).
55. **Exportação com 202:** `POST /reports/orders/` responde logo com o `Location` do estado; a SPA pergunta de segundo a segundo, durante 5 minutos no máximo, e pára se o utilizador sair do ecrã. O CSV fica 1 hora no Redis, porque o worker e a API não partilham disco. Só quem pediu vê o estado e o ficheiro; para os outros é 404, também para o gestor. Um username que comece por `=`, `+`, `-` ou `@` leva um apóstrofo, para o Excel não o ler como fórmula. Com a fila em baixo, 503. Rejeitado: WebSocket, que obrigava a trocar o Gunicorn por um servidor ASGI para mostrar uma barra de progresso.
56. **`GET /orders/`, o total numa subquery:** estava em 199 ms na BD com 50 000 encomendas, por causa de um `JOIN` com `GROUP BY` antes do `LIMIT 20`. Com a subquery correlacionada e o índice em `-created_at` ficou em 9,5 ms, com as mesmas 5 queries ([`docs/ficha-06.md`](ficha-06.md)). Rejeitado: guardar o total numa coluna, que passava a ter de se atualizar em cada mudança de linha; e pôr a lista em cache, que escondia a query lenta e mostrava estados antigos.
57. **Seletor de viaturas com pesquisa remota:** quem filtra é a API (`?search=&is_active=true`, 20 de cada vez), com 300 ms de espera depois da última tecla e descartando as respostas atrasadas. Substitui a lista completa do M2 (até 10 páginas) e serve também os test drives, que só mostravam as primeiras 20 viaturas. Segue o padrão combobox do WAI-ARIA, verificado com o axe-core. Rejeitado: uma biblioteca de componentes, só para um campo.
58. **Cancelar em vez de apagar:** `POST /orders/{id}/cancel/` devolve o stock e deixa a encomenda no histórico. O `DELETE` do M1 continua na API, mas a SPA deixou de o usar. Pagar e cancelar ao mesmo tempo: a linha está bloqueada e o segundo leva 409.
59. **Do pagamento à entrega sem becos:** cada encomenda paga tem um link para a sua entrega; se ainda não houver, o gestor segue dali para o agendamento, com a encomenda já escolhida. `?has_delivery=false` tira da lista as já agendadas, que antes tapavam as que faltavam.
60. **Moderar o que se leu:** o gestor envia o `updated_at` da versão que tinha à frente; se o autor a editou entretanto, 409 e o ecrã oferece a versão atual. Sem isto, "Aprovar" podia publicar um texto que ninguém leu. Rejeitado: bloquear a avaliação enquanto o gestor a lê, que prendia o autor se o gestor se fosse embora.
61. **Um horário ocupado é o mesmo problema com 400 ou 409:** 400 se já estava ocupado quando se verificou, 409 se alguém ficou com ele entre a verificação e a gravação. Na SPA os dois aparecem no campo da hora e o resto do formulário fica como estava. Depois de um 409 numa ação do gestor, a lista atualiza-se.
62. **Mensagens em português:** `LANGUAGE_CODE = "pt-pt"` traduz as do Django e do DRF; três (401, 403 e 429) têm frase nossa, porque a tradução do DRF está em português do Brasil ou incompleta. Era o ponto que o `docs/m2.md` deixava para o M3.
63. **`check --deploy`:** com `DJANGO_HTTPS=True` (o valor por omissão) dá 0 avisos, e o CI falha se aparecer algum. Com o `.env.example`, que desliga o HTTPS porque o compose local é HTTP, dá quatro, todos pela mesma razão:
    - `security.W004` (HSTS): ligá-lo em HTTP não tem efeito e, se o browser o guardasse para `localhost`, estragava os outros projetos locais.
    - `security.W008` (redirect para HTTPS): não há HTTPS para onde redirecionar.
    - `security.W012` e `security.W016` (cookies de sessão e CSRF só por HTTPS): em HTTP o browser não os enviava e o login no admin deixava de funcionar.
    O health check e o `/metrics` ficam fora do redirect (`SECURE_REDIRECT_EXEMPT`), porque se chamam por HTTP dentro da rede do Compose.
64. **Encomendas por pagar expiram (extra):** ao fim de 48 horas (`ORDER_EXPIRES_HOURS`) são canceladas e o stock volta; a SPA mostra o prazo. O `beat` põe a tarefa na fila de 15 em 15 minutos e o worker cancela cada uma na sua transação, com a mesma função do botão. Rejeitado: agendar uma tarefa por encomenda (`eta`), que deixava milhares de mensagens dois dias na fila.
65. **Prometheus e Grafana (extra):** o middleware da Ficha 06 passa os mesmos números às métricas. A `view` é o nome da rota, nunca o URL, para não haver uma série por encomenda. Com 3 processos do Gunicorn, os contadores vivem em ficheiros partilhados (`gunicorn.conf.py`); era a razão por que, na ficha, tínhamos escolhido só o log. Os recibos por enviar leem-se da base de dados em cada recolha, porque um worker parado não avisa que parou. O Nginx não expõe o `/metrics`. Só arrancam com `--profile monitoring`: quem corre o projeto não precisa deles.
66. **Aplicação instalável (extra):** o service worker guarda só a aplicação (HTML, JS, CSS e ícones), nunca `/api/`: num computador partilhado, as encomendas de uma pessoa não podem ficar para a seguinte. A lista de ficheiros é gerada no build (`frontend/pwa/plugin.ts`) e a versão muda com ela. Rejeitado: o `vite-plugin-pwa`, que trazia o Workbox para fazer o mesmo que dois ficheiros de 72 linhas ao todo.
67. **Testes sem Redis, e2e com ele:** nos testes do backend as tarefas correm no próprio processo (`CELERY_TASK_ALWAYS_EAGER`), por isso não provam que a fila funciona. Provam-no os testes e2e, no CI, contra os contentores: se o worker não arrancar, o do recibo falha.
68. **Bibliotecas novas:** `celery[redis]` (a fila) e `prometheus-client` (as métricas). No frontend, nenhuma.
