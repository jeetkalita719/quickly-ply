"""OpenAI: a real Fill Plan request comes back in the structured shape the builder asks for."""

from __future__ import annotations

import os

import pytest
from openai import OpenAI

from quickly_ply.adapters.openai_llm import OpenAILLM
from quickly_ply.config import DEFAULT_LLM_MODEL
from quickly_ply.fill_plan import FormField, Kind, build_fill_plan
from quickly_ply.profile import load_profile
from tests.conftest import SAMPLE_PROFILE
from tests.smoke.conftest import require

pytestmark = pytest.mark.smoke


def test_openai_returns_a_fill_plan_in_the_structured_shape() -> None:
    env = require("OPENAI_API_KEY")
    llm = OpenAILLM(OpenAI(api_key=env["OPENAI_API_KEY"]), os.environ.get("LLM_MODEL") or DEFAULT_LLM_MODEL)
    fields = [FormField(label="Email address", kind=Kind.TEXT, required=True),
              FormField(label="Are you willing to relocate to Bengaluru?", kind=Kind.RADIO, required=True,
                        options=["Yes", "No"])]

    planned = build_fill_plan(llm, load_profile(SAMPLE_PROFILE), [], fields,
                              "Acme Robotics is hiring a Machine Learning Engineer. Apply below.", "")

    assert planned.company == "Acme Robotics"
    assert {e.label: e.value for e in planned.fill_plan.entries} == {
        "Email address": "asha.verma.sample@example.com",
        "Are you willing to relocate to Bengaluru?": "Yes",
    }
