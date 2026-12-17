from rest_framework import serializers
from .models import Workshop, WorkOrder, ApprovalLog


class WorkshopSerializer(serializers.ModelSerializer):
    class Meta:
        model = Workshop
        fields = ['id', 'name']


class ApprovalLogSerializer(serializers.ModelSerializer):
    user_username = serializers.ReadOnlyField(source='user.username')

    class Meta:
        model = ApprovalLog
        fields = ['id', 'stage', 'user', 'user_username', 'created_at']
        read_only_fields = ['id', 'user', 'user_username', 'created_at']


class WorkOrderSerializer(serializers.ModelSerializer):
    workshop_name = serializers.ReadOnlyField(source='workshop.name')
    parent_title = serializers.ReadOnlyField(source='parent.title')
    approvals = ApprovalLogSerializer(many=True, read_only=True)

    class Meta:
        model = WorkOrder
        fields = [
            'id', 'title', 'description', 'workshop', 'workshop_name',
            'parent', 'parent_title', 'status', 'created_at', 'updated_at', 'approvals'
        ]
        read_only_fields = ['id', 'status', 'created_at', 'updated_at', 'approvals']

    def validate(self, attrs):
        instance = getattr(self, 'instance', None)
        parent = attrs.get('parent', instance.parent if instance else None)

        if instance and parent and instance.id == parent.id:
            raise serializers.ValidationError({"parent": "دستورکار نمی‌تواند والد خودش باشد."})

        if instance and parent:
            curr = parent
            visited = {instance.id}
            while curr is not None:
                if curr.id in visited:
                    raise serializers.ValidationError({"parent": "ایجاد حلقه در روابط والد و فرزند مجاز نیست."})
                visited.add(curr.id)
                curr = curr.parent

        return attrs
