from django.db.models import ProtectedError
from django.test import SimpleTestCase
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.test import APIRequestFactory
from rest_framework.views import APIView

from core.exceptions import PROTECTED_DELETE_MESSAGE, exception_handler


class _BlockedDelete(APIView):
    authentication_classes = []
    permission_classes = []

    def delete(self, request):
        raise ProtectedError("blocked", set())


class _Missing(APIView):
    authentication_classes = []
    permission_classes = []

    def get(self, request):
        raise NotFound()


class ProtectedDeleteHandlerTests(SimpleTestCase):
    def test_setting_points_at_the_handler(self):
        from rest_framework.settings import api_settings

        self.assertIs(api_settings.EXCEPTION_HANDLER, exception_handler)

    def test_protected_delete_is_a_clear_400_not_a_500(self):
        resp = _BlockedDelete.as_view()(APIRequestFactory().delete("/x"))
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(resp.data["code"], "protected")
        self.assertEqual(resp.data["non_field_errors"], [PROTECTED_DELETE_MESSAGE])

    def test_other_errors_keep_drf_behaviour(self):
        resp = _Missing.as_view()(APIRequestFactory().get("/x"))
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    def test_unrelated_exceptions_still_propagate(self):
        self.assertIsNone(exception_handler(ValueError("boom"), {}))
