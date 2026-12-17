from rest_framework import serializers
from .models import Workshop, WorkOrder, ApprovalLog


class WorkshopSerializer(serializers.ModelSerializer):
    class Meta:
        model = Workshop
        fields = ('id', 'name', 'code', 'created_at')


class ApprovalLogSerializer(serializers.ModelSerializer):
    user_username = serializers.CharField(source='user.username', read_only=True)

    class Meta:
        model = ApprovalLog
        fields = ('id', 'work_order', 'user', 'user_username', 'stage', 'created_at')
        read_only_fields = ('created_at',)


class WorkOrderSerializer(serializers.ModelSerializer):
    workshop_name = serializers.CharField(source='workshop.name', read_only=True)
    parent_title = serializers.CharField(source='parent.title', read_only=True)
    approval_logs = ApprovalLogSerializer(source='approvals', many=True, read_only=True)

    class Meta:
        model = WorkOrder
        fields = (
            'id',
            'title',
            'description',
            'workshop',
            'workshop_name',
            'parent',
            'parent_title',
            'status',
            'created_at',
            'updated_at',
            'approval_logs',
        )
        read_only_fields = ('created_at', 'updated_at')
