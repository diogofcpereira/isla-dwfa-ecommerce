from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from accounts.views import LogoutView, MeView, ThrottledTokenView
from core.metrics import metrics
from core.views import health
from deliveries.views import DeliveryViewSet
from reviews.views import ReviewViewSet
from shop import views
from shop.reports import OrdersExportFileView, OrdersExportView, TaskStatusView
from testdrives.views import TestDriveViewSet

router = DefaultRouter()
router.register("brands", views.BrandViewSet)
router.register("cars", views.CarViewSet)
router.register("customers", views.CustomerViewSet)
router.register("orders", views.OrderViewSet, basename="order")
router.register("order-items", views.OrderItemViewSet)
router.register("payments", views.PaymentViewSet)
router.register("deliveries", DeliveryViewSet)  # M1 · recurso do Diogo
router.register("reviews", ReviewViewSet)  # M1 · recurso do Filipe
router.register("test-drives", TestDriveViewSet)  # M1 · recurso do Rúben

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health, name="health"),
    path("metrics", metrics, name="metrics"),  # M3: só na rede interna (o Nginx não o expõe)
    path("api/v1/", include(router.urls)),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
    # Autenticação (Ficha 03)
    path("api/v1/auth/token/", ThrottledTokenView.as_view(), name="token"),  # login com throttle
    path("api/v1/auth/token/refresh/", TokenRefreshView.as_view(), name="refresh"),
    path("api/v1/auth/logout/", LogoutView.as_view(), name="logout"),  # M1: blacklist
    path("api/v1/me/", MeView.as_view(), name="me"),
    # M3: exportação em segundo plano (202), o estado dela e o ficheiro
    path("api/v1/reports/orders/", OrdersExportView.as_view(), name="orders-export"),
    path(
        "api/v1/reports/orders/<str:task_id>/file/",
        OrdersExportFileView.as_view(),
        name="orders-export-file",
    ),
    path("api/v1/tasks/<str:task_id>/", TaskStatusView.as_view(), name="task-status"),
]
