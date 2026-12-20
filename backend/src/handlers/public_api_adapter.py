"""API Gateway adapter for the unauthenticated public API."""

from .public_api import handler as public_api_handler


def handler(event, context):
    return public_api_handler(event, context)
