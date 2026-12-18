"""Run with the real ADK runner and an in-memory scripted LLM."""

import asyncio

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from agents.evaluate import cases
from agents.investigation import investigate
from agents.provider import run


class Scripted(BaseLlm):
    async def generate_content_async(self, llm_request, stream=False):
        tools = llm_request.tools_dict
        last = llm_request.contents[-1].parts[0]
        if tools and not last.function_response:
            part = types.Part.from_function_call(name=next(iter(tools)), args={})
        else:
            part = types.Part(
                text='{"comparison":{"hypothesis":null,"references":[],"abstain":true},"categories":["freshness_breach"],"priority":"freshness_breach"}'
            )
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


def scripted(q, trace):
    return asyncio.run(run(Scripted(model="fake"), q, trace))


if __name__ == "__main__":
    result = investigate(list(cases())[1][0], [], [], "why", provider=scripted)
    assert len(result["trace"]) == 11
    print(result["trace"][-4:])
