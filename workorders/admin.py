from django.contrib import admin
from .models import Workshop, WorkOrder, ApprovalLog

@admin.register(Workshop)
class WorkshopAdmin(admin.ModelAdmin):
    list_display = ('id', 'name')
    search_fields = ('name',)
    
    
    
class ApprovalLogInline(admin.TabularInline):
    model = ApprovalLog
    extra = 0  
    readonly_fields = ('created_at',)
    
    
@admin.register(WorkOrder)
class WorkOrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'workshop', 'status', 'parent', 'created_at')
    list_filter = ('status', 'workshop')
    search_fields = ('title', 'description')
    inlines = [ApprovalLogInline]


@admin.register(ApprovalLog)
class ApprovalLogAdmin(admin.ModelAdmin):
    list_display = ('id', 'work_order', 'stage', 'user', 'created_at')
    list_filter = ('stage', 'created_at')
    search_fields = ('work_order__title', 'user__username')
    readonly_fields = ('created_at',)