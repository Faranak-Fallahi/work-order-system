from .models import Workshop, WorkOrder, ApprovalLog
from .serializers import WorkshopSerializer, WorkOrderSerializer, ApprovalLogSerializer
from django.db import transaction
from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response


class WorkshopViewSet(viewsets.ModelViewSet):
    queryset = Workshop.objects.all()
    serializer_class = WorkshopSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]


class WorkOrderViewSet(viewsets.ModelViewSet):
    queryset = WorkOrder.objects.all().select_related('workshop', 'parent')
    serializer_class = WorkOrderSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

    @action(detail=True, methods=['post'], url_path='approve-production')
    def approve_production(self, request, pk=None):

        work_order = self.get_object()

        if work_order.status != WorkOrder.StatusChoices.READY_FOR_PRODUCTION:
            return Response(
                {
                    "detail": f"امکان تأیید تولید وجود ندارد. وضعیت فعلی: '{work_order.get_status_display()}' است و باید در وضعیت 'آماده تأیید تولید' باشد."
                },
                status=status.HTTP_400_BAD_REQUEST
            )
        if work_order.parent and work_order.parent.status != WorkOrder.StatusChoices.COMPLETED:
            return Response(
                {"detail": "دستورکار والد هنوز به طور کامل تکمیل نشده است."},
                status=status.HTTP_400_BAD_REQUEST
            )
            
        if work_order.approvals.filter(stage=ApprovalLog.StageChoices.PRODUCTION).exists():
            return Response(
                {"detail": "تأیید مرحله تولید برای این دستورکار قبلاً ثبت شده است."},
                status=status.HTTP_400_BAD_REQUEST
            )


        comment = request.data.get('comment', '')

        with transaction.atomic():
            work_order.status = WorkOrder.StatusChoices.PRODUCTION_APPROVED
            work_order.save(update_fields=['status', 'updated_at'])

            ApprovalLog.objects.create(
                work_order=work_order,
                user=request.user,
                stage=ApprovalLog.StageChoices.PRODUCTION,
                comment=comment
            )

        serializer = self.get_serializer(work_order)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='approve-qc')
    def approve_qc(self, request, pk=None):
        work_order = self.get_object()

        if work_order.status != WorkOrder.StatusChoices.PRODUCTION_APPROVED:
            return Response(
                {
                    "detail": f"امکان تأیید کنترل کیفیت وجود ندارد. وضعیت فعلی: '{work_order.get_status_display()}' است و ابتدا باید توسط تولید تأیید شود."
                },
                status=status.HTTP_400_BAD_REQUEST
            )
            
        if work_order.approvals.filter(stage=ApprovalLog.StageChoices.QUALITY_CONTROL).exists():
            return Response(
                {"detail": "تأیید کنترل کیفیت برای این دستورکار قبلاً ثبت شده است."},
                status=status.HTTP_400_BAD_REQUEST
            )


        comment = request.data.get('comment', '')

        with transaction.atomic():
            work_order.status = WorkOrder.StatusChoices.COMPLETED
            work_order.save(update_fields=['status', 'updated_at'])

            ApprovalLog.objects.create(
                work_order=work_order,
                user=request.user,
                stage=ApprovalLog.StageChoices.QUALITY_CONTROL,
                comment=comment
            )

            work_order.children.filter(
                status=WorkOrder.StatusChoices.WAITING_FOR_PREDECESSOR
            ).update(
                status=WorkOrder.StatusChoices.READY_FOR_PRODUCTION
            )

        serializer = self.get_serializer(work_order)
        return Response(serializer.data, status=status.HTTP_200_OK)


class ApprovalLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ApprovalLog.objects.all().select_related('work_order', 'user')
    serializer_class = ApprovalLogSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
