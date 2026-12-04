"""Keeps docs/API_CONTRACT.md and app/schemas/ in step.

Every JSON example in the contract is marked with `<!-- model: Name -->` and must be valid for
that Pydantic model. If someone changes one without the other, this test fails.
"""

import json
import re
from pathlib import Path

import pytest
from pydantic import BaseModel

from app.schemas import common, health, patients, sessions

CONTRACT = Path(__file__).resolve().parents[1] / "docs" / "API_CONTRACT.md"
EXAMPLE = re.compile(r"<!-- model: (\w+) -->\s*```json\n(.*?)```", re.DOTALL)

MODELS: dict[str, type[BaseModel]] = {
    name: obj
    for module in (common, health, patients, sessions)
    for name, obj in vars(module).items()
    if isinstance(obj, type) and issubclass(obj, BaseModel)
}

EXAMPLES = EXAMPLE.findall(CONTRACT.read_text(encoding="utf-8"))


def test_contract_has_examples_for_every_endpoint() -> None:
    names = {name for name, _ in EXAMPLES}

    expected = {"HealthResponse", "PatientOut", "SessionPhotosOut", "SessionCreate"}
    expected |= {"SessionCreated", "SessionListOut", "SessionDetail", "ErrorResponse"}
    assert expected <= names


@pytest.mark.parametrize(("model_name", "example"), EXAMPLES)
def test_example_matches_its_model(model_name: str, example: str) -> None:
    model = MODELS[model_name]

    parsed = model.model_validate_json(example)

    # Nothing in the example is ignored or changed: it reads back the same.
    assert json.loads(parsed.model_dump_json(exclude_unset=True)) == json.loads(example)
