"""Variante C do TI: GraphQL com Strawberry Django, com e sem o optimizer.

O ecrã da lista (20 encomendas) e o ecrã do detalhe (uma encomenda → linhas → viatura → marca)
usam os mesmos tipos; só muda a query que o cliente envia:

    query { orders(pagination: {limit: 20}) { totalCount results {
      id status createdAt total customer { id username } items { carName quantity unitPrice }
    } } }

    query { order(pk: 1) {
      id status createdAt total customer { id username }
      items { quantity unitPrice car { id model version year fuel brand { name } } }
    } }

`schema` tem o DjangoOptimizerExtension (variante C); `schema_no_optimizer` é a variante C0,
igual mas sem ele, para medir quanto custa o N+1. As permissões e o total vêm de shop.queries,
os mesmos das variantes A e B.
"""

from decimal import Decimal

import strawberry
import strawberry_django
from strawberry import auto
from strawberry.types import Info
from strawberry_django.optimizer import DjangoOptimizerExtension
from strawberry_django.pagination import OffsetPaginated

from shop.models import Brand, Car, Customer, Order, OrderItem
from shop.queries import order_total, visible_orders


@strawberry_django.type(Customer)
class CustomerType:
    id: auto

    @strawberry_django.field(only=["user__username"], select_related=["user"])
    def username(self, root: Customer) -> str:
        return root.user.username


@strawberry_django.type(Brand)
class BrandType:
    name: auto


@strawberry_django.type(Car)
class CarType:
    id: auto
    model: auto
    version: auto
    year: auto
    fuel: str
    brand: BrandType


@strawberry_django.type(OrderItem)
class OrderItemType:
    quantity: auto
    unit_price: auto
    car: CarType

    # Car.name junta a marca, o modelo e a versão: diz-se ao optimizer o que vai ser lido.
    @strawberry_django.field(
        only=["car__model", "car__version", "car__brand__name"],
        select_related=["car__brand"],
    )
    def car_name(self, root: OrderItem) -> str:
        return root.car.name


@strawberry_django.type(Order)
class OrderType:
    id: auto
    status: str
    created_at: auto
    customer: CustomerType
    items: list[OrderItemType]

    # A mesma subquery das variantes A e B, aplicada pelo optimizer como annotate. Sem o
    # optimizer (variante C0) o annotate não corre: o total é então somado em Python a partir
    # das linhas, para as duas respostas terem os mesmos dados.
    @strawberry_django.field(annotate={"total": order_total()})
    def total(self, root: Order) -> Decimal | None:
        if "total" in root.__dict__:
            return root.__dict__["total"]
        return sum((i.quantity * i.unit_price for i in root.items.all()), Decimal("0"))

    @classmethod
    def get_queryset(cls, queryset, info: Info, **kwargs):
        user = info.context.request.user
        if not user.is_authenticated:
            return queryset.none()
        return visible_orders(user, queryset).order_by("-created_at")


@strawberry.type
class Query:
    orders: OffsetPaginated[OrderType] = strawberry_django.offset_paginated()
    # null se a encomenda não existir ou for de outro cliente (o 404 da REST).
    order: OrderType | None = strawberry_django.field()


schema = strawberry.Schema(query=Query, extensions=[DjangoOptimizerExtension])
schema_no_optimizer = strawberry.Schema(query=Query)
