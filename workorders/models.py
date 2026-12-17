from django.db import models
from django.contrib.auth.models import User

class Workshop(models.Model):
    name = models.CharField(max_length=255, unique=True, verbose_name="نام کارگاه")

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = "کارگاه"
        verbose_name_plural = "کارگاه‌ها"




class WorkOrder(models.Model):
   
    class StatusChoices(models.TextChoices):
        WAITING_FOR_PREDECESSOR = 'WAITING_FOR_PREDECESSOR', 'در انتظار تکمیل دستورکار قبلی'
        READY_FOR_PRODUCTION = 'READY_FOR_PRODUCTION', 'آماده تأیید تولید'
        PRODUCTION_APPROVED = 'PRODUCTION_APPROVED', 'تأییدشده توسط تولید'
        COMPLETED = 'COMPLETED', 'تأییدشده توسط کنترل کیفیت'

    title = models.CharField(max_length=255, verbose_name="عنوان دستورکار")
    description = models.TextField(blank=True, null=True, verbose_name="توضیحات")
    
    workshop = models.ForeignKey(Workshop, on_delete=models.PROTECT, related_name='work_orders', verbose_name="کارگاه")
    
  
    parent = models.ForeignKey(
        'self', 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        related_name='children', 
        verbose_name="دستورکار والد"
    )
    
    status = models.CharField(
        max_length=50, 
        choices=StatusChoices.choices, 
        default=StatusChoices.WAITING_FOR_PREDECESSOR, 
        verbose_name="وضعیت"
    )
    
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ایجاد")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="تاریخ بروزرسانی")

    def __str__(self):
        return f"{self.title} ({self.get_status_display()})"

    class Meta:
        verbose_name = "دستورکار"
        verbose_name_plural = "دستورکارها"




class ApprovalLog(models.Model):
    class StageChoices(models.TextChoices):
        PRODUCTION = 'PRODUCTION', 'تأیید تولید'
        QUALITY_CONTROL = 'QUALITY_CONTROL', 'تأیید کنترل کیفیت'

    work_order = models.ForeignKey(
        WorkOrder, 
        on_delete=models.CASCADE, 
        related_name='approvals', 
        verbose_name="دستورکار"
    )
    
    user = models.ForeignKey(
        User, 
        on_delete=models.PROTECT, 
        related_name='approvals', 
        verbose_name="کاربر تأییدکننده"
    )
    

    stage = models.CharField(
        max_length=30, 
        choices=StageChoices.choices, 
        verbose_name="مرحله تأیید"
    )
    

    comment = models.TextField(blank=True, null=True, verbose_name="توضیحات")
    

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="زمان ثبت تأیید")

    def __str__(self):
        return f"{self.get_stage_display()} - {self.work_order.title} توسط {self.user.username}"

    class Meta:
        verbose_name = "تاریخچه تأیید"
        verbose_name_plural = "تاریخچه تأییدها"
        unique_together = ('work_order', 'stage')
        ordering = ['-created_at']