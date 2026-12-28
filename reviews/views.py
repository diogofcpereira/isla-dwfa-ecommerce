"""Views do recurso Review."""

from django.db import IntegrityError, transaction
from django.db.models import Q
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticatedOrReadOnly
from rest_framework.response import Response

from shop.models import Customer
from shop.permissions import IsGestor, is_gestor

from .models import Review
from .permissions import IsReviewAuthorOrGestor
from .serializers import ModerationSerializer, ReviewSerializer
from .services import moderate_review


class ReviewViewSet(viewsets.ModelViewSet):
    """Avaliações de viaturas.

    - anónimos: veem as aprovadas;
    - cliente: vê as aprovadas e as suas; cria, edita e apaga as suas;
    - gestor: vê todas e modera (POST /reviews/{id}/moderate/).
    """

    queryset = Review.objects.select_related("car__brand", "customer__user")
    serializer_class = ReviewSerializer
    filterset_fields = ["car", "customer", "rating", "status"]  # M2: ?customer= (as minhas)
    search_fields = ["comment"]
    ordering_fields = ["created_at", "rating"]
    ordering = ["-created_at"]
    permission_classes = [IsAuthenticatedOrReadOnly, IsReviewAuthorOrGestor]

    def get_queryset(self):
        qs = Review.objects.select_related("car__brand", "customer__user")
        user = self.request.user
        if is_gestor(user):
            return qs
        visible = Q(status=Review.Status.APPROVED)
        if user.is_authenticated:
            visible |= Q(customer__user_id=user.id)  # as suas, mesmo por aprovar
        return qs.filter(visible)

    def perform_create(self, serializer):
        customer, _ = Customer.objects.get_or_create(user=self.request.user)
        try:
            with transaction.atomic():
                serializer.save(customer=customer)
        except IntegrityError:
            # Dois pedidos ao mesmo tempo passam ambos no validate; a constraint apanha o segundo.
            raise ValidationError(
                {"car": "Já avaliou esta viatura: edite a sua avaliação."}
            ) from None

    def perform_update(self, serializer):
        # M2 (correção do M1): só a edição do AUTOR volta a precisar de moderação.
        # Quando o gestor corrige uma avaliação (ex.: tira um dado pessoal do comentário),
        # já é ele quem modera: o estado (aprovada/oculta) mantém-se.
        if is_gestor(self.request.user):
            serializer.save()
        else:
            serializer.save(status=Review.Status.PENDING)

    @extend_schema(
        request=ModerationSerializer,
        responses={
            200: ReviewSerializer,
            409: OpenApiResponse(description="O autor alterou a avaliação depois de ela ser lida."),
        },
    )
    @action(detail=True, methods=["post"], permission_classes=[IsGestor])
    def moderate(self, request, pk=None):
        body = ModerationSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        moderate_review(self.get_object(), data["status"], seen=data.get("updated_at"))
        return Response(self.get_serializer(self.get_queryset().get(pk=pk)).data)
