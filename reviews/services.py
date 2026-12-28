"""Moderar uma avaliação sem aprovar, por engano, um texto que ninguém leu (M3, Filipe)."""

from django.db import transaction

from shop.services import Conflict

from .models import Review


@transaction.atomic
def moderate_review(review, status, seen=None):
    """Aprova ou oculta. `seen` é o updated_at da versão que o gestor tinha à frente.

    O autor pode editar o comentário enquanto o gestor o lê. Se isso aconteceu, "Aprovar"
    publicava um texto que o gestor nunca viu: em vez disso, 409 e o ecrã mostra o texto novo.
    Sem `seen` (ex.: o Swagger), modera a versão atual, como no M2.
    """
    review = Review.objects.select_for_update().get(pk=review.pk)
    if seen is not None and review.updated_at != seen:
        raise Conflict("O autor alterou esta avaliação entretanto: lê a versão atual.")
    review.status = status
    review.save(update_fields=["status", "updated_at"])
    return review
