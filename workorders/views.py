from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticatedOrReadOnly
from django.db import transaction, IntegrityError
from .models import Workshop, WorkOrder, ApprovalLog
from .serializers import WorkshopSerializer, WorkOrderSerializer, ApprovalLogSerializer


class WorkshopViewSet(viewsets.ModelViewSet):
    queryset = Workshop.objects.all()
    serializer_class = WorkshopSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]


class WorkOrderViewSet(viewsets.ModelViewSet):
    queryset = WorkOrder.objects.select_related('workshop', 'parent').prefetch_related('approvals__user').all()
    serializer_class = WorkOrderSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]

    @action(detail=True, methods=['post'], url_path='approve-production')
    def approve_production(self, request, pk=None):
        with transaction.atomic():
            work_order = WorkOrder.objects.select_for_update().filter(pk=pk).first()
            if not work_order:
                return Response({'detail': 'دستورکار یافت نشد.'}, status=status.HTTP_404_NOT_FOUND)

            if work_order.parent and work_order.parent.status != WorkOrder.Status.COMPLETED:
                return Response(
                    {'detail': 'دستورکار والد هنوز تکمیل نشده است.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if work_order.status != WorkOrder.Status.READY_FOR_PRODUCTION:
                return Response(
                    {'detail': f'دستورکار در وضعیت مجاز برای تأیید تولید نیست. وضعیت فعلی: {work_order.status}'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if ApprovalLog.objects.filter(work_order=work_order, stage=ApprovalLog.Stage.PRODUCTION).exists():
                return Response(
                    {'detail': 'تأییدیه مرحله تولید قبلاً برای این دستورکار ثبت شده است.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            try:
                ApprovalLog.objects.create(
                    work_order=work_order,
                    user=request.user,
                    stage=ApprovalLog.Stage.PRODUCTION
                )
            except IntegrityError:
                return Response({'detail': 'تأییدیه تولید قبلاً ثبت شده است.'}, status=status.HTTP_400_BAD_REQUEST)

            work_order.status = WorkOrder.Status.PRODUCTION_APPROVED
            work_order.save(update_fields=['status', 'updated_at'])

        return Response(WorkOrderSerializer(work_order).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='approve-qc')
    def approve_qc(self, request, pk=None):
        with transaction.atomic():
            work_order = WorkOrder.objects.select_for_update().filter(pk=pk).first()
            if not work_order:
                return Response({'detail': 'دستورکار یافت نشد.'}, status=status.HTTP_404_NOT_FOUND)

            if work_order.status != WorkOrder.Status.PRODUCTION_APPROVED:
                return Response(
                    {'detail': 'قبل از تأیید کنترل کیفیت، تأیید واحد تولید الزامی است.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if ApprovalLog.objects.filter(work_order=work_order, stage=ApprovalLog.Stage.QC).exists():
                return Response(
                    {'detail': 'تأییدیه کنترل کیفیت قبلاً برای این دستورکار ثبت شده است.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            try:
                ApprovalLog.objects.create(
                    work_order=work_order,
                    user=request.user,
                    stage=ApprovalLog.Stage.QC
                )
            except IntegrityError:
                return Response({'detail': 'تأییدیه کنترل کیفیت قبلاً ثبت شده است.'}, status=status.HTTP_400_BAD_REQUEST)

            work_order.status = WorkOrder.Status.COMPLETED
            work_order.save(update_fields=['status', 'updated_at'])

            children = WorkOrder.objects.select_for_update().filter(
                parent=work_order,
                status=WorkOrder.Status.WAITING_FOR_PREDECESSOR
            )
            for child in children:
                child.status = WorkOrder.Status.READY_FOR_PRODUCTION
                child.save(update_fields=['status', 'updated_at'])

        return Response(WorkOrderSerializer(work_order).data, status=status.HTTP_200_OK)


class ApprovalLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ApprovalLog.objects.select_related('work_order', 'user').all()
    serializer_class = ApprovalLogSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]
