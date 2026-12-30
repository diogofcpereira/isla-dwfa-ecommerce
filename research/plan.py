"""O plano de medição do artigo final, num só sítio: cenários, variantes, N e limiares.

Todos os scripts de research/ leem daqui. Os limiares são os da Secção "Limiares de decisão" do
rascunho (commit 2bf5da0, tag ti-rascunho), fixados antes desta corrida: não se mexe neles
depois de ver os resultados.
"""

from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RESULTS = HERE / "results"
COMPOSE = ["docker", "compose", "-f", "compose.prod.yaml", "-f", "compose.research.yaml"]
BASE_URL = "http://localhost"
USER, PASSWORD = "gestor", "drivenow-demo-2026"
PAGE = 50  # a página da lista que se mede: 20 encomendas de 20 clientes diferentes
REPS = 20  # N do artigo final

VARIANTS = {
    "A": "REST por recursos",
    "B": "REST dedicada",
    "C": "GraphQL",
    "C0": "GraphQL sem optimizer",
}


@dataclass(frozen=True)
class Scenario:
    screen: str  # "lista" (20 encomendas) ou "detalhe" (uma encomenda)
    vus: int  # utilizadores virtuais, sem pausa entre ecrãs
    variants: tuple[str, ...]
    warmup: int = 15  # segundos que não contam
    duration: int = 60  # segundos medidos


# Os dois cenários principais têm o mesmo peso: mesmas variantes, mesmo N, mesma duração.
# lista-1 é o controlo sem fila (um utilizador): o custo do pedido, sem espera pelos processos.
SCENARIOS = {
    "lista-10": Scenario("lista", 10, ("A", "B", "C", "C0")),
    "lista-50": Scenario("lista", 50, ("A", "B", "C", "C0")),
    "detalhe-10": Scenario("detalhe", 10, ("A", "B", "C")),
    "lista-1": Scenario("lista", 1, ("A", "B", "C", "C0"), warmup=5, duration=30),
}
MAIN = ("lista-10", "lista-50")

# Limiares (Secção III): percentagens.
MIN_BYTES_REDUCTION = 50  # H1: C recebe pelo menos 50% menos bytes do que A
EQUIVALENT_BYTES = 10  # bytes equivalentes: menos de 10% de diferença entre C e B
H3_RANGE = (5, 20)  # H3: o p95 de C fica 5 a 20% acima do de B
