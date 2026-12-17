from rest_framework import viewsets, permissions
from .models import Workshop, WorkOrder, ApprovalLog
from .serializers import WorkshopSerializer, WorkOrderSerializer, ApprovalLogSerializer


class WorkshopViewSet(viewsets.ModelViewSet):
    queryset = Workshop.objects.all()
    serializer_class = WorkshopSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]


class WorkOrderViewSet(viewsets.ModelViewSet):
    queryset = WorkOrder.objects.all().select_related('workshop', 'parent')
    serializer_class = WorkOrderSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]


class ApprovalLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ApprovalLog.objects.all().select_related('work_order', 'user')
    serializer_class = ApprovalLogSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
