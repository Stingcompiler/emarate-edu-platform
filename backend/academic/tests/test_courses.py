"""The database's limits on a course are answered as messages."""

import pytest

from accounts.rbac import Role


@pytest.mark.parametrize(
    "field,value", [("credit_hours", 0), ("credit_hours", 13), ("default_level", 0)]
)
def test_a_number_outside_the_range_is_a_message(api, make_user, it_program, field, value):
    client = api(make_user(Role.SYSTEM_ADMIN))
    body = {"program": it_program.pk, "code": "X1", "name_ar": "م", field: value}
    refused = client.post("/api/v1/courses", body)
    assert refused.status_code == 400 and field in refused.data["errors"]
