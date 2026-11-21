"""Project-wide DRF exception handler.

A delete blocked by on_delete=PROTECT raises ProtectedError, which DRF does not
know about, so it surfaced as an unhandled 500. Any view that does not catch it
itself now returns a clear 400 instead, and the transaction is rolled back.
"""
from django.db.models import ProtectedError, RestrictedError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler
from rest_framework.views import set_rollback

PROTECTED_DELETE_MESSAGE = (
    "This record is still referenced by other records and cannot be deleted. "
    "Deactivate it instead, or remove the records that use it first."
)


def exception_handler(exc, context):
    if isinstance(exc, (ProtectedError, RestrictedError)):
        set_rollback()
        return Response(
            {"non_field_errors": [PROTECTED_DELETE_MESSAGE], "code": "protected"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return drf_exception_handler(exc, context)
