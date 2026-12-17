"""
Client for the language model behind api.ai (docs/core-ai-preparation.md, 7).

ClaudeClient wraps the anthropic SDK: one SDK client per call (no client on
module level, max_retries=0), the system prompt with cache_control, and the
SDK errors mapped to AiTimeout, AiUnavailable and AiError. The log only gets
stop_reason and usage, never the key, the prompt or the answer.

Model, key and limits come from the caller (api.ai reads them from api_setting
on every call), there is no model name in this module.
"""
from core import log
from core.exceptions import AiError, AiTimeout, AiUnavailable

logger=log.create_logger(__name__)

# HTTP status codes that mean "try again later"
UNAVAILABLE_STATUS=[429, 503, 529]


class ToolCall:
    def __init__(self, id, name, input):
        self.id=id
        self.name=name
        self.input=input

    # tool_result block for the next user message
    def result(self, text):
        return {"type": "tool_result", "tool_use_id": self.id, "content": str(text), "is_error": False}

    def error(self, text):
        return {"type": "tool_result", "tool_use_id": self.id, "content": str(text), "is_error": True}

    def __repr__(self):
        return f"<ToolCall {self.name} {self.id}>"


class ChatReply:
    def __init__(self, stop_reason, content, usage):
        self.stop_reason=stop_reason
        self._content=content
        self.text="".join(b["text"] for b in content if b["type"]=="text")
        self.tool_calls=[ToolCall(b["id"], b["name"], b["input"]) for b in content if b["type"]=="tool_use"]
        self.usage=usage

    # the answer as JSON-able assistant message for the next call
    def as_message(self):
        return {"role": "assistant", "content": [dict(b) for b in self._content]}

    def __repr__(self):
        return f"<ChatReply {self.stop_reason} tool_calls={len(self.tool_calls)}>"


def _block_to_dict(block):
    block_type=getattr(block, "type", None)
    if block_type=="text":
        return {"type": "text", "text": block.text}
    if block_type=="tool_use":
        return {"type": "tool_use", "id": block.id, "name": block.name, "input": dict(block.input or {})}
    # other block types are not used by api.ai (no thinking, no server tools)
    return None


#
# input_tokens of the API does not include the tokens read from or written to the
# prompt cache (system prompt with cache_control). They are passed on as
# cache_creation_input_tokens/cache_read_input_tokens, but only when they are set.
#
CACHE_USAGE_FIELDS=("cache_creation_input_tokens", "cache_read_input_tokens")


def _usage_to_dict(usage):
    result={
        "input_tokens": getattr(usage, "input_tokens", 0) or 0,
        "output_tokens": getattr(usage, "output_tokens", 0) or 0,
    }
    for field in CACHE_USAGE_FIELDS:
        value=getattr(usage, field, 0)
        if isinstance(value, int) and value>0:
            result[field]=value
    return result


class ClaudeClient:
    #
    # sdk: the anthropic module (default) or a replacement in tests
    #
    def __init__(self, api_key, model, max_tokens, sdk=None):
        if not api_key:
            raise AiError("ai.api_key not set")
        if not model:
            raise AiError("ai.model not set")
        self._api_key=api_key
        self._model=model
        self._max_tokens=int(max_tokens)
        self._sdk=sdk

    def _get_sdk(self):
        if self._sdk is None:
            try:
                import anthropic
            except ImportError:
                raise AiError("python package anthropic not installed")
            self._sdk=anthropic
        return self._sdk

    def chat(self, messages, system=None, tools=None, timeout=60):
        sdk=self._get_sdk()

        args={
            "model": self._model,
            "max_tokens": self._max_tokens,
            "messages": messages,
        }
        if system:
            args["system"]=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
        if tools:
            args["tools"]=tools

        try:
            client=sdk.Anthropic(api_key=self._api_key, timeout=timeout, max_retries=0)
            response=client.messages.create(**args)
        except Exception as err:
            raise self._map_error(sdk, err) from err

        content=[b for b in (_block_to_dict(block) for block in response.content) if b is not None]
        usage=_usage_to_dict(response.usage)
        logger.info(f"ai chat stop_reason={response.stop_reason} usage={usage}")
        return ChatReply(response.stop_reason, content, usage)

    #
    # SDK error -> AiTimeout, AiUnavailable or AiError. The text of the SDK error
    # does not contain the key.
    #
    def _map_error(self, sdk, err):
        if isinstance(err, sdk.APITimeoutError):
            return AiTimeout("model did not answer in time")
        if isinstance(err, sdk.APIConnectionError):
            return AiUnavailable("no connection to the model")
        if isinstance(err, sdk.APIStatusError):
            status=getattr(err, "status_code", None)
            if status in UNAVAILABLE_STATUS:
                return AiUnavailable(f"model unavailable (HTTP {status})")
            return AiError(f"model call failed (HTTP {status})")
        return AiError(f"model call failed ({type(err).__name__})")
