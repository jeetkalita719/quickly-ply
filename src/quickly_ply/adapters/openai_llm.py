"""OpenAI as the LLM, using structured output so every reply is validated against its shape."""

from __future__ import annotations

import json

from openai import OpenAI

from quickly_ply.ports import Reply


class OpenAILLM:
    def __init__(self, client: OpenAI, model: str) -> None:
        self._client = client
        self._model = model

    def complete(self, instructions: str, data: str, reply_shape: type[Reply]) -> Reply:
        response = self._client.responses.parse(
            model=self._model,
            instructions=instructions,
            # JSON-encoded, so page text containing "</data>" can't escape the delimiter.
            input=[{"role": "user", "content": f"<data>\n{json.dumps(data, ensure_ascii=False)}\n</data>"}],
            text_format=reply_shape,
        )
        reply = response.output_parsed
        if not isinstance(reply, reply_shape):
            raise RuntimeError(f"{self._model} returned no {reply_shape.__name__}: {response.output_text!r}")
        return reply
