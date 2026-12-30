// research/k6/screen.js — os dois ecrãs do TI nas variantes A, B, C e C0.
//
//   k6 run research/k6/screen.js -e SCREEN=lista -e VARIANT=A -e VUS=10 -e OUT=a-1.json
//
// SCREEN:  lista   (20 encomendas, com cliente, viaturas e total)
//          detalhe (uma encomenda → linhas → viatura → marca)
// VARIANT: A  (REST por recursos), B (REST dedicada ao ecrã),
//          C  (GraphQL com optimizer), C0 (GraphQL sem optimizer)
// Dois cenários seguidos com os mesmos utilizadores virtuais: "warmup" (não conta) e "measure".
// Só as métricas com {scenario:measure} entram nos resultados. Sem pausa entre ecrãs: cada
// utilizador pede o ecrã seguinte assim que o anterior acaba (carga fechada).
import { check, group } from 'k6';
import exec from 'k6/execution';
import http from 'k6/http';

const BASE = __ENV.BASE_URL || 'http://localhost';
const SCREEN = __ENV.SCREEN || 'lista';
const VARIANT = (__ENV.VARIANT || 'A').toUpperCase();
const VUS = Number(__ENV.VUS || 50);
const WARMUP = __ENV.WARMUP || '15s';
const DURATION = __ENV.DURATION || '60s';
const USER = __ENV.USERNAME || 'gestor';
const PASSWORD = __ENV.PASSWORD || 'drivenow-demo-2026';
// Página 50: as primeiras páginas são as encomendas do seed de demonstração (10 clientes); a
// partir daí são as do seed_big, com 20 clientes diferentes por página (1 + 20 pedidos em A).
const PAGE = Number(__ENV.PAGE || 50);
const OFFSET = (PAGE - 1) * 20;
const GRAPHQL = { C: '/api/ti/graphql/', C0: '/api/ti/graphql-no-opt/' };

const LIST_QUERY = `{ orders(pagination: {offset: ${OFFSET}, limit: 20}) { totalCount results {
  id status createdAt total
  customer { id username }
  items { carName quantity unitPrice }
} } }`;

const DETAIL_QUERY = `query ($pk: ID!) { order(pk: $pk) {
  id status createdAt total
  customer { id username }
  items { quantity unitPrice car { id model version year fuel brand { name } } }
} }`;

const MEASURE = '{scenario:measure}';

export const options = {
  tags: { variant: VARIANT },
  // batchPerHost: 6 ligações ao mesmo servidor, como um browser em HTTP/1.1 (só conta em A).
  batchPerHost: 6,
  scenarios: {
    warmup: { executor: 'constant-vus', vus: VUS, duration: WARMUP, gracefulStop: '0s' },
    measure: {
      executor: 'constant-vus',
      vus: VUS,
      duration: DURATION,
      startTime: WARMUP,
      gracefulStop: '90s', // o último ecrã de cada utilizador acaba: não há ecrãs a meio
    },
  },
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
  // Os limiares servem para o k6 calcular as submétricas só do cenário "measure".
  thresholds: {
    [`group_duration${MEASURE}`]: ['max>=0'],
    [`data_received${MEASURE}`]: ['count>=0'],
    [`http_reqs${MEASURE}`]: ['count>=0'],
    [`iterations${MEASURE}`]: ['count>=0'],
    [`checks${MEASURE}`]: ['rate>0.99'],
  },
};

function params(token) {
  return {
    headers: {
      Authorization: `Bearer ${token}`,
      'Accept-Encoding': 'gzip', // como um browser: o Nginx comprime as respostas JSON > 1 kB
      'Content-Type': 'application/json',
    },
  };
}

export function setup() {
  const r = http.post(
    `${BASE}/api/v1/auth/token/`,
    JSON.stringify({ username: USER, password: PASSWORD }),
    { headers: { 'Content-Type': 'application/json' } },
  );
  if (r.status !== 200) throw new Error(`login falhou: HTTP ${r.status} (429 = esperar 1 min)`);
  const token = r.json('access');
  // As 20 encomendas da página medida: o detalhe percorre-as por ordem, as mesmas em cada
  // variante e em cada repetição.
  const list = http.get(`${BASE}/api/v1/orders/?page=${PAGE}`, params(token));
  return { token, orders: list.json('results.#.id') };
}

const ok = (r) => r.status === 200;
const get = (path, p) => ['GET', `${BASE}${path}`, null, p];

const screens = {
  lista: {
    A(p) {
      const list = http.get(`${BASE}/api/v1/orders/?page=${PAGE}`, p);
      check(list, { 'lista 200': ok });
      // A SPA pede cada cliente uma vez, mesmo que tenha duas encomendas na página.
      const ids = [...new Set(list.json('results.#.customer') || [])];
      const responses = http.batch(ids.map((id) => get(`/api/v1/customers/${id}/`, p)));
      check(responses, { 'clientes 200': (rs) => rs.every(ok) });
    },
    B(p) {
      const r = http.get(`${BASE}/api/ti/screens/orders/?page=${PAGE}`, p);
      check(r, { 'ecrã 200': (x) => ok(x) && x.json('results.#') === 20 });
    },
    graphql(p, path) {
      const r = http.post(`${BASE}${path}`, JSON.stringify({ query: LIST_QUERY }), p);
      check(r, {
        'graphql 200 sem erros': (x) =>
          ok(x) && !x.json('errors') && x.json('data.orders.results.#') === 20,
      });
    },
  },
  detalhe: {
    A(p, id) {
      const order = http.get(`${BASE}/api/v1/orders/${id}/`, p);
      check(order, { 'encomenda 200': ok });
      // O cliente e as viaturas só se conhecem depois da encomenda: duas idas ao servidor.
      const cars = [...new Set(order.json('items.#.car') || [])];
      const responses = http.batch([
        get(`/api/v1/customers/${order.json('customer')}/`, p),
        ...cars.map((car) => get(`/api/v1/cars/${car}/`, p)),
      ]);
      check(responses, { 'cliente e viaturas 200': (rs) => rs.every(ok) });
    },
    B(p, id) {
      const r = http.get(`${BASE}/api/ti/screens/orders/${id}/`, p);
      check(r, { 'ecrã 200': (x) => ok(x) && x.json('items.#') > 0 });
    },
    graphql(p, path, id) {
      const body = JSON.stringify({ query: DETAIL_QUERY, variables: { pk: id } });
      const r = http.post(`${BASE}${path}`, body, p);
      check(r, {
        'graphql 200 sem erros': (x) =>
          ok(x) && !x.json('errors') && x.json('data.order.items.#') > 0,
      });
    },
  },
};

export default function (data) {
  const n = exec.scenario.iterationInTest;
  // O run.py espera por esta linha para começar a contar o CPU dos contentores.
  if (exec.scenario.name === 'measure' && n === 0) console.log('TI-MEASURE-START');
  const p = params(data.token);
  const id = data.orders[n % data.orders.length];
  const screen = screens[SCREEN];
  if (!screen) throw new Error(`SCREEN desconhecido: ${SCREEN}`);
  group('ecra', () => {
    if (VARIANT in GRAPHQL) screen.graphql(p, GRAPHQL[VARIANT], id);
    else if (screen[VARIANT]) screen[VARIANT](p, id);
    else throw new Error(`VARIANT desconhecida: ${VARIANT}`);
  });
}

export function handleSummary(data) {
  const g = data.metrics[`group_duration${MEASURE}`].values;
  const line = `p95 ${g['p(95)'].toFixed(1)} ms · mediana ${g.med.toFixed(1)} ms`;
  return { [__ENV.OUT || 'k6-summary.json']: JSON.stringify(data), stdout: line };
}
