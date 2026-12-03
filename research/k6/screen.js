// research/k6/screen.js — o ecrã "lista de 20 encomendas" nas três variantes do TI.
//
//   k6 run research/k6/screen.js -e VARIANT=A -e BASE_URL=http://localhost -e OUT=a-1.json
//
// VARIANT: A (REST por recursos: lista + um pedido por cliente), B (REST dedicada),
//          C (GraphQL com optimizer), C0 (GraphQL sem optimizer: cenário de controlo).
// Dois cenários seguidos com os mesmos 50 utilizadores virtuais: "warmup" (15 s, não conta)
// e "measure" (60 s). Só as métricas com {scenario:measure} entram nos resultados.
import http from 'k6/http';
import { check, group } from 'k6';

const BASE = __ENV.BASE_URL || 'http://localhost';
const VARIANT = (__ENV.VARIANT || 'A').toUpperCase();
const VUS = Number(__ENV.VUS || 50);
const WARMUP = __ENV.WARMUP || '15s';
const DURATION = __ENV.DURATION || '60s';
const USER = __ENV.USERNAME || 'gestor';
const PASSWORD = __ENV.PASSWORD || 'drivenow-demo-2026';
// Página 50 nas três variantes: as primeiras páginas são as 30 encomendas do seed de
// demonstração (10 clientes, datas de agora); a partir daí são as do seed_big, com 20
// clientes diferentes por página, que é o caso que a pergunta descreve (1 + 20 pedidos).
const PAGE = Number(__ENV.PAGE || 50);
const OFFSET = (PAGE - 1) * 20;

const QUERY = `{ orders(pagination: {offset: ${OFFSET}, limit: 20}) { totalCount results {
  id status createdAt total
  customer { id username }
  items { carName quantity unitPrice }
} } }`;

const MEASURE = '{scenario:measure}';

export const options = {
  tags: { variant: VARIANT },
  scenarios: {
    warmup: { executor: 'constant-vus', vus: VUS, duration: WARMUP, gracefulStop: '0s' },
    measure: {
      executor: 'constant-vus',
      vus: VUS,
      duration: DURATION,
      startTime: WARMUP,
      gracefulStop: '10s',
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

export function setup() {
  const r = http.post(
    `${BASE}/api/v1/auth/token/`,
    JSON.stringify({ username: USER, password: PASSWORD }),
    { headers: { 'Content-Type': 'application/json' } },
  );
  if (r.status !== 200) throw new Error(`login falhou: HTTP ${r.status} (429 = esperar 1 min)`);
  return { token: r.json('access') };
}

function params(token) {
  return {
    headers: {
      Authorization: `Bearer ${token}`,
      'Accept-Encoding': 'gzip', // como um browser: o Nginx comprime as respostas JSON > 1 kB
      'Content-Type': 'application/json',
    },
  };
}

function screenA(p) {
  const list = http.get(`${BASE}/api/v1/orders/?page=${PAGE}`, p);
  check(list, { 'lista 200': (r) => r.status === 200 });
  // A SPA pede cada cliente uma vez, mesmo que tenha duas encomendas na página.
  const ids = [...new Set(list.json('results.#.customer') || [])];
  const responses = http.batch(ids.map((id) => ['GET', `${BASE}/api/v1/customers/${id}/`, null, p]));
  check(responses, { 'clientes 200': (rs) => rs.every((r) => r.status === 200) });
}

function screenB(p) {
  const r = http.get(`${BASE}/api/ti/screens/orders/?page=${PAGE}`, p);
  check(r, { 'ecrã 200': (x) => x.status === 200 && x.json('results.#') === 20 });
}

function screenC(p, path) {
  const r = http.post(`${BASE}${path}`, JSON.stringify({ query: QUERY }), p);
  check(r, {
    'graphql 200 sem erros': (x) =>
      x.status === 200 && !x.json('errors') && x.json('data.orders.results.#') === 20,
  });
}

export default function (data) {
  const p = params(data.token);
  group('ecra', () => {
    if (VARIANT === 'A') screenA(p);
    else if (VARIANT === 'B') screenB(p);
    else if (VARIANT === 'C') screenC(p, '/api/ti/graphql/');
    else if (VARIANT === 'C0') screenC(p, '/api/ti/graphql-no-opt/');
    else throw new Error(`VARIANT desconhecida: ${VARIANT}`);
  });
}

export function handleSummary(data) {
  const out = __ENV.OUT || `research/results/raw/${VARIANT}.json`;
  const g = data.metrics[`group_duration${MEASURE}`].values;
  const line = `${VARIANT}: p95 do ecrã ${g['p(95)'].toFixed(1)} ms, mediana ${g.med.toFixed(1)} ms\n`;
  return { [out]: JSON.stringify(data, null, 1), stdout: line };
}
