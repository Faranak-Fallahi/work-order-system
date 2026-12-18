from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import ValidationError
from django.db import transaction
from django.core.exceptions import ValidationError as ModelValidationError
from django.shortcuts import get_object_or_404
from .models import Workshop, WorkOrder, ApprovalLog
from .serializers import WorkshopSerializer, WorkOrderSerializer, ApprovalLogSerializer
from .permissions import IsProductionMember, IsQualityControlMember, WorkOrderPermission

class WorkshopViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Workshop.objects.all()
    serializer_class = WorkshopSerializer
    permission_classes = [IsAuthenticated]

class WorkOrderViewSet(viewsets.ModelViewSet):
    queryset = WorkOrder.objects.select_related('workshop', 'parent').prefetch_related('approvals__user').all()
    serializer_class = WorkOrderSerializer
    permission_classes = [WorkOrderPermission]

    def _save_order(self, serializer):
        try:
            serializer.save()
        except ModelValidationError as error:
            details = error.message_dict if hasattr(error, 'message_dict') else error.messages
            raise ValidationError(details) from error

    def perform_create(self, serializer):
        self._save_order(serializer)

    def perform_update(self, serializer):
        instance = self.get_object()
        if instance.status not in [WorkOrder.STATUS_WAITING, WorkOrder.STATUS_READY]:
            raise ValidationError({'detail': 'پس از شروع مراحل تأیید امکان ویرایش اطلاعات وجود ندارد.'})
        self._save_order(serializer)

    @action(detail=True, methods=['post'], url_path='approve-production', permission_classes=[IsProductionMember])
    def approve_production(self, request, pk=None):
        with transaction.atomic():
            work_order = get_object_or_404(WorkOrder.objects.select_for_update(), pk=pk)
            if work_order.status == WorkOrder.STATUS_WAITING:
                return Response({'detail': 'دستور کار والد هنوز تکمیل نشده است.'}, status=status.HTTP_400_BAD_REQUEST)
            if work_order.status != WorkOrder.STATUS_READY:
                return Response({'detail': 'این دستور کار در مرحله تأیید تولید نیست.'}, status=status.HTTP_400_BAD_REQUEST)
            if ApprovalLog.objects.filter(work_order=work_order, stage=ApprovalLog.Stage.PRODUCTION).exists():
                return Response({'detail': 'تأیید تولید قبلاً ثبت شده است.'}, status=status.HTTP_400_BAD_REQUEST)

            ApprovalLog.record(work_order=work_order, user=request.user, stage=ApprovalLog.Stage.PRODUCTION)
            work_order.status = WorkOrder.STATUS_PRODUCTION_APPROVED
            work_order.save(update_fields=['status', 'updated_at'])

        work_order = WorkOrder.objects.select_related('workshop', 'parent').prefetch_related('approvals__user').get(pk=pk)
        return Response(WorkOrderSerializer(work_order).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='approve-qc', permission_classes=[IsQualityControlMember])
    def approve_qc(self, request, pk=None):
        with transaction.atomic():
            work_order = get_object_or_404(WorkOrder.objects.select_for_update(), pk=pk)
            if work_order.status != WorkOrder.STATUS_PRODUCTION_APPROVED:
                return Response({'detail': 'ابتدا باید تأیید تولید انجام شود.'}, status=status.HTTP_400_BAD_REQUEST)
            if ApprovalLog.objects.filter(work_order=work_order, stage=ApprovalLog.Stage.QC).exists():
                return Response({'detail': 'تأیید کنترل کیفیت قبلاً ثبت شده است.'}, status=status.HTTP_400_BAD_REQUEST)
            production_approval = ApprovalLog.objects.get(work_order=work_order, stage=ApprovalLog.Stage.PRODUCTION)
            if production_approval.user_id == request.user.id:
                return Response({'detail': 'تأییدکننده تولید نمی‌تواند QC همان دستورکار را نیز تأیید کند.'}, status=status.HTTP_400_BAD_REQUEST)

            ApprovalLog.record(work_order=work_order, user=request.user, stage=ApprovalLog.Stage.QC)
            work_order.status = WorkOrder.STATUS_COMPLETED
            work_order.save(update_fields=['status', 'updated_at'])

            children = list(WorkOrder.objects.select_for_update().filter(parent=work_order, status=WorkOrder.STATUS_WAITING))
            for child in children:
                child.status = WorkOrder.STATUS_READY
                child.save(update_fields=['status', 'updated_at'])

        work_order = WorkOrder.objects.select_related('workshop', 'parent').prefetch_related('approvals__user').get(pk=pk)
        return Response(WorkOrderSerializer(work_order).data, status=status.HTTP_200_OK)

class ApprovalLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ApprovalLog.objects.select_related('work_order', 'user').all()
    serializer_class = ApprovalLogSerializer
    permission_classes = [IsAuthenticated]
