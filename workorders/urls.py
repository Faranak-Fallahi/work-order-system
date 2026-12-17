from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import WorkshopViewSet, WorkOrderViewSet, ApprovalLogViewSet

router = DefaultRouter()
router.register(r'workshops', WorkshopViewSet, basename='workshop')
router.register(r'work-orders', WorkOrderViewSet, basename='workorder')
router.register(r'approval-logs', ApprovalLogViewSet, basename='approvallog')

urlpatterns = [
    path('', include(router.urls)),
]
