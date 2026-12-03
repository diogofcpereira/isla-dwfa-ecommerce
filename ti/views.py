"""A view HTTP do GraphQL com o mesmo login da API REST (JWT no cabeçalho Authorization).

O GraphQLView do Strawberry é uma view Django, não do DRF: o JWTAuthentication não corre
sozinho. Sem isto, o request.user seria sempre anónimo e o GraphQL devolveria zero encomendas,
o que tornaria a comparação com a REST injusta (menos dados = mais rápido).
"""

from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication
from strawberry.django.views import GraphQLView


class JWTGraphQLView(GraphQLView):
    def dispatch(self, request, *args, **kwargs):
        try:
            result = JWTAuthentication().authenticate(request)
        except AuthenticationFailed:
            result = None  # token inválido ou expirado: segue como anónimo (zero resultados)
        if result is not None:
            request.user = result[0]
        return super().dispatch(request, *args, **kwargs)
