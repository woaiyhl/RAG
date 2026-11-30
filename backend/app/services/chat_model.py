"""Keep token-limit parameter semantics consistent with the selected provider."""
from urllib.parse import urlsplit

from langchain_openai import ChatOpenAI


class CompatibleChatOpenAI(ChatOpenAI):
    def _get_request_payload(self, input_, *, stop=None, **kwargs):
        payload = super()._get_request_payload(input_, stop=stop, **kwargs)
        # LangChain rewrites max_tokens to OpenAI's max_completion_tokens. SiliconFlow
        # documents max_tokens for visible replies; the rewritten parameter can exhaust
        # a reasoning model's combined budget before it emits any answer content.
        host = urlsplit(self.openai_api_base or "").hostname
        if host in {"api.siliconflow.cn", "api-st.siliconflow.cn"}:
            if "max_completion_tokens" in payload:
                payload["max_tokens"] = payload.pop("max_completion_tokens")
        return payload
