from django.db import models, transaction
from django.conf import settings
from django.core.exceptions import ValidationError


class WorkOrderQuerySet(models.QuerySet):
    protected_fields = {'status', 'title', 'description', 'workshop', 'workshop_id', 'parent', 'parent_id'}

    def update(self, **kwargs):
        if self.protected_fields.intersection(kwargs):
            raise ValidationError('فیلدهای گردش‌کار باید از مسیر ذخیره دستورکار تغییر کنند.')
        return super().update(**kwargs)

    def bulk_update(self, objs, fields, batch_size=None):
        if self.protected_fields.intersection(fields):
            raise ValidationError('فیلدهای گردش‌کار باید از مسیر ذخیره دستورکار تغییر کنند.')
        return super().bulk_update(objs, fields, batch_size=batch_size)

    def bulk_create(self, objs, **kwargs):
        raise ValidationError('ایجاد دستورکار باید از مسیر ذخیره مدل انجام شود.')

    def delete(self):
        raise ValidationError('حذف دستورکار از این مسیر مجاز نیست.')


class ApprovalLogQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError('سابقه تأیید قابل ویرایش نیست.')

    def bulk_update(self, objs, fields, batch_size=None):
        raise ValidationError('سابقه تأیید قابل ویرایش نیست.')

    def bulk_create(self, objs, **kwargs):
        raise ValidationError('ثبت سابقه تأیید فقط از مسیر گردش‌کار مجاز است.')

    def delete(self):
        raise ValidationError('سابقه تأیید قابل حذف نیست.')


class Workshop(models.Model):
    name = models.CharField(max_length=100, verbose_name="نام کارگاه")

    def __str__(self):
        return self.name


class WorkOrder(models.Model):
    objects = WorkOrderQuerySet.as_manager()
    class Status(models.TextChoices):
        WAITING_FOR_PREDECESSOR = 'WAITING_FOR_PREDECESSOR', 'در انتظار پیش‌نیاز'
        READY_FOR_PRODUCTION = 'READY_FOR_PRODUCTION', 'آماده برای تولید'
        PRODUCTION_APPROVED = 'PRODUCTION_APPROVED', 'تأیید تولید'
        COMPLETED = 'COMPLETED', 'تکمیل‌شده'

    STATUS_WAITING = Status.WAITING_FOR_PREDECESSOR
    STATUS_READY = Status.READY_FOR_PRODUCTION
    STATUS_PRODUCTION_APPROVED = Status.PRODUCTION_APPROVED
    STATUS_COMPLETED = Status.COMPLETED

    title = models.CharField(max_length=200, verbose_name="عنوان دستورکار")
    description = models.TextField(blank=True, verbose_name="توضیحات")
    workshop = models.ForeignKey(Workshop, on_delete=models.PROTECT, related_name='work_orders', verbose_name="کارگاه")
    parent = models.ForeignKey('self', on_delete=models.PROTECT, null=True, blank=True, related_name='children', verbose_name="دستورکار پیش‌نیاز")
    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.READY_FOR_PRODUCTION,
        verbose_name="وضعیت"
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ایجاد")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="تاریخ بروزرسانی")

    def clean(self):
        super().clean()
        current_id = self.parent_id
        visited = {self.pk} if self.pk else set()
        while current_id is not None:
            if current_id in visited:
                raise ValidationError({'parent': 'Circular work order dependencies are not allowed.'})
            visited.add(current_id)
            current_id = WorkOrder.objects.filter(pk=current_id).values_list('parent_id', flat=True).first()

        has_production = self.pk and self.approvals.filter(stage=ApprovalLog.Stage.PRODUCTION).exists()
        has_qc = self.pk and self.approvals.filter(stage=ApprovalLog.Stage.QC).exists()
        parent_complete = not self.parent_id or WorkOrder.objects.filter(
            pk=self.parent_id, status=self.Status.COMPLETED
        ).exists()
        if not parent_complete:
            self.status = self.Status.WAITING_FOR_PREDECESSOR
        elif has_qc:
            self.status = self.Status.COMPLETED
        elif has_production:
            self.status = self.Status.PRODUCTION_APPROVED
        else:
            self.status = self.Status.READY_FOR_PRODUCTION

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if self.parent_id:
                WorkOrder.objects.select_for_update().get(pk=self.parent_id)
            previous = None
            if self.pk:
                previous = WorkOrder.objects.select_for_update().get(pk=self.pk)
                if previous.approvals.filter(stage=ApprovalLog.Stage.PRODUCTION).exists():
                    protected_fields = ('title', 'description', 'workshop_id', 'parent_id')
                    if any(getattr(previous, field) != getattr(self, field) for field in protected_fields):
                        raise ValidationError('اطلاعات اصلی پس از تأیید تولید قابل ویرایش نیستند.')
            self.full_clean()
            update_fields = kwargs.get('update_fields')
            if update_fields is not None:
                kwargs['update_fields'] = set(update_fields) | {'status', 'updated_at'}
            super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError('حذف دستورکار از این مسیر مجاز نیست.')

    def __str__(self):
        return self.title


class ApprovalLog(models.Model):
    objects = ApprovalLogQuerySet.as_manager()
    class Stage(models.TextChoices):
        PRODUCTION = 'PRODUCTION', 'واحد تولید'
        QC = 'QC', 'کنترل کیفیت'

    work_order = models.ForeignKey(WorkOrder, on_delete=models.PROTECT, related_name='approvals', verbose_name="دستورکار")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, verbose_name="کاربر تأییدکننده")
    stage = models.CharField(max_length=20, choices=Stage.choices, verbose_name="مرحله تأیید")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ثبت")

    class Meta:
        unique_together = ('work_order', 'stage')
        verbose_name = "لاگ تأیید"
        verbose_name_plural = "لاگ‌های تأیید"

    @classmethod
    def record(cls, work_order, user, stage):
        approval = cls(work_order=work_order, user=user, stage=stage)
        approval._workflow_authorized = True
        approval.save()
        return approval

    def save(self, *args, **kwargs):
        if not getattr(self, '_workflow_authorized', False):
            raise ValidationError('ثبت سابقه تأیید فقط از مسیر گردش‌کار مجاز است.')
        if self.pk:
            raise ValidationError('سابقه تأیید قابل ویرایش نیست.')
        with transaction.atomic():
            order = WorkOrder.objects.select_for_update().get(pk=self.work_order_id)
            if self.stage == self.Stage.PRODUCTION:
                if not self.user.groups.filter(name='Production').exists():
                    raise ValidationError({'user': 'عضویت در گروه Production برای تأیید تولید لازم است.'})
                if order.status != WorkOrder.Status.READY_FOR_PRODUCTION:
                    raise ValidationError({'work_order': 'دستورکار آماده تأیید تولید نیست.'})
            elif self.stage == self.Stage.QC:
                if not self.user.groups.filter(name='Quality Control').exists():
                    raise ValidationError({'user': 'عضویت در گروه Quality Control برای تأیید QC لازم است.'})
                if order.status != WorkOrder.Status.PRODUCTION_APPROVED:
                    raise ValidationError({'work_order': 'ابتدا باید تأیید تولید انجام شود.'})
                production = self.work_order.approvals.filter(stage=self.Stage.PRODUCTION).first()
                if production and production.user_id == self.user_id:
                    raise ValidationError({'user': 'تأییدکننده تولید نمی‌تواند QC همان دستورکار را نیز تأیید کند.'})
            else:
                raise ValidationError({'stage': 'مرحله تأیید نامعتبر است.'})
            self.full_clean()
            super().save(*args, **kwargs)
            del self._workflow_authorized

    def delete(self, *args, **kwargs):
        raise ValidationError('سابقه تأیید قابل حذف نیست.')

    def __str__(self):
        return f"{self.work_order.title} - {self.get_stage_display()} - {self.user}"
