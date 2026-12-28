import random
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.utils.text import slugify

from accounts.factories import UserFactory
from deliveries.filters import overdue_q
from deliveries.models import Delivery
from deliveries.services import complete_delivery, ship_delivery
from reviews.models import Review
from shop.factories import BrandFactory, CarFactory, CustomerFactory
from shop.models import Brand, Car, Customer, Order, OrderItem, Payment
from shop.permissions import GESTORES
from shop.services import create_order, pay_order
from testdrives import services as testdrive_services
from testdrives.models import TestDrive

# Catálogo de demonstração do DriveNow: (marca, modelo, versão, combustível, preço base).
CATALOGUE = [
    ("Volkswagen", "Golf", "1.5 eTSI Life", Car.Fuel.PETROL, "32500"),
    ("Volkswagen", "ID.3", "Pro 58 kWh", Car.Fuel.ELECTRIC, "39900"),
    ("Volkswagen", "Polo", "1.0 TSI Style", Car.Fuel.PETROL, "24900"),
    ("Renault", "Clio", "1.5 Blue dCi Evolution", Car.Fuel.DIESEL, "22800"),
    ("Renault", "Mégane E-Tech", "EV60 Techno", Car.Fuel.ELECTRIC, "41500"),
    ("Renault", "Captur", "E-Tech Full Hybrid", Car.Fuel.HYBRID, "30900"),
    ("Peugeot", "208", "1.2 PureTech Allure", Car.Fuel.PETROL, "23400"),
    ("Peugeot", "3008", "Hybrid 136 GT", Car.Fuel.HYBRID, "42700"),
    ("BMW", "Série 1", "118d M Sport", Car.Fuel.DIESEL, "38900"),
    ("BMW", "iX1", "eDrive20", Car.Fuel.ELECTRIC, "52300"),
    ("Mercedes-Benz", "Classe A", "A 180 d Progressive", Car.Fuel.DIESEL, "39600"),
    ("Mercedes-Benz", "GLA", "250 e AMG Line", Car.Fuel.HYBRID, "54900"),
    ("Toyota", "Yaris", "1.5 Hybrid Comfort", Car.Fuel.HYBRID, "23900"),
    ("Toyota", "Corolla", "1.8 Hybrid Exclusive", Car.Fuel.HYBRID, "33200"),
    ("Toyota", "C-HR", "2.0 Hybrid GR Sport", Car.Fuel.HYBRID, "41900"),
    ("Tesla", "Model 3", "RWD", Car.Fuel.ELECTRIC, "42990"),
    ("Tesla", "Model Y", "Long Range AWD", Car.Fuel.ELECTRIC, "52990"),
    ("SEAT", "Ibiza", "1.0 TSI FR", Car.Fuel.PETROL, "21900"),
    ("SEAT", "Leon", "2.0 TDI Xcellence", Car.Fuel.DIESEL, "33800"),
    ("Dacia", "Sandero", "1.0 TCe Expression", Car.Fuel.PETROL, "16200"),
]

# Contas de demonstração (também no README). Só para dev: o seed nunca corre em produção.
DEMO_PASSWORD = "drivenow-demo-2026"
DEMO_GESTOR = "gestor"
DEMO_CUSTOMERS = ["ana", "bruno", "carla"]
STATES = [Order.Status.PENDING, Order.Status.PAID, Order.Status.DELIVERED, Order.Status.CANCELLED]


class Command(BaseCommand):
    help = "Preenche a BD com dados de demonstração do DriveNow. Pode correr várias vezes."

    def add_arguments(self, parser):
        parser.add_argument("--customers", type=int, default=10)
        parser.add_argument("--orders", type=int, default=30)

    @transaction.atomic
    def handle(self, *args, **opts):
        self.catalogue()
        self.demo_accounts()

        # Idempotente: só cria o que falta para chegar aos totais pedidos.
        missing = opts["customers"] - Customer.objects.count()
        CustomerFactory.create_batch(max(missing, 0))
        customers = list(Customer.objects.all())
        missing = opts["orders"] - Order.objects.count()
        for _ in range(max(missing, 0)):
            self.order(random.choice(customers), random.choice(STATES))
        self.overdue_delivery()
        self.reviews()
        self.test_drives()

        self.stdout.write(
            self.style.SUCCESS(
                f"{Brand.objects.count()} marcas, "
                f"{Car.objects.count()} viaturas, "
                f"{Customer.objects.count()} clientes, "
                f"{Order.objects.count()} encomendas, "
                f"{Payment.objects.count()} pagamentos. "
                f"Contas: {DEMO_GESTOR} (gestor) e {', '.join(DEMO_CUSTOMERS)} (clientes), "
                f"password {DEMO_PASSWORD}"
            )
        )

    def catalogue(self):
        # Catálogo fixo: get_or_create pelo slug/código, por isso correr de novo não duplica.
        for i, (brand_name, model, version, fuel, price) in enumerate(CATALOGUE, start=1):
            brand = BrandFactory(name=brand_name, slug=slugify(brand_name))
            CarFactory(
                code=f"DN-{i:04d}",
                brand=brand,
                model=model,
                version=version,
                fuel=fuel,
                year=2024 + i % 3,  # 2024, 2025 ou 2026
                price=Decimal(price),
                stock=10 + i % 6 * 2,  # 10 a 20 unidades
            )
        # Uma viatura retirada de venda, para se ver o is_active=False no catálogo.
        Car.objects.filter(code="DN-0020").update(is_active=False)

    def demo_accounts(self):
        gestor = UserFactory(username=DEMO_GESTOR, password=DEMO_PASSWORD)
        gestor.groups.add(Group.objects.get(name=GESTORES))  # o grupo vem da migração 0002
        for username in DEMO_CUSTOMERS:
            user = UserFactory(username=username, password=DEMO_PASSWORD)
            customer = CustomerFactory(user=user)
            if not customer.orders.exists():
                for status in STATES:  # uma encomenda em cada estado
                    self.order(customer, status)

    def order(self, customer, status):
        """Cria uma encomenda pelos mesmos serviços da API e leva-a até `status`."""
        cars = list(Car.objects.filter(is_active=True, stock__gte=2))
        lines = [
            {"car": car, "quantity": random.randint(1, 2)}
            for car in random.sample(cars, k=min(len(cars), random.randint(1, 2)))
        ]
        if not lines:
            return None  # stock esgotado: não inventa encomendas impossíveis
        order = create_order(customer, lines)
        if status in (Order.Status.PAID, Order.Status.DELIVERED):
            pay_order(order, random.choice(Payment.Method.values))
            # M3: o seed não envia emails; dá os recibos de demonstração como já enviados.
            Payment.objects.filter(order=order).update(receipt_sent_at=timezone.now())
        if status == Order.Status.PAID and random.random() < 0.5:
            # Metade das pagas já tem a entrega marcada; algumas já saíram do stand.
            delivery = self.delivery(order, days=random.randint(1, 14))
            if random.random() < 0.5:
                ship_delivery(delivery)
        if status == Order.Status.DELIVERED:
            # Como na API: é o complete_delivery que passa a encomenda a "entregue".
            complete_delivery(self.delivery(order, days=-random.randint(1, 10)))
        if status == Order.Status.CANCELLED:
            for item in order.items.all():  # devolve as unidades ao stock
                Car.objects.filter(pk=item.car_id).update(stock=F("stock") + item.quantity)
            Order.objects.filter(pk=order.pk).update(status=Order.Status.CANCELLED)
        return order

    def delivery(self, order, days):
        """Agenda a entrega a `days` dias de hoje (negativo: no passado)."""
        delivery, _ = Delivery.objects.get_or_create(
            order=order,
            defaults={
                "scheduled_for": timezone.now() + timedelta(days=days),
                "address": order.customer.address or "Rua da Demonstração, 1, Porto",
            },
        )
        return delivery

    def overdue_delivery(self):
        """M2: pelo menos uma entrega em atraso, para o painel do gestor ter o que mostrar.

        A API não aceita datas no passado (o atraso acontece com o tempo); aqui a data
        de uma entrega por concluir passa para ontem. Se já houver uma, não mexe em nada.
        """
        if Delivery.objects.filter(overdue_q()).exists():
            return
        yesterday = timezone.now() - timedelta(days=1)
        pending = Delivery.objects.exclude(status=Delivery.Status.DELIVERED).order_by("id")
        if pending.exists():
            pending.filter(pk=pending.first().pk).update(scheduled_for=yesterday)
            return
        order = Order.objects.filter(status=Order.Status.PAID, delivery__isnull=True).first()
        if order:
            self.delivery(order, days=-1)

    def reviews(self):
        """Avaliações de demonstração: só de viaturas compradas (encomenda paga ou entregue)."""
        bought = (
            OrderItem.objects.filter(order__status__in=[Order.Status.PAID, Order.Status.DELIVERED])
            .select_related("order__customer", "car")
            .order_by("id")
        )
        statuses = [Review.Status.APPROVED, Review.Status.PENDING, Review.Status.HIDDEN]
        for i, item in enumerate(bought[:9]):
            # get_or_create pela chave única (car, customer): correr o seed outra vez não duplica.
            Review.objects.get_or_create(
                car=item.car,
                customer=item.order.customer,
                defaults={
                    "rating": 3 + i % 3,
                    "comment": "Avaliação de demonstração.",
                    "status": statuses[i % 3],
                },
            )

    def test_drives(self):
        """Test drives das contas de demonstração: futuros, à hora certa, em estados diferentes."""
        start = (timezone.localtime() + timedelta(days=1)).replace(
            hour=10, minute=0, second=0, microsecond=0
        )
        cars = list(Car.objects.filter(is_active=True).order_by("code")[:6])
        steps = [  # pedido, confirmado, recusado, cancelado (pelos serviços, como na API)
            None,
            testdrive_services.confirm,
            testdrive_services.decline,
            testdrive_services.cancel,
        ]
        demo = Customer.objects.filter(user__username__in=DEMO_CUSTOMERS).order_by("user__username")
        for i, customer in enumerate(demo):
            for j in range(2):
                n = i * 2 + j
                car = cars[n]  # uma viatura diferente por marcação: nenhum horário em conflito
                if TestDrive.objects.filter(customer=customer, car=car).exists():
                    continue  # idempotente: já foi marcado numa execução anterior
                test_drive = testdrive_services.book_test_drive(
                    customer, car, start + timedelta(days=n, hours=n % 4)
                )
                if steps[n % 4]:
                    steps[n % 4](test_drive)
