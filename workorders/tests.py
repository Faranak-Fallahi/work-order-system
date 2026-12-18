from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless

from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError as ModelValidationError
from django.db import connection
from django.db.models.deletion import ProtectedError
from django.test import RequestFactory, TransactionTestCase
from rest_framework.test import APIClient, APITestCase

from .admin import ApprovalLogAdmin, WorkOrderAdmin
from .models import ApprovalLog, WorkOrder, Workshop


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
        self.user.groups.add(self.production)
        order = self.order()
        response = self.client.patch(f'/api/work-orders/{order.pk}/', {'status': WorkOrder.Status.COMPLETED})
        self.assertEqual(response.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.status, WorkOrder.Status.READY_FOR_PRODUCTION)

    def test_api_rejects_self_parent(self):
        self.user.groups.add(self.production)
        order = self.order()
        response = self.client.patch(
            f'/api/work-orders/{order.pk}/',
            {'parent': order.pk},
            format='json',
        )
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
        qc_user = User.objects.create_user(username='qc', password='password123')
        qc_user.groups.add(self.quality)
        self.client.force_authenticate(user=qc_user)
        self.assertEqual(self.client.post(f'/api/work-orders/{order.pk}/approve-qc/').status_code, 200)

    def test_superuser_without_role_cannot_approve(self):
        admin = User.objects.create_superuser(username='admin', password='password123')
        self.client.force_authenticate(user=admin)
        order = self.order()
        self.assertEqual(self.client.post(f'/api/work-orders/{order.pk}/approve-production/').status_code, 403)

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
        qc_user = User.objects.create_user(username='qc-release', password='password123')
        qc_user.groups.add(self.quality)
        self.client.force_authenticate(user=qc_user)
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

    def test_anonymous_and_roleless_users_cannot_write(self):
        order = self.order()
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get('/api/work-orders/').status_code, 403)
        self.assertEqual(self.client.post('/api/work-orders/', {'title': 'X', 'workshop': self.workshop.pk}).status_code, 403)
        self.client.force_authenticate(user=self.user)
        self.assertEqual(self.client.post('/api/work-orders/', {'title': 'X', 'workshop': self.workshop.pk}).status_code, 403)
        self.assertEqual(self.client.patch(f'/api/work-orders/{order.pk}/', {'title': 'Changed'}).status_code, 403)
        self.assertEqual(self.client.delete(f'/api/work-orders/{order.pk}/').status_code, 403)

    def test_production_can_create_and_qc_cannot_create_work_orders(self):
        payload = {'title': 'Created', 'workshop': self.workshop.pk}
        self.user.groups.add(self.production)
        self.assertEqual(self.client.post('/api/work-orders/', payload, format='json').status_code, 201)
        qc_user = User.objects.create_user(username='qc-writer', password='password123')
        qc_user.groups.add(self.quality)
        self.client.force_authenticate(user=qc_user)
        self.assertEqual(self.client.post('/api/work-orders/', payload, format='json').status_code, 403)

    def test_workshop_api_is_read_only(self):
        self.user.groups.add(self.production)
        response = self.client.post('/api/workshops/', {'name': 'New Workshop'}, format='json')
        self.assertIn(response.status_code, [403, 405])
        del_response = self.client.delete(f'/api/workshops/{self.workshop.pk}/')
        self.assertIn(del_response.status_code, [403, 405])

    def test_missing_approval_targets_return_404(self):
        self.user.groups.add(self.production)
        missing = 999999
        self.assertEqual(self.client.post(f'/api/work-orders/{missing}/approve-production/').status_code, 404)
        self.user.groups.clear()
        self.user.groups.add(self.quality)
        self.assertEqual(self.client.post(f'/api/work-orders/{missing}/approve-qc/').status_code, 404)

    def test_qc_requires_production_and_approval_cannot_repeat(self):
        order = self.order()
        qc_user = User.objects.create_user(username='qc-order', password='password123')
        qc_user.groups.add(self.quality)
        self.client.force_authenticate(user=qc_user)
        self.assertEqual(self.client.post(f'/api/work-orders/{order.pk}/approve-qc/').status_code, 400)
        self.client.force_authenticate(user=self.user)
        self.user.groups.add(self.production)
        self.assertEqual(self.client.post(f'/api/work-orders/{order.pk}/approve-production/').status_code, 200)
        self.assertEqual(self.client.post(f'/api/work-orders/{order.pk}/approve-production/').status_code, 400)
        self.client.force_authenticate(user=qc_user)
        self.assertEqual(self.client.post(f'/api/work-orders/{order.pk}/approve-qc/').status_code, 200)
        self.assertEqual(self.client.post(f'/api/work-orders/{order.pk}/approve-qc/').status_code, 400)
        self.assertEqual(order.approvals.count(), 2)

    def test_one_user_cannot_approve_both_stages(self):
        self.user.groups.add(self.production, self.quality)
        order = self.order()
        self.assertEqual(self.client.post(f'/api/work-orders/{order.pk}/approve-production/').status_code, 200)
        self.assertEqual(self.client.post(f'/api/work-orders/{order.pk}/approve-qc/').status_code, 400)
        self.assertEqual(order.approvals.count(), 1)

    def test_direct_status_change_is_derived_and_query_updates_are_blocked(self):
        order = self.order()
        order.status = WorkOrder.Status.COMPLETED
        order.save()
        self.assertEqual(order.status, WorkOrder.Status.READY_FOR_PRODUCTION)
        with self.assertRaises(ModelValidationError):
            WorkOrder.objects.filter(pk=order.pk).update(status=WorkOrder.Status.COMPLETED)

    def test_approval_logs_are_workflow_only_immutable_and_read_only_in_api(self):
        self.user.groups.add(self.production)
        order = self.order()
        response = self.client.post(f'/api/work-orders/{order.pk}/approve-production/')
        self.assertEqual(response.status_code, 200)
        approval = order.approvals.get()
        with self.assertRaises(ModelValidationError):
            ApprovalLog.objects.create(work_order=order, user=self.user, stage=ApprovalLog.Stage.QC)
        with self.assertRaises(ModelValidationError):
            approval.delete()
        self.assertEqual(self.client.post('/api/approval-logs/', {}).status_code, 405)
        self.assertEqual(self.client.delete(f'/api/approval-logs/{approval.pk}/').status_code, 405)

    def test_work_order_and_approval_history_deletion_is_blocked(self):
        self.user.groups.add(self.production)
        order = self.order()
        self.client.post(f'/api/work-orders/{order.pk}/approve-production/')
        with self.assertRaises(ModelValidationError):
            order.delete()
        with self.assertRaises(ModelValidationError):
            WorkOrder.objects.filter(pk=order.pk).delete()
        with self.assertRaises(ProtectedError):
            User.objects.filter(pk=self.user.pk).delete()
        self.assertEqual(order.approvals.count(), 1)

    def test_base_fields_are_locked_at_model_and_admin_after_production(self):
        self.user.groups.add(self.production)
        order = self.order()
        self.client.post(f'/api/work-orders/{order.pk}/approve-production/')
        order.title = 'Changed directly'
        with self.assertRaises(ModelValidationError):
            order.save()
        request = RequestFactory().get('/admin/workorders/workorder/')
        request.user = self.user
        readonly = WorkOrderAdmin(WorkOrder, AdminSite()).get_readonly_fields(request, order)
        self.assertTrue({'title', 'description', 'workshop', 'parent', 'status'}.issubset(set(readonly)))
        self.assertFalse(WorkOrderAdmin(WorkOrder, AdminSite()).has_delete_permission(request, order))

    def test_admin_work_order_writes_follow_production_role(self):
        admin_user = User.objects.create_user(username='staff-roleless', password='password123', is_staff=True)
        request = RequestFactory().get('/admin/workorders/workorder/')
        request.user = admin_user
        work_order_admin = WorkOrderAdmin(WorkOrder, AdminSite())
        self.assertFalse(work_order_admin.has_add_permission(request))
        self.assertFalse(work_order_admin.has_change_permission(request))
        admin_user.groups.add(self.production)
        self.assertTrue(work_order_admin.has_add_permission(request))
        self.assertTrue(work_order_admin.has_change_permission(request))

    def test_approval_log_admin_is_view_only(self):
        admin_user = User.objects.create_superuser(username='audit-admin', password='password123')
        request = RequestFactory().get('/admin/workorders/approvallog/')
        request.user = admin_user
        log_admin = ApprovalLogAdmin(ApprovalLog, AdminSite())
        self.assertFalse(log_admin.has_add_permission(request))
        self.assertFalse(log_admin.has_change_permission(request))
        self.assertFalse(log_admin.has_delete_permission(request))

    def test_child_created_or_reparented_to_completed_parent_is_ready(self):
        self.user.groups.add(self.production)
        parent = self.order('Parent')
        self.client.post(f'/api/work-orders/{parent.pk}/approve-production/')
        qc_user = User.objects.create_user(username='qc-complete', password='password123')
        qc_user.groups.add(self.quality)
        self.client.force_authenticate(user=qc_user)
        self.client.post(f'/api/work-orders/{parent.pk}/approve-qc/')
        child = self.order('Child', parent)
        self.assertEqual(child.status, WorkOrder.Status.READY_FOR_PRODUCTION)
        other = self.order('Other')
        child.parent = other
        child.save()
        child.parent = parent
        child.status = WorkOrder.Status.WAITING_FOR_PREDECESSOR
        child.save()
        self.assertEqual(child.status, WorkOrder.Status.READY_FOR_PRODUCTION)

    def test_api_rejects_multilevel_cycle(self):
        self.user.groups.add(self.production)
        first = self.order('First')
        second = self.order('Second', first)
        third = self.order('Third', second)
        response = self.client.patch(f'/api/work-orders/{first.pk}/', {'parent': third.pk}, format='json')
        self.assertEqual(response.status_code, 400)


@skipUnless(connection.vendor == 'postgresql', 'Concurrent row-lock behavior requires PostgreSQL.')
class WorkOrderConcurrencyTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.production = Group.objects.create(name='Production')
        self.quality = Group.objects.create(name='Quality Control')
        self.producer = User.objects.create_user(username='concurrent-producer', password='password123')
        self.producer.groups.add(self.production)
        self.qc = User.objects.create_user(username='concurrent-qc', password='password123')
        self.qc.groups.add(self.quality)
        workshop = Workshop.objects.create(name='Concurrent Workshop')
        self.parent = WorkOrder.objects.create(title='Parent', workshop=workshop)
        producer_client = APIClient()
        producer_client.force_authenticate(user=self.producer)
        response = producer_client.post(f'/api/work-orders/{self.parent.pk}/approve-production/')
        self.assertEqual(response.status_code, 200)
        self.child = WorkOrder.objects.create(title='Child', workshop=workshop)

    def test_qc_completion_racing_with_child_parent_assignment_releases_child(self):
        barrier = Barrier(2)
        failures = []

        def approve_parent():
            from django.db import close_old_connections
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                client = APIClient()
                client.force_authenticate(user=self.qc)
                response = client.post(f'/api/work-orders/{self.parent.pk}/approve-qc/')
                return response.status_code
            except Exception as error:
                failures.append(error)
                return None
            finally:
                close_old_connections()

        def attach_child():
            from django.db import close_old_connections
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                child = WorkOrder.objects.get(pk=self.child.pk)
                child.parent_id = self.parent.pk
                child.save()
                return child.status
            except Exception as error:
                failures.append(error)
                return None
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            qc_result = pool.submit(approve_parent)
            child_result = pool.submit(attach_child)
            self.assertEqual(qc_result.result(timeout=20), 200)
            child_result.result(timeout=20)

        self.assertEqual(failures, [])
        self.parent.refresh_from_db()
        self.child.refresh_from_db()
        self.assertEqual(self.parent.status, WorkOrder.Status.COMPLETED)
        self.assertEqual(self.child.parent_id, self.parent.pk)
        self.assertEqual(self.child.status, WorkOrder.Status.READY_FOR_PRODUCTION)
