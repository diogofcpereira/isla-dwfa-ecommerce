# Desenho do M3 — Filipe Cardoso

Exportação das encomendas, moderação e aplicação instalável.
Auxiliado com o Claude e revisto por Filipe Cardoso (ver a declaração de IA no [README](../../README.md)).

## 1. A exportação das encomendas

```text
SPA ── POST /reports/orders/ {"status": "paid"} ──► API ── põe na fila ──► 202 {"id", "status_url"}
                                                              │
                                                              ▼
                                                           worker ── escreve o CSV ──► Redis (1 hora)
                                                              │ de 500 em 500 linhas: progresso
SPA ── GET /tasks/<id>/ (de segundo a segundo) ◄──────────────┘
SPA ── GET /reports/orders/<id>/file/ ──► o ficheiro
```

- **Porque é que `POST /reports/orders/` responde 202 e não 200 com o ficheiro?**
  Exportar 50 000 encomendas demora segundos. Com um 200, um dos três processos do Gunicorn ficava
  preso esse tempo todo, e o utilizador olhava para um ecrã parado. O 202 diz "aceite, ainda não está
  feito", e o cabeçalho `Location` diz onde perguntar.
- **De quanto em quanto tempo pergunta a SPA pelo progresso, e quando é que para de perguntar?**
  De segundo a segundo. Pára em quatro casos: a tarefa acabou, falhou, passaram 5 minutos (o mesmo
  limite que o worker dá à tarefa), ou o utilizador saiu do ecrã.
- **Porque não um WebSocket?**
  Obrigava a trocar o Gunicorn por um servidor ASGI e a manter ligações abertas, para mostrar uma
  barra de progresso durante três segundos.
- **Quem pode ver o estado e descarregar o ficheiro? O que recebe outra pessoa: 403 ou 404?**
  Só quem pediu; nem o gestor vê a exportação de um cliente. As outras pessoas recebem 404, como nas
  encomendas: um 403 confirmava que a exportação existe.
- **Que encomendas entram no ficheiro?**
  As mesmas da lista, com a mesma função (`visible_orders`): o cliente exporta as suas, o gestor
  todas. Se o ecrã estiver filtrado por estado, a exportação leva o mesmo filtro.
- **Onde fica o ficheiro entre o worker (um contentor) e a API (outro)? Durante quanto tempo?**
  No Redis, durante 1 hora. Os dois contentores não partilham disco. Com 50 000 encomendas o CSV tem
  cerca de 2,5 MB, por isso cabe bem. Um volume partilhado obrigava a apagar ficheiros antigos à mão;
  no Redis, desaparecem sozinhos.
- **O que é preciso para o Excel em português abrir o ficheiro sem perguntas?**
  Ponto e vírgula entre colunas, vírgula decimal e o BOM no início, para os acentos. Um nome de
  utilizador que comece por `=`, `+`, `-` ou `@` leva um apóstrofo antes: sem isso, o Excel lia-o como
  uma fórmula.

## 2. A moderação

- **Que pedidos tem a API de recusar, a quem, e com que código (401, 403, 404, 409)?**

  | Quem | O que tenta | Código |
  |---|---|---|
  | anónimo | moderar | 401 |
  | cliente | moderar, mesmo a sua própria avaliação | 403 |
  | cliente | mudar o `status` com um `PATCH` à sua avaliação | 200, mas o estado não muda: é só de leitura |
  | cliente | ver ou editar uma avaliação pendente de outro | 404 |
  | gestor | pôr uma avaliação de volta a "pendente" | 400: só se aprova ou oculta |
  | gestor | aprovar um texto que o autor mudou entretanto | 409 |

  Os testes confirmam também que a avaliação ficou como estava: um 403 que na mesma gravasse alguma
  coisa passava num teste que só olhasse para o código.
- **O autor edita o comentário enquanto o gestor o está a ler. O que devia acontecer ao "Aprovar"?**
  Não pode publicar um texto que o gestor não leu. O ecrã envia o `updated_at` da versão que tem à
  vista; se a avaliação mudou, a API responde 409 e nada é aprovado. A alternativa era bloquear a
  avaliação enquanto o gestor a lê, mas o autor ficava preso se o gestor fechasse o browser.
- **O que mostra o ecrã em cada uma dessas recusas?**
  No 403, a mensagem da API na linha dessa avaliação, com os botões na mesma ativos. No 409, a
  mensagem e o botão "Ver a versão atual", que troca o texto pelo novo; o gestor lê e decide outra vez.
  Com a API em baixo, o erro no lugar da lista e "Tentar de novo".
- **E quando há mais de 20 avaliações pendentes?**
  A lista passa a ter páginas. Aprovar tira avaliações do filtro "pendentes" e as da página seguinte
  sobem um lugar: se já se decidiu alguma, "Seguinte" repete a mesma página, para não saltar nenhuma.

## 3. A aplicação instalável (valorização)

- **O que fica guardado no browser, e o que nunca pode lá ficar?**
  Fica a aplicação: HTML, JavaScript, CSS e ícones, que são iguais para toda a gente. Nunca fica nada
  de `/api/`. Num computador partilhado, as encomendas de uma pessoa não podem aparecer à seguinte, e
  um stock antigo levava alguém a encomendar o que já não há.
- **O que vê quem abre a aplicação sem rede?**
  A aplicação abre, com o aviso "Sem ligação à internet". Sem rede não se renova a sessão, por isso um
  ecrã privado mostra o login; quando a rede volta, a sessão recupera-se sozinha e o utilizador volta
  ao ecrã onde estava.
- **Como é que alguém recebe uma versão nova?**
  Cada build escreve no `sw.js` a lista dos ficheiros e uma versão calculada a partir dela. Quando
  muda, o browser descarrega a versão nova e apaga a antiga. O Nginx serve o `sw.js` sem cache, senão
  o browser podia não dar pela mudança.

## 4. O que mudou em relação a este desenho

- **Fila em baixo.** Com o Redis parado, pedir uma exportação dava um erro 500 ao fim de 19 segundos.
  Passou a responder logo 503, com uma mensagem que o ecrã mostra.
- **Dois ficheiros em vez de um.** O CSV e a API da exportação começaram juntos. A tarefa precisava do
  CSV e a API precisava da tarefa, um import circular. Ficaram em `exports.py` e `reports.py`.
- **Tipos da SPA.** Com o estado da encomenda também num pedido, o drf-spectacular já não sabia que
  nome dar ao tipo e avisava. O nome que a SPA usa, `OrderStatusEnum`, ficou fixo nos settings.
