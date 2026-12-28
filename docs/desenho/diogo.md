# Desenho do M3 — Diogo Pereira

Recibo por email, lista de encomendas, seletor de viaturas e percurso da encomenda.
Auxiliado com o Claude e revisto por Diogo Pereira (ver a declaração de IA no [README](../../README.md)).

## 1. O recibo por email (tarefa Celery)

```text
SPA ── POST /orders/12/pay/ ──► API ── grava o pagamento ── COMMIT ── 200 ──► SPA: "A enviar o recibo…"
                                                              │
                                                              └─► Redis (fila) ─► worker ─► email
                                                                                    │
SPA ── GET /orders/12/ (de 1,5 em 1,5 s) ◄── receipt_sent_at preenchido ◄───────────┘
```

- **Quando é que a tarefa é enfileirada, e porquê aí e não dentro da transação?**
  No `transaction.on_commit` da view `pay`. Dentro da transação, o worker podia pegar na mensagem
  antes do commit e procurar um pagamento que ainda não existe. E, se a transação fosse desfeita, o
  cliente recebia o recibo de um pagamento que não aconteceu.
- **O que acontece se o worker receber a mesma mensagem duas vezes?**
  Sai um só email. A tarefa bloqueia a linha do `Payment` (`select_for_update`) e olha para o
  `receipt_sent_at`: se já tem data, acaba sem enviar. Dois workers ao mesmo tempo também não enviam
  dois, porque o segundo espera pelo commit do primeiro. Fica um caso por cobrir: o processo morrer
  entre o envio e o commit. Aí sai um segundo recibo, o que é preferível a não sair nenhum.
- **E se o servidor de email falhar?**
  Repete até 3 vezes, com espera crescente, mas só para erros de rede ou de SMTP. Um pagamento que
  não existe falhava igual das quatro vezes, por isso esse erro não se repete.
- **O que acontece ao pagamento se o Redis estiver em baixo nesse instante?**
  Nada: já está gravado e a API responde 200. O erro fica no log (`receipt_not_enqueued`) e o
  recibo pode voltar a pedir-se com `POST /orders/{id}/receipt/`, que dá 409 se já tiver saído.
- **O que vê o cliente no ecrã, entre pagar e o recibo sair?**
  Primeiro "Encomenda #12 paga", logo que a API responde. No cartão, "A enviar o recibo por email…",
  que passa a "Recibo enviado por email em …" quando sair. Ao fim de 15 segundos sem novidades, o
  ecrã pára de perguntar e mostra o botão "Enviar recibo".

## 2. A lista de encomendas (`GET /api/v1/orders/`, 216 ms na BD)

- **O que diz a medição de base: muitas queries ou uma query lenta?**
  Uma query lenta. São 5 queries, tenha a lista 5 ou 20 encomendas, por isso não há N+1 e um
  `select_related` não resolvia nada. Quase todo o tempo está no total: `annotate(Sum(...))` junta as
  50 000 encomendas às linhas delas e agrupa tudo, para depois ficar com 20.
- **O que muda no SQL, e porque é que isso ajuda com `LIMIT 20`?**
  O total passa para uma subquery correlacionada, que o PostgreSQL só calcula para as 20 encomendas
  que devolve. E um índice em `-created_at` dá-lhe essas 20 já por ordem, sem ordenar as 50 000.
  A ordem importa: enquanto houver `GROUP BY`, o índice não é usado.
- **Como se garante que não volta atrás?**
  Um teste conta as queries com 5 e com 20 encomendas, e outro falha se o `JOIN` com as linhas
  reaparecer. O tempo não se testa no CI, porque depende da máquina: mede-se com `scripts/measure.py`.

## 3. O seletor de viaturas com pesquisa remota

- **Quem filtra: o browser ou a API? Com que endpoint e que parâmetros?**
  A API: `GET /api/v1/cars/?search=golf&is_active=true`, que já existia e devolve 20 de cada vez. No
  M2, o formulário descarregava até 10 páginas do catálogo e filtrava no browser; com mais de 200
  viaturas, algumas nunca apareciam.
- **Quantos pedidos saem quando alguém escreve "golf" depressa? Como se garante?**
  Um. Só se pergunta 300 ms depois da última tecla. Se mesmo assim houver dois pedidos no ar, o
  `useFetch` numera-os e só o mais recente escreve no ecrã: a resposta atrasada de "gol" não apaga a
  de "golf". Um teste do Vitest prova cada uma das duas coisas.
- **Como se usa só com o teclado?**
  Segue o padrão combobox do WAI-ARIA: as setas percorrem a lista, Enter escolhe, Esc fecha. O foco
  fica sempre no campo e o `aria-activedescendant` diz ao leitor de ecrã que opção está realçada. Com
  a lista aberta, Enter escolhe e não envia o formulário.
- **O que acontece a quem escreve e não escolhe?**
  O formulário não vai à API. Aparece "Escolhe uma viatura da lista." na linha certa.

## 4. O percurso da encomenda, sem becos sem saída

```text
                 cliente: Pagar            gestor: Agendar, Expedir, Concluir
   pendente ───────────────────► paga ────────────────────────────────────► entregue
      │
      │ cliente ou gestor: Cancelar encomenda
      │ sozinha, ao fim de 48 horas (extra)
      ▼
  cancelada   (o stock volta; a encomenda fica no histórico)
```

- **Para cada estado, qual é o passo seguinte no ecrã do cliente? E no do gestor?**

  | Estado | Cliente | Gestor |
  |---|---|---|
  | pendente | Pagar ou cancelar | O mesmo, em nome do cliente |
  | paga | Ver a entrega; pedir o recibo se não saiu | Ver a entrega e, se não houver, agendá-la |
  | entregue | Ver a entrega; avaliar a viatura | Ver a entrega |
  | cancelada | Nenhum: é um estado final | Nenhum |

- **Porquê cancelar, se já se podia apagar?**
  Apagar não deixa rasto, e o estado "Cancelada" existia desde o M1 sem ninguém lá poder chegar.
- **E se alguém pagar e cancelar ao mesmo tempo?**
  As duas ações bloqueiam a linha da encomenda. A segunda já encontra o estado mudado e leva 409.
- **O que é que a API pode recusar no ecrã das entregas?**
  403 a quem deixou de ser gestor e 409 se a entrega já mudou noutra janela. Os dois aparecem na
  linha, sem perder a lista. Com a API em baixo, o ecrã mostra o erro e "Tentar de novo".

## 5. O que mudou em relação a este desenho

- **Redis em baixo.** A primeira versão gravava o pagamento, mas ficava 19 segundos a tentar ligar-se
  ao Redis e acabava num erro 500. Só se viu ao parar o contentor a sério: o teste simulava o erro
  errado. Agora desiste depressa e responde 200 em menos de um segundo.
- **Agendar a entrega.** O formulário lista as 20 encomendas pagas mais antigas. Com 50 000 na base de
  dados, a que se acabou de pagar não aparecia. O link "Agendar a entrega" passou a levar a encomenda
  no endereço (`?order=12`), já escolhida.
- **Seletor.** O aviso "Mais 25 viaturas: escreve para encontrar…" ficava tapado pela própria lista;
  passou para cima dela.
