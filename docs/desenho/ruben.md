# Desenho do M3 — Rúben Afonso

Arranque em produção, test drives e painel.
Auxiliado com o Claude e revisto por Rúben Afonso (ver a declaração de IA no [README](../../README.md)).

## 1. O arranque em produção

```text
   db ──────┐
            ├──► backend ──────────────────► web ──► http://localhost
   redis ───┘    1. migrate                  Nginx: a SPA e o proxy da API
                 2. collectstatic
                 3. Gunicorn (3 processos)
                    │
                    ├──► worker   recibos e exportações
                    └──► beat     de 15 em 15 min, encomendas por pagar fora do prazo

   Cada seta quer dizer "só arranca quando o anterior estiver saudável".
```

- **Onde correm as migrações, e porque é que o worker não as pode correr também?**
  No arranque do `backend`, antes do Gunicorn. O worker é a mesma imagem com outro comando; se também
  migrasse, os dois podiam tentar criar a mesma tabela ao mesmo tempo. Por isso espera pelo `backend`
  saudável, e nessa altura as tabelas já existem.
- **E se uma migração falhar?**
  O contentor pára, o Gunicorn não arranca, e o `web` não chega a abrir. Vê-se logo no
  `up --wait`, em vez de se descobrir mais tarde com código novo sobre tabelas antigas.
- **O que tem de estar a funcionar para o `/api/health/` responder 200?**
  O PostgreSQL e o Redis. A resposta diz qual dos dois falhou. O worker fica de fora: tem o seu próprio
  health check, um `ping` pela fila, e a API continua a servir pedidos sem ele.
- **Se o Redis cair com a aplicação no ar, o que deixa de funcionar e o que continua?**

  | Deixa de funcionar | Continua |
  |---|---|
  | O login, porque o limite de tentativas vive na cache | O catálogo, e tudo o que faz quem já entrou |
  | A exportação (503) | Pagar: o pagamento fica gravado e o recibo pede-se depois |

- **O que acontece a um recibo que estava na fila?**
  Fica em disco (`appendonly yes`) e é enviado quando o Redis voltar.

## 2. Os test drives

- **Um horário ocupado pode dar 400 ou 409. Qual é a diferença entre os dois casos?**
  400 se já estava ocupado quando a API verificou. 409 se estava livre nesse momento e outro cliente o
  gravou antes: quem apanha esse caso é a restrição única da base de dados. A diferença interessa à
  API; para quem marca, o problema é o mesmo, e por isso o ecrã mostra os dois no campo da hora.
- **Que ações tem o gestor, a partir de que estado, e o que recebe se o estado já mudou?**

  ```text
  pedido ── gestor: Confirmar ──► confirmado ── cliente: Cancelar ──► cancelado
     ├───── gestor: Recusar ────► recusado
     └───── cliente: Cancelar ──► cancelado
  ```

  Só decide pedidos por responder. Se o cliente cancelou entretanto, ou se outro gestor já decidiu,
  recebe 409.
- **O que mostra o ecrã em cada recusa, e o que acontece ao que o cliente já tinha escrito?**

  | Recusa | O que se vê |
  |---|---|
  | 400 ou 409 ao marcar | O erro no campo da hora. A viatura, o dia e as notas ficam: basta mudar a hora |
  | 409 a confirmar ou recusar | A mensagem na linha, e a lista atualiza-se para o estado verdadeiro |
  | 403 | A mensagem na linha; o pedido continua por decidir |
  | API em baixo | O erro no lugar da lista e "Tentar de novo", com os mesmos filtros |

- **Que viaturas se podem escolher?**
  Todas as que estão à venda, com a pesquisa remota do seletor da nova encomenda. No M2, o formulário
  só mostrava as primeiras 20.

## 3. O painel e os alertas (valorização)

- **Que três perguntas se respondem só de olhar para o painel?**
  1. A aplicação está bem? (no ar, percentagem de erros, tempo de resposta)
  2. Que view está lenta, e é por causa das queries? (duração e queries por pedido, lado a lado)
  3. O negócio está a andar? (encomendas pagas, euros recebidos, recibos por enviar)
- **Quando é que um alerta deve disparar? E quando seria só ruído?**
  Quando alguém tem de fazer alguma coisa. São quatro, cada um com a ação escrita: API em baixo,
  recibos parados há mais de um minuto, mais de 5% de erros 5xx, e uma view acima de 500 ms. Um 404 ou
  um 409 não contam como erro: é a API a responder bem. E todos esperam um pouco antes de disparar,
  para um pico de segundos não acordar ninguém.
- **Porque é que os recibos por enviar se contam na base de dados, e não no worker?**
  Porque um worker parado não avisa que parou.
- **Quem pode ver o `/metrics`? Porquê?**
  Só a rede interna do Compose. Mostra quantas encomendas se vendem e que rotas existem, e isso não é
  para o público. O Nginx não o encaminha: quem abrir `http://localhost/metrics` recebe a SPA. O
  Prometheus e o Grafana só abrem portas no próprio computador (`127.0.0.1`).

## 4. O que mudou em relação a este desenho

- **Dois clientes ao mesmo tempo.** O primeiro teste fazia dois pedidos em paralelo a sério. Para isso,
  o Django limpa a base de dados no fim e apagava o grupo `gestores`, que vem de uma migração: os
  testes seguintes falhavam. Passou a simular só o momento em que a verificação já não vê o horário.
- **Falso alarme.** Os pagamentos criados pelo `seed` e pelo `seed_big` não tinham recibo: eram 35 000
  por enviar, e o alerta ficava sempre ligado. Os dois passaram a marcá-los como enviados.
- **Logs.** O Gunicorn escrevia uma linha de texto por pedido ao lado da nossa em JSON. A dele saiu.
