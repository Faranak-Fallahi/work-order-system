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
        if self.parent and self.parent_id == self.id:
            raise ValidationError({'parent': "یک دستورکار نمی‌تواند پیش‌نیاز خودش باشد."})

        curr = self.parent
        visited = {self.id} if self.id else set()
        while curr is not None:
            if curr.id in visited:
                raise ValidationError({'parent': "ایجاد حلقه در پیش‌نیازها مجاز نیست."})
            visited.add(curr.id)
            curr = curr.parent

    def save(self, *args, **kwargs):
        if not self.pk:
            if self.parent and self.parent.status != self.Status.COMPLETED:
                self.status = self.Status.WAITING_FOR_PREDECESSOR
            else:
                self.status = self.Status.READY_FOR_PRODUCTION
        self.full_clean()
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
