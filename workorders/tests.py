from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Workshop, WorkOrder, ApprovalLog


class WorkOrderModelValidationTests(APITestCase):

    def setUp(self):
        self.workshop = Workshop.objects.create(name='کارگاه نجاری')
        self.wo1 = WorkOrder.objects.create(
            title='دستورکار ۱',
            workshop=self.workshop,
            status=WorkOrder.StatusChoices.READY_FOR_PRODUCTION
        )

    def test_prevent_self_parent(self):
        self.wo1.parent = self.wo1
        with self.assertRaises(ValidationError):
            self.wo1.clean()


class WorkOrderBusinessLogicTests(APITestCase):

    def setUp(self):
        self.user = User.objects.create_user(username='tester', password='password123')
        self.client.force_authenticate(user=self.user)

        self.workshop = Workshop.objects.create(name='کارگاه نجاری')

        self.parent_wo = WorkOrder.objects.create(
            title='ساخت اسکلت مبل',
            workshop=self.workshop,
            status=WorkOrder.StatusChoices.READY_FOR_PRODUCTION
        )

        self.child_wo = WorkOrder.objects.create(
            title='رویه کوبی پارچه',
            workshop=self.workshop,
            parent=self.parent_wo,
            status=WorkOrder.StatusChoices.WAITING_FOR_PREDECESSOR
        )

    def test_prevent_child_approval_before_parent_completion(self):
        url = reverse('workorder-approve-production', kwargs={'pk': self.child_wo.pk})
        response = self.client.post(url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_prevent_qc_approval_before_production_approved(self):
        url = reverse('workorder-approve-qc', kwargs={'pk': self.parent_wo.pk})
        response = self.client.post(url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_full_workflow_and_auto_release_child(self):
        url_parent_prod = reverse('workorder-approve-production', kwargs={'pk': self.parent_wo.pk})
        res_prod = self.client.post(url_parent_prod, {'comment': 'تولید اسکلت انجام شد'})
        self.assertEqual(res_prod.status_code, status.HTTP_200_OK)

        self.parent_wo.refresh_from_db()
        self.assertEqual(self.parent_wo.status, WorkOrder.StatusChoices.PRODUCTION_APPROVED)

        url_parent_qc = reverse('workorder-approve-qc', kwargs={'pk': self.parent_wo.pk})
        res_qc = self.client.post(url_parent_qc, {'comment': 'کنترل کیفیت اسکلت تأیید شد'})
        self.assertEqual(res_qc.status_code, status.HTTP_200_OK)

        self.parent_wo.refresh_from_db()
        self.assertEqual(self.parent_wo.status, WorkOrder.StatusChoices.COMPLETED)

        self.child_wo.refresh_from_db()
        self.assertEqual(self.child_wo.status, WorkOrder.StatusChoices.READY_FOR_PRODUCTION)

        url_child_prod = reverse('workorder-approve-production', kwargs={'pk': self.child_wo.pk})
        res_child_prod = self.client.post(url_child_prod)
        self.assertEqual(res_child_prod.status_code, status.HTTP_200_OK)

    def test_duplicate_production_approval_is_rejected(self):
        url = reverse('workorder-approve-production', kwargs={'pk': self.parent_wo.pk})
        first_response = self.client.post(url)
        self.assertEqual(first_response.status_code, status.HTTP_200_OK)

        second_response = self.client.post(url)
        self.assertEqual(second_response.status_code, status.HTTP_400_BAD_REQUEST)

        self.assertEqual(
            ApprovalLog.objects.filter(
                work_order=self.parent_wo,
                stage=ApprovalLog.StageChoices.PRODUCTION
            ).count(),
            1
        )
