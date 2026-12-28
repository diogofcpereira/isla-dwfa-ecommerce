"""Erros da API no formato da RFC 9457 (Problem Details for HTTP APIs).

Todas as respostas de erro da API ficam com a mesma forma, com o Content-Type
`application/problem+json`:

    {
      "type": "about:blank",
      "title": "Not Found",
      "status": 404,
      "detail": "Não encontrado.",
      "instance": "/api/v1/orders/99/"
    }

Os erros de validação (400) juntam o membro de extensão `errors`, com o erro de
cada campo: {"errors": {"quantity": ["Só há 2 em stock."]}}.
"""

from http import HTTPStatus

from rest_framework.views import exception_handler

VALIDATION_DETAIL = "O pedido tem dados inválidos."

# M3: a SPA mostra o `detail` tal como vem. A tradução do DRF para pt-PT está em português do
# Brasil ou incompleta nestes casos, por isso a frase é nossa. Uma mensagem própria de uma view
# (ex.: raise PermissionDenied("…")) não é substituída.
MESSAGES = {
    "permission_denied": "Não tens permissão para fazer isto.",
    "not_authenticated": "É preciso iniciar sessão.",
    "throttled": "Demasiados pedidos: espera um pouco e tenta outra vez.",
}


def message_for(exc, code, detail):
    """A nossa frase, se o erro trouxer a mensagem por omissão do DRF; senão, a que veio."""
    if not isinstance(code, str):
        return detail  # ex.: o token inválido do simplejwt traz um código por campo
    default = str(getattr(type(exc), "default_detail", ""))
    is_default = detail == default or code == "throttled"  # o throttled junta-lhe os segundos
    return MESSAGES.get(code, detail) if is_default else detail


def problem_details_handler(exc, context):
    # 1.º o DRF trata a exceção como sempre (códigos, cabeçalhos como o Retry-After).
    response = exception_handler(exc, context)
    if response is None:
        # Não é um erro da API (ex.: um bug): o Django responde 500, sem traceback em prod.
        return None

    status = response.status_code
    data = response.data
    problem = {
        "type": "about:blank",  # RFC 9457: sem página própria, o título é o do código HTTP
        "title": HTTPStatus(status).phrase,
        "status": status,
        "instance": context["request"].path,
    }
    if isinstance(data, dict) and "detail" in data:
        # Erro simples (401, 403, 404, 405, 409, 429...): a mensagem vai para "detail"
        # e o resto (ex.: "code" e "messages" do simplejwt) fica como extensão.
        codes = exc.get_codes() if hasattr(exc, "get_codes") else None
        problem["detail"] = message_for(exc, codes, str(data["detail"]))
        problem.update({key: value for key, value in data.items() if key != "detail"})
        if isinstance(codes, str):
            problem.setdefault("code", codes)
    else:
        # Erro de validação: um dicionário por campo (ou uma lista de erros gerais).
        problem["detail"] = VALIDATION_DETAIL
        problem["errors"] = data

    response.data = problem
    response.content_type = "application/problem+json"
    return response
