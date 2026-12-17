from django.db import models
from django.conf import settings
from django.core.exceptions import ValidationError


class Workshop(models.Model):
    name = models.CharField(max_length=100, verbose_name="نام کارگاه")

    def __str__(self):
        return self.name


class WorkOrder(models.Model):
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
    workshop = models.ForeignKey(Workshop, on_delete=models.CASCADE, related_name='work_orders', verbose_name="کارگاه")
    parent = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='children', verbose_name="دستورکار پیش‌نیاز")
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
        curr = self.parent if self.parent_id else None
        if curr:
            visited = {self.pk} if self.pk else set()
            if self.pk and self.parent_id == self.pk:
                raise ValidationError({'parent': 'A work order cannot be its own parent.'})
            if curr and curr.status != self.Status.COMPLETED:
                self.status = self.Status.WAITING_FOR_PREDECESSOR
        while curr is not None:
            if curr.id in visited:
                raise ValidationError({'parent': 'Circular work order dependencies are not allowed.'})
            visited.add(curr.id)
            curr = curr.parent
        if not self.parent_id and self.pk and self.status == self.Status.WAITING_FOR_PREDECESSOR:
            self.status = self.Status.READY_FOR_PRODUCTION

    def save(self, *args, **kwargs):
        if not self.pk and self.parent and self.parent.status != self.Status.COMPLETED:
            self.status = self.Status.WAITING_FOR_PREDECESSOR
        elif not self.pk and not self.parent:
            self.status = self.Status.READY_FOR_PRODUCTION
        self.full_clean()
        update_fields = kwargs.get('update_fields')
        if update_fields is not None and 'status' not in update_fields:
            kwargs['update_fields'] = set(update_fields) | {'status'}
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title


class ApprovalLog(models.Model):
    class Stage(models.TextChoices):
        PRODUCTION = 'PRODUCTION', 'واحد تولید'
        QC = 'QC', 'کنترل کیفیت'

    work_order = models.ForeignKey(WorkOrder, on_delete=models.CASCADE, related_name='approvals', verbose_name="دستورکار")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, verbose_name="کاربر تأییدکننده")
    stage = models.CharField(max_length=20, choices=Stage.choices, verbose_name="مرحله تأیید")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ثبت")

    class Meta:
        unique_together = ('work_order', 'stage')
        verbose_name = "لاگ تأیید"
        verbose_name_plural = "لاگ‌های تأیید"

    def __str__(self):
        return f"{self.work_order.title} - {self.get_stage_display()} - {self.user}"
