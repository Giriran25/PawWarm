"""IAM audit tests for infra/template.yaml.

These tests parse the SAM template and cross-check DynamoDB permissions against
attributes and operations used by the backend source. They require no AWS access.
"""
import ast
import re
from pathlib import Path

import pytest
import yaml

BACKEND = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = BACKEND.parent / "infra" / "template.yaml"

KEY_ATTRIBUTES = {
    "PK", "SK", "GSI1PK", "GSI1SK", "GSI2PK", "GSI2SK", "GSI3PK", "GSI3SK",
}
TASK_LIFECYCLE_ATTRIBUTES = {
    "status", "expiresAt", "claimedBy", "claimedAt", "updatedAt", "version",
    "startedAt", "completedAt", "evidenceKeys", "confirmedBy", "confirmedAt",
}
ROLES = (
    "AppApiExecutionRole",
    "PublicApiExecutionRole",
    "ScheduledRefreshExecutionRole",
)


class _CloudFormationLoader(yaml.SafeLoader):
    pass


def _construct_intrinsic(loader, _tag_suffix, node):
    if isinstance(node, yaml.ScalarNode):
        return loader.construct_scalar(node)
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node, deep=True)
    return loader.construct_mapping(node, deep=True)


_CloudFormationLoader.add_multi_constructor("!", _construct_intrinsic)


@pytest.fixture(scope="module")
def template():
    with TEMPLATE_PATH.open(encoding="utf-8") as handle:
        return yaml.load(handle, Loader=_CloudFormationLoader)


def _statements(template, role):
    return (
        template["Resources"][role]["Properties"]["Policies"][0]
        ["PolicyDocument"]["Statement"]
    )


def _actions(statement):
    action = statement["Action"]
    return action if isinstance(action, list) else [action]


def _leading_keys(statement):
    return (
        statement.get("Condition", {})
        .get("ForAllValues:StringLike", {})
        .get("dynamodb:LeadingKeys")
    )


def _allowlist(statement):
    return (
        statement.get("Condition", {})
        .get("ForAllValues:StringEquals", {})
        .get("dynamodb:Attributes")
    )


def _find(statements, action, leading, contains=None):
    matches = [
        statement
        for statement in statements
        if _actions(statement) == [action]
        and _leading_keys(statement) == leading
        and (contains is None or contains in (_allowlist(statement) or []))
    ]
    assert len(matches) == 1, (
        f"expected exactly one {action} statement for {leading} / {contains}, "
        f"got {len(matches)}"
    )
    return matches[0]


def _assert_transaction_only(statement):
    condition = statement["Condition"]
    assert condition["ForAnyValue:StringEquals"][
        "dynamodb:EnclosingOperation"
    ] == ["TransactWriteItems"]
    assert condition["StringEqualsIfExists"]["dynamodb:ReturnValues"] == "NONE"
    assert condition["Null"]["dynamodb:LeadingKeys"] == "false"
    assert condition["Null"]["dynamodb:Attributes"] == "false"


# ---------------------------------------------------------------- structure


def test_no_wildcard_dynamodb_or_administrative_permissions(template):
    for role in ROLES:
        properties = template["Resources"][role]["Properties"]
        assert "ManagedPolicyArns" not in properties
        for statement in _statements(template, role):
            for action in _actions(statement):
                assert action not in {"*", "dynamodb:*", "s3:*"}
                assert action != "dynamodb:Scan"
                # Transactions are authorized through their item-level actions.
                assert action != "dynamodb:TransactWriteItems"


def test_every_attribute_allowlist_includes_all_table_and_gsi_keys(template):
    checked = 0
    for role in ROLES:
        for statement in _statements(template, role):
            for operator, condition_values in statement.get("Condition", {}).items():
                if "dynamodb:Attributes" in condition_values and operator != "Null":
                    attributes = condition_values["dynamodb:Attributes"]
                    assert KEY_ATTRIBUTES <= set(attributes), (
                        role,
                        _actions(statement),
                        sorted(KEY_ATTRIBUTES - set(attributes)),
                    )
                    assert len(attributes) == len(set(attributes)), (
                        "duplicate attribute in allowlist",
                        role,
                        _actions(statement),
                    )
                    checked += 1
    # AppApi 6 + PublicApi 7 + ScheduledRefresh 2.
    assert checked == 15


# ---------------------------------------------------------------- AppApi


def test_task_update_is_attribute_restricted_to_the_five_lifecycle_operations(template):
    statements = _statements(template, "AppApiExecutionRole")
    task_updates = [
        statement
        for statement in statements
        if "dynamodb:UpdateItem" in _actions(statement)
        and "TASK#*" in (_leading_keys(statement) or [])
    ]
    assert len(task_updates) == 1, (
        "TASK#* UpdateItem must exist exactly once and never be unrestricted"
    )
    condition = task_updates[0]["Condition"]
    assert _leading_keys(task_updates[0]) == ["TASK#*"]
    assert set(condition["ForAllValues:StringEquals"]["dynamodb:Attributes"]) == (
        KEY_ATTRIBUTES | TASK_LIFECYCLE_ATTRIBUTES
    )
    assert condition["StringEquals"]["dynamodb:ReturnValues"] == "NONE"
    assert condition["Null"] == {
        "dynamodb:LeadingKeys": "false",
        "dynamodb:Attributes": "false",
    }


def test_observation_review_and_score_updates_are_transaction_only(template):
    statements = _statements(template, "AppApiExecutionRole")
    shelter_review = _find(statements, "dynamodb:UpdateItem", ["SHELTER#*"])
    verified_condition = _find(
        statements, "dynamodb:UpdateItem", ["COMM#*"], "lastVerifiedAt"
    )
    score_update = _find(
        statements, "dynamodb:UpdateItem", ["COMM#*"], "currentScore"
    )
    for statement in (shelter_review, verified_condition, score_update):
        _assert_transaction_only(statement)
    assert {"trust", "status", "reviewedBy", "reviewedAt", "reviewReason"} <= set(
        _allowlist(shelter_review)
    )


def test_app_api_can_reread_observation_after_a_failed_review_transaction(template):
    statements = _statements(template, "AppApiExecutionRole")
    reread = [
        statement
        for statement in statements
        if _actions(statement) == ["dynamodb:GetItem"]
        and _leading_keys(statement) == ["SHELTER#*"]
    ]
    assert len(reread) == 1
    condition = reread[0]["Condition"]
    assert set(_allowlist(reread[0])) == KEY_ATTRIBUTES | {"trust"}
    # IfExists is required because this condition key is not present in every
    # DynamoDB request context; when present, it must require a projection.
    assert condition["StringEqualsIfExists"]["dynamodb:Select"] == (
        "SPECIFIC_ATTRIBUTES"
    )
    assert condition["Null"]["dynamodb:LeadingKeys"] == "false"
    assert condition["Null"]["dynamodb:Attributes"] == "false"


# ---------------------------------------------------------------- ScheduledRefresh


def test_scheduled_refresh_score_writes_are_transaction_only(template):
    statements = _statements(template, "ScheduledRefreshExecutionRole")
    history_put = _find(
        statements, "dynamodb:PutItem", ["COMM#*"], "scoreId"
    )
    score_update = _find(
        statements, "dynamodb:UpdateItem", ["COMM#*"], "currentScore"
    )
    _assert_transaction_only(history_put)
    _assert_transaction_only(score_update)


# ---------------------------------------------------------------- PublicApi


def test_public_reads_match_projections_and_keep_private_fields_out(template):
    statements = _statements(template, "PublicApiExecutionRole")

    expected = {
        "get_qr_token": (
            {"communityId", "shelterId", "active"},
            "QR#*",
        ),
        "get_public_community": (
            {"communityId", "name", "city", "publicLatitude", "publicLongitude"},
            "COMM#*",
        ),
        "get_shelter_by_qr shelter": (
            {"shelterId", "type"},
            "COMM#*",
        ),
    }

    reads = [
        statement for statement in statements
        if _actions(statement) == ["dynamodb:GetItem"]
    ]

    assert len(reads) == 3

    for name, (application_attributes, leading) in expected.items():
        matches = [
            statement
            for statement in reads
            if _leading_keys(statement) == [leading]
            and set(_allowlist(statement)) == KEY_ATTRIBUTES | application_attributes
        ]

        assert len(matches) == 1, name

        condition = matches[0]["Condition"]

        assert condition["StringEqualsIfExists"]["dynamodb:Select"] == (
            "SPECIFIC_ATTRIBUTES"
        )

    private = {
        "exactLatitude",
        "exactLongitude",
        "maintainerId",
        "latitude",
        "longitude",
    }

    for statement in statements:
        assert not private & set(_allowlist(statement) or [])

    # Query operations explicitly use Select=SPECIFIC_ATTRIBUTES.
    queries = [
        statement for statement in statements
        if _actions(statement) == ["dynamodb:Query"]
    ]

    assert len(queries) == 2

    for statement in queries:
        assert statement["Condition"]["StringEquals"][
            "dynamodb:Select"
        ] == "SPECIFIC_ATTRIBUTES"


# ---------------------------------------------------------------- code cross-checks


def _source(name):
    found = list((BACKEND / "src").rglob(name))
    assert len(found) == 1, f"expected exactly one {name} under backend/src, found {found}"
    return ast.parse(found[0].read_text(encoding="utf-8"))


def _expression_attributes(update_expression, condition_expression, names):
    """Top-level attribute names referenced by update and condition expressions."""
    resolve = lambda token: names.get(token, token)
    found = set()
    set_part, _, remove_part = update_expression.partition("REMOVE")
    set_part = set_part.replace("SET", "", 1)
    for target in re.findall(r"(#?\w+)\s*=", set_part):
        found.add(resolve(target))
    if remove_part.strip():
        for target in re.split(r"\s*,\s*", remove_part.strip()):
            found.add(resolve(target))
    if condition_expression:
        keywords = {
            "AND", "OR", "NOT", "IN", "attribute_exists",
            "attribute_not_exists", "begins_with", "contains", "size",
        }
        for token in re.findall(r"(?<![:\w])(#?[A-Za-z_]\w*)", condition_expression):
            if token not in keywords:
                found.add(resolve(token))
    return found


def _constant(node):
    return node.value if isinstance(node, ast.Constant) else None


def _dict_of(node):
    if not isinstance(node, ast.Dict):
        return {}
    return {_constant(key): value for key, value in zip(node.keys, node.values)}


def _string_map(node, function):
    """Resolve inline or local ExpressionAttributeNames dictionaries."""
    if node is None:
        return {}
    if isinstance(node, ast.Name):
        assignments = [
            item.value
            for item in ast.walk(function)
            if isinstance(item, ast.Assign)
            and any(getattr(target, "id", None) == node.id for target in item.targets)
            and isinstance(item.value, ast.Dict)
        ]
        assert assignments, f"could not resolve ExpressionAttributeNames variable {node.id}"
        node = assignments[-1]
    if not isinstance(node, ast.Dict):
        return {}
    return {
        _constant(key): _constant(value)
        for key, value in zip(node.keys, node.values)
    }


def test_task_update_allowlist_covers_every_attribute_used_by_tasks_py(template):
    tree = _source("tasks.py")
    allowlist = set(
        _allowlist(
            _find(
                _statements(template, "AppApiExecutionRole"),
                "dynamodb:UpdateItem",
                ["TASK#*"],
            )
        )
    )
    operations = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "update_item":
            arguments = {keyword.arg: keyword.value for keyword in node.keywords}
            names = {
                _constant(key): _constant(value)
                for key, value in zip(
                    arguments["ExpressionAttributeNames"].keys,
                    arguments["ExpressionAttributeNames"].values,
                )
            }
            used = _expression_attributes(
                _constant(arguments["UpdateExpression"]),
                _constant(arguments["ConditionExpression"]),
                names,
            )
            assert used <= allowlist, sorted(used - allowlist)
            assert _constant(arguments["ReturnValues"]) == "NONE"
            operations += 1
    assert operations == 5


def test_transaction_allowlists_cover_every_attribute_used_by_db_py(template):
    tree = _source("db.py")
    functions = {
        function.name: function
        for function in ast.walk(tree)
        if isinstance(function, ast.FunctionDef)
    }

    def update_dicts(function):
        return [
            _dict_of(node)
            for node in ast.walk(function)
            if isinstance(node, ast.Dict)
            and "UpdateExpression" in {_constant(key) for key in node.keys}
        ]

    app_statements = _statements(template, "AppApiExecutionRole")
    scheduled_statements = _statements(
        template, "ScheduledRefreshExecutionRole"
    )
    review_updates = update_dicts(functions["review_observation"])
    assert len(review_updates) == 2
    review_allowlists = [
        set(_allowlist(_find(app_statements, "dynamodb:UpdateItem", ["SHELTER#*"]))),
        set(_allowlist(_find(
            app_statements,
            "dynamodb:UpdateItem",
            ["COMM#*"],
            "lastVerifiedAt",
        ))),
    ]
    for update, allowlist in zip(review_updates, review_allowlists):
        names = _string_map(
            update.get("ExpressionAttributeNames"),
            functions["review_observation"],
        )
        used = _expression_attributes(
            _constant(update["UpdateExpression"]),
            _constant(update.get("ConditionExpression")),
            names,
        )
        assert used <= allowlist, sorted(used - allowlist)

    score_updates = update_dicts(functions["put_score"])
    assert len(score_updates) == 1
    score_names = _string_map(
        score_updates[0].get("ExpressionAttributeNames"),
        functions["put_score"],
    )
    score_attributes = _expression_attributes(
        _constant(score_updates[0]["UpdateExpression"]),
        None,
        score_names,
    )
    for statements in (app_statements, scheduled_statements):
        score_statement = _find(
            statements, "dynamodb:UpdateItem", ["COMM#*"], "currentScore"
        )
        assert score_attributes <= set(_allowlist(score_statement)), sorted(
            score_attributes - set(_allowlist(score_statement))
        )

    score_item_assignment = next(
        node
        for node in ast.walk(functions["put_score"])
        if isinstance(node, ast.Assign)
        and any(getattr(target, "id", None) == "score_item" for target in node.targets)
    )
    written = {_constant(key) for key in score_item_assignment.value.keys}
    written |= {
        _constant(node.targets[0].slice)
        for node in ast.walk(functions["put_score"])
        if isinstance(node, ast.Assign)
        and isinstance(node.targets[0], ast.Subscript)
        and getattr(node.targets[0].value, "id", None) == "score_item"
    }
    history_statement = _find(
        scheduled_statements, "dynamodb:PutItem", ["COMM#*"], "scoreId"
    )
    assert written <= set(_allowlist(history_statement)), sorted(
        written - set(_allowlist(history_statement))
    )
