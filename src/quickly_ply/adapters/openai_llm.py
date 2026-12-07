"""OpenAI as the LLM, using structured output so every reply is validated against its shape."""

from __future__ import annotations

import json

from openai import ContentFilterFinishReasonError, LengthFinishReasonError, OpenAI
from pydantic import ValidationError

from quickly_ply.ports import MalformedReply, Reply


class OpenAILLM:
    def __init__(self, client: OpenAI, model: str) -> None:
        self._client = client
        self._model = model

    def complete(self, instructions: str, data: str, reply_shape: type[Reply]) -> Reply:
        # No tools are passed, so the model can only reply.
        try:
            response = self._client.responses.parse(
                model=self._model,
                instructions=instructions,
                # JSON-encoded, so page text containing "</data>" can't escape the delimiter.
                input=[{"role": "user", "content": f"<data>\n{json.dumps(data, ensure_ascii=False)}\n</data>"}],
                text_format=reply_shape,
            )
        # A reply cut short, by its length or a content filter, is out of shape too.
        except (ValidationError, LengthFinishReasonError, ContentFilterFinishReasonError) as e:
            raise MalformedReply(f"{self._model}'s reply isn't a {reply_shape.__name__}") from e
        reply = response.output_parsed
        if not isinstance(reply, reply_shape):
            raise MalformedReply(f"{self._model} returned no {reply_shape.__name__}: {response.output_text!r}")
        return reply
