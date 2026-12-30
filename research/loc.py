#!/usr/bin/env python3
"""Linhas de código do servidor que cada variante acrescenta, por ecrã.

    uv run python research/loc.py

Conta as linhas dos elementos de ti/ que cada ecrã precisa, sem linhas em branco, comentários nem
docstrings. "lista" é o custo de começar (o primeiro ecrã); "detalhe" é o que o segundo ecrã
acrescentou. A variante A não acrescenta nada: usa a API que o projeto já tem, e o trabalho de
juntar os recursos fica no cliente. Escreve loc.csv em research/results/.
"""

import argparse
import ast
import csv
import io
import tokenize
from pathlib import Path

from plan import RESULTS, ROOT

# (ficheiro, elemento): "Classe", "função" ou "Classe.atributo".
PARTS = {
    ("B", "lista"): [
        ("ti/rest.py", "ScreenCustomerSerializer"),
        ("ti/rest.py", "ScreenItemSerializer"),
        ("ti/rest.py", "OrderScreenSerializer"),
        ("ti/rest.py", "screen_orders"),
        ("ti/rest.py", "OrderScreenView"),
    ],
    ("B", "detalhe"): [
        ("ti/rest.py", "DetailCarSerializer"),
        ("ti/rest.py", "DetailItemSerializer"),
        ("ti/rest.py", "OrderDetailScreenSerializer"),
        ("ti/rest.py", "OrderDetailScreenView"),
    ],
    ("C", "lista"): [
        ("ti/views.py", "JWTGraphQLView"),
        ("ti/graphql.py", "CustomerType"),
        ("ti/graphql.py", "OrderItemType"),
        ("ti/graphql.py", "OrderType"),
        ("ti/graphql.py", "Query"),
        ("ti/graphql.py", "schema"),
    ],
    ("C", "detalhe"): [
        ("ti/graphql.py", "BrandType"),
        ("ti/graphql.py", "CarType"),
        ("ti/graphql.py", "OrderItemType.car"),
        ("ti/graphql.py", "Query.order"),
    ],
}
# As rotas: uma por endpoint em B, uma só para os dois ecrãs em C.
ROUTES = {("B", "lista"): 1, ("B", "detalhe"): 1, ("C", "lista"): 1, ("C", "detalhe"): 0}


def name_of(node):
    if isinstance(node, ast.ClassDef | ast.FunctionDef):
        return node.name
    if isinstance(node, ast.AnnAssign):
        return node.target.id
    if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
        return node.targets[0].id
    return None


def span(node):
    first = min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", []))])
    return set(range(first, node.end_lineno + 1))


def code_lines(path):
    """Os números das linhas com código: sem brancos, comentários nem docstrings."""
    source = (ROOT / path).read_text()
    skip = {tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT}
    lines = set()
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type not in skip and token.type != tokenize.ENDMARKER:
            lines |= set(range(token.start[0], token.end[0] + 1))
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            lines -= span(node)
    return lines


def lines_of(path, element):
    body = ast.parse((ROOT / path).read_text()).body
    node = None
    for name in element.split("."):
        node = next(n for n in body if name_of(n) == name)
        body = getattr(node, "body", [])
    return span(node) & code_lines(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--results", type=Path, default=RESULTS)
    out = parser.parse_args().results
    out.mkdir(parents=True, exist_ok=True)
    # O que é só do detalhe não conta na lista (Query.order está dentro de Query).
    detail = {
        (path, line)
        for (_, screen), parts in PARTS.items()
        if screen == "detalhe"
        for path, element in parts
        for line in lines_of(path, element)
    }
    rows = [{"variant": "A", "lista": 0, "detalhe": 0}]
    for variant in ("B", "C"):
        row = {"variant": variant}
        for screen in ("lista", "detalhe"):
            found = {
                (path, line)
                for path, element in PARTS[variant, screen]
                for line in lines_of(path, element)
            }
            if screen == "lista":
                found -= detail
            row[screen] = len(found) + ROUTES[variant, screen]
        rows.append(row)
    with (out / "loc.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print((out / "loc.csv").read_text(), end="")


if __name__ == "__main__":
    main()
