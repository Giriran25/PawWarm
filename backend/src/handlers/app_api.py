import json


def response(status_code, body):
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json"
        },
        "body": json.dumps(body)
    }


def handler(event, context):

    path = event.get("rawPath", "/")
    method = event.get("requestContext", {}).get(
        "http", {}
    ).get("method", "GET")

    if method == "GET" and path == "/health":

        return response(
            200,
            {
                "success": True,
                "project": "PAWWARM",
                "service": "backend-api",
                "status": "healthy",
                "version": "0.1.0"
            }
        )

    return response(
        404,
        {
            "success": False,
            "message": "Route not found"
        }
    )