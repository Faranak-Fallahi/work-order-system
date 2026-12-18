from django.contrib import admin
from .models import Workshop, WorkOrder, ApprovalLog

@admin.register(Workshop)
class WorkshopAdmin(admin.ModelAdmin):
    list_display = ('id', 'name')
    search_fields = ('name',)


class ApprovalLogInline(admin.TabularInline):
    model = ApprovalLog
    extra = 0
    readonly_fields = ('work_order', 'stage', 'user', 'created_at')
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(WorkOrder)
class WorkOrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'workshop', 'status', 'parent', 'created_at')
    list_filter = ('status', 'workshop')
    search_fields = ('title', 'description')
    inlines = [ApprovalLogInline]
    readonly_fields = ('status', 'created_at', 'updated_at')

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj))
        if obj and obj.approvals.filter(stage=ApprovalLog.Stage.PRODUCTION).exists():
            fields.extend(('title', 'description', 'workshop', 'parent'))
        return fields

    def has_module_permission(self, request):
        return request.user.groups.filter(name='Production').exists()

    def has_add_permission(self, request):
        return request.user.groups.filter(name='Production').exists()

    def has_change_permission(self, request, obj=None):
        return request.user.groups.filter(name='Production').exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ApprovalLog)
class ApprovalLogAdmin(admin.ModelAdmin):
    list_display = ('id', 'work_order', 'stage', 'user', 'created_at')
    list_filter = ('stage', 'created_at')
    search_fields = ('work_order__title', 'user__username')
    readonly_fields = ('work_order', 'stage', 'user', 'created_at')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_view_permission(self, request, obj=None):
        return request.user.has_perm('workorders.view_approvallog')

    def has_delete_permission(self, request, obj=None):
        return False
