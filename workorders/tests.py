from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase
from rest_framework import status
from .models import Workshop, WorkOrder, ApprovalLog

User = get_user_model()


class WorkOrderAPITests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='tester', password='password123')
        self.client.force_authenticate(user=self.user)
        self.workshop = Workshop.objects.create(name='کارگاه تراشکاری')

    def test_workshop_api_list(self):
        response = self.client.get('/api/workshops/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['name'], 'کارگاه تراشکاری')

    def test_status_is_read_only_in_api(self):
        order = WorkOrder.objects.create(
            title='سفارش قطعه',
            workshop=self.workshop,
            status=WorkOrder.Status.READY_FOR_PRODUCTION
        )
        response = self.client.patch(f'/api/work-orders/{order.id}/', {'status': WorkOrder.Status.COMPLETED})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        order.refresh_from_db()
        self.assertEqual(order.status, WorkOrder.Status.READY_FOR_PRODUCTION)

    def test_cannot_approve_child_before_parent_completed(self):
        parent = WorkOrder.objects.create(
            title='والد',
            workshop=self.workshop,
            status=WorkOrder.Status.READY_FOR_PRODUCTION
        )
        child = WorkOrder.objects.create(
            title='فرزند',
            workshop=self.workshop,
            parent=parent
        )
        self.assertEqual(child.status, WorkOrder.Status.WAITING_FOR_PREDECESSOR)

        response = self.client.post(f'/api/work-orders/{child.id}/approve-production/')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_full_approval_workflow_and_child_release(self):
        parent = WorkOrder.objects.create(
            title='والد',
            workshop=self.workshop,
            status=WorkOrder.Status.READY_FOR_PRODUCTION
        )
        child = WorkOrder.objects.create(
            title='فرزند',
            workshop=self.workshop,
            parent=parent
        )

        resp1 = self.client.post(f'/api/work-orders/{parent.id}/approve-production/')
        self.assertEqual(resp1.status_code, status.HTTP_200_OK)
        parent.refresh_from_db()
        self.assertEqual(parent.status, WorkOrder.Status.PRODUCTION_APPROVED)

        resp2 = self.client.post(f'/api/work-orders/{parent.id}/approve-qc/')
        self.assertEqual(resp2.status_code, status.HTTP_200_OK)
        parent.refresh_from_db()
        self.assertEqual(parent.status, WorkOrder.Status.COMPLETED)

        child.refresh_from_db()
        self.assertEqual(child.status, WorkOrder.Status.READY_FOR_PRODUCTION)

    def test_duplicate_qc_approval_prevented(self):
        order = WorkOrder.objects.create(
            title='دستورکار',
            workshop=self.workshop,
            status=WorkOrder.Status.READY_FOR_PRODUCTION
        )
        self.client.post(f'/api/work-orders/{order.id}/approve-production/')
        resp1 = self.client.post(f'/api/work-orders/{order.id}/approve-qc/')
        self.assertEqual(resp1.status_code, status.HTTP_200_OK)

        resp2 = self.client.post(f'/api/work-orders/{order.id}/approve-qc/')
        self.assertEqual(resp2.status_code, status.HTTP_400_BAD_REQUEST)

    def test_api_prevents_self_parent(self):
        order = WorkOrder.objects.create(
            title='دستورکار تست',
            workshop=self.workshop,
            status=WorkOrder.Status.READY_FOR_PRODUCTION
        )
        response = self.client.patch(f'/api/work-orders/{order.id}/', {'parent': order.id})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
