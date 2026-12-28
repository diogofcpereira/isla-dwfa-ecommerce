# reviews/tests/test_moderation.py
"""M3 (Filipe): o que a moderação recusa, a quem e porquê. Pedido no comentário ao M2.

Em cada recusa verifica-se também que a avaliação ficou como estava: um 403 que na mesma
gravasse alguma coisa passava num teste que só olhasse para o código da resposta.
"""

import pytest
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from accounts.factories import UserFactory
from reviews.models import Review
from shop.factories import CarFactory, CustomerFactory

pytestmark = pytest.mark.django_db


def as_(user):
    api = APIClient()
    api.force_authenticate(user=user)
    return api


@pytest.fixture
def gestor():
    user = UserFactory()
    user.groups.add(Group.objects.get(name="gestores"))
    return user


@pytest.fixture
def review():
    return Review.objects.create(
        car=CarFactory(), customer=CustomerFactory(), rating=4, comment="Bom carro."
    )


def moderate(api, review, **body):
    body.setdefault("status", "approved")
    return api.post(f"/api/v1/reviews/{review.id}/moderate/", body, format="json")


def test_a_customer_cannot_moderate_not_even_their_own_review(review):
    for user in (review.customer.user, CustomerFactory().user):
        r = moderate(as_(user), review)
        assert r.status_code == 403
        assert r.json()["detail"] == "Não tens permissão para fazer isto."
    review.refresh_from_db()
    assert review.status == "pending"


def test_an_anonymous_visitor_cannot_moderate(review):
    assert moderate(APIClient(), review).status_code == 401
    review.refresh_from_db()
    assert review.status == "pending"


def test_a_customer_cannot_approve_by_editing_the_status(review):
    # O outro caminho para o mesmo fim: PATCH com "status". O campo é só de leitura.
    r = as_(review.customer.user).patch(
        f"/api/v1/reviews/{review.id}/", {"status": "approved"}, format="json"
    )
    assert r.status_code == 200 and r.json()["status"] == "pending"


def test_gestor_moderates_the_version_that_was_read(gestor, review):
    api = as_(gestor)
    seen = api.get(f"/api/v1/reviews/{review.id}/").json()["updated_at"]
    r = moderate(api, review, updated_at=seen)
    assert r.status_code == 200 and r.json()["status"] == "approved"


def test_a_review_edited_meanwhile_is_a_409_and_stays_pending(gestor, review):
    api = as_(gestor)
    seen = api.get(f"/api/v1/reviews/{review.id}/").json()["updated_at"]
    as_(review.customer.user).patch(
        f"/api/v1/reviews/{review.id}/", {"comment": "Texto novo."}, format="json"
    )
    r = moderate(api, review, updated_at=seen)
    assert r.status_code == 409
    assert "alterou esta avaliação entretanto" in r.json()["detail"]
    review.refresh_from_db()
    assert (review.status, review.comment) == ("pending", "Texto novo.")

    fresh = api.get(f"/api/v1/reviews/{review.id}/").json()["updated_at"]
    assert moderate(api, review, updated_at=fresh).status_code == 200


def test_back_to_pending_is_not_a_moderation(gestor, review):
    r = moderate(as_(gestor), review, status="pending")
    assert r.status_code == 400 and "status" in r.json()["errors"]
