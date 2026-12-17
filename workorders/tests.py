from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError as ModelValidationError
from rest_framework.test import APITestCase

from .models import WorkOrder, Workshop


User = get_user_model()


class WorkOrderAPITests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='tester', password='password123')
        self.production = Group.objects.create(name='Production')
        self.quality = Group.objects.create(name='Quality Control')
        self.client.force_authenticate(user=self.user)
        self.workshop = Workshop.objects.create(name='Workshop')

    def order(self, title='Order', parent=None):
        return WorkOrder.objects.create(title=title, workshop=self.workshop, parent=parent)

    def test_workshop_api_list(self):
        response = self.client.get('/api/workshops/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]['name'], 'Workshop')

    def test_status_is_read_only(self):
        order = self.order()
        response = self.client.patch(f'/api/work-orders/{order.pk}/', {'status': WorkOrder.Status.COMPLETED})
        self.assertEqual(response.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.status, WorkOrder.Status.READY_FOR_PRODUCTION)

    def test_api_rejects_self_parent(self):
        order = self.order()
        response = self.client.patch(f'/api/work-orders/{order.pk}/', {'parent': order.pk}, format='json')
        self.assertEqual(response.status_code, 400)

    def test_child_cannot_be_approved_before_parent(self):
        parent = self.order('Parent')
        child = self.order('Child', parent)
        self.user.groups.add(self.production)
        response = self.client.post(f'/api/work-orders/{child.pk}/approve-production/')
        self.assertEqual(response.status_code, 400)

    def test_approval_permissions_are_group_specific(self):
        order = self.order()
        self.assertEqual(self.client.post(f'/api/work-orders/{order.pk}/approve-production/').status_code, 403)
        self.user.groups.add(self.production)
        self.assertEqual(self.client.post(f'/api/work-orders/{order.pk}/approve-production/').status_code, 200)
        self.assertEqual(self.client.post(f'/api/work-orders/{order.pk}/approve-qc/').status_code, 403)
        self.user.groups.clear()
        self.user.groups.add(self.quality)
        self.assertEqual(self.client.post(f'/api/work-orders/{order.pk}/approve-qc/').status_code, 200)

    def test_superuser_can_approve_both_stages(self):
        admin = User.objects.create_superuser(username='admin', password='password123')
        self.client.force_authenticate(user=admin)
        order = self.order()
        self.assertEqual(self.client.post(f'/api/work-orders/{order.pk}/approve-production/').status_code, 200)
        self.assertEqual(self.client.post(f'/api/work-orders/{order.pk}/approve-qc/').status_code, 200)

    def test_work_order_is_locked_after_production_approval(self):
        self.user.groups.add(self.production)
        order = self.order()
        self.client.post(f'/api/work-orders/{order.pk}/approve-production/')
        for method in (self.client.patch, self.client.put):
            response = method(f'/api/work-orders/{order.pk}/', {'title': 'Changed', 'workshop': self.workshop.pk}, format='json')
            self.assertEqual(response.status_code, 400)
        order.refresh_from_db()
        self.assertEqual(order.title, 'Order')

    def test_parent_completion_releases_child(self):
        self.user.groups.add(self.production)
        parent = self.order('Parent')
        child = self.order('Child', parent)
        self.assertEqual(child.status, WorkOrder.Status.WAITING_FOR_PREDECESSOR)
        self.client.post(f'/api/work-orders/{parent.pk}/approve-production/')
        self.user.groups.remove(self.production)
        self.user.groups.add(self.quality)
        self.client.post(f'/api/work-orders/{parent.pk}/approve-qc/')
        child.refresh_from_db()
        self.assertEqual(child.status, WorkOrder.Status.READY_FOR_PRODUCTION)

    def test_multilevel_cycle_is_rejected(self):
        first = self.order('A')
        second = self.order('B', first)
        third = self.order('C', second)
        first.parent = third
        with self.assertRaises(ModelValidationError):
            first.save()

    def test_parent_change_keeps_child_waiting_until_parent_completes(self):
        first = self.order('First')
        second = self.order('Second')
        child = self.order('Child')
        child.parent = first
        child.save()
        child.parent = second
        child.status = WorkOrder.Status.READY_FOR_PRODUCTION
        child.save()
        child.refresh_from_db()
        self.assertEqual(child.status, WorkOrder.Status.WAITING_FOR_PREDECESSOR)

    def test_approval_response_includes_approver(self):
        self.user.groups.add(self.production)
        response = self.client.post(f'/api/work-orders/{self.order().pk}/approve-production/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['approvals'][0]['user_username'], self.user.username)
