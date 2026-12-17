from django.contrib import admin
from .models import Workshop, WorkOrder

@admin.register(Workshop)
class WorkshopAdmin(admin.ModelAdmin):
    list_display = ('id', 'name')
    search_fields = ('name',)
    

@admin.register(WorkOrder)
class WorkOrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'workshop', 'status', 'parent', 'created_at')
    
    list_filter = ('status', 'workshop')
    
    search_fields = ('title', 'description')
