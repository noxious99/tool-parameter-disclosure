"""Two DeepSeek legs added to Study 4 after its three legs were collected.

flagship_study.py and flagship_providers.py are hashed by the design digest that
the collected legs recorded, and docs/STUDY_4_PROTOCOL.md by their approvals, so
none of the three is edited. This module adds the legs from outside: a DeepSeek
adapter, the two models, their list prices, and a design digest that also covers
this file. The schedule, prompts, fields, scoring and analysis are Study 4's,
unchanged. Run it in place of flagship_study.py, with the same options:

    python code/flagship_extra.py --mock --leg deepseek-v4-pro
    python code/flagship_extra.py --compat --leg deepseek-v4-pro
    python code/flagship_extra.py --check-live --leg deepseek-v4-pro --approval <file>
    python code/flagship_extra.py --live --leg deepseek-v4-pro --approval <file>

Importing it leaves the design digest of every original leg as it was. The
added legs are stated in docs/STUDY_4_ADDENDUM_DEEPSEEK.md and are reported
apart from the three legs of the original scope, never pooled with them.
"""
import _root  # noqa: F401  -- chdir to the repo root; must come first
import os
from pathlib import Path

import extension_harness
import flagship_providers
import flagship_study as f4
import providers
import schema_types_run as host

# The two models the study's DeepSeek key lists (GET /models, 2026-10-06): the
# provider's flagship and its standard model.
ADDED = [{"provider": "deepseek", "model": "deepseek-v4-pro"},
         {"provider": "deepseek", "model": "deepseek-flash"}]
ADDED_LEGS = [model["model"] for model in ADDED]
# List prices per million tokens (input on a cache miss, output), read from
# api-docs.deepseek.com/quick_start/pricing on PRICES_VERIFIED_ON. These are the
# peak-hour prices; off-peak is half, so the ledger overstates an off-peak call.
PRICES_VERIFIED_ON = "2026-10-06"
PRICES_USD_PER_MILLION = {"deepseek-v4-pro": (1.32, 3.96), "deepseek-flash": (0.30, 1.20)}
ADDENDUM_PATH = Path("docs/STUDY_4_ADDENDUM_DEEPSEEK.md")


# --- DeepSeek (OpenAI-compatible Chat Completions) ---------------------------
def _step(chat):
    from openai import OpenAI
    chat.client = chat.client or OpenAI(
        api_key=os.environ["DEEPSEEK_API_KEY"],
        base_url=os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"))
    tool = chat.spec["tool"]
    # Provider defaults, as on the other legs: no temperature and no thinking switch.
    response = chat.client.chat.completions.create(
        model=chat.model, max_tokens=chat.max_tokens,
        messages=[{"role": "system", "content": chat.spec["system"]},
                  {"role": "user", "content": chat.spec["user"]}] + chat.items,
        tools=[{"type": "function", "function": {
            "name": tool["name"], "description": tool["description"], "parameters": tool["parameters"]}}],
        tool_choice="auto")
    message = response.choices[0].message
    calls = [(call.function.name, call.function.arguments, call.id) for call in message.tool_calls or []]
    # completion_tokens includes the model's reasoning tokens.
    usage = (response.usage.prompt_tokens, response.usage.completion_tokens)
    return flagship_providers._reply(message.content or "", calls, providers._dump(response), usage,
                                     message.model_dump(exclude_none=True))


def _result(chat, reply, content, is_error):
    # The provider requires the assistant turn back whole, reasoning_content included,
    # and an answer to every call in it. A turn with several calls gets the same answer
    # for each; the harness scores the first call, as on every other leg.
    chat.items.append(reply["_native"])
    chat.items += [{"role": "tool", "tool_call_id": call["id"], "content": content}
                   for call in reply["_native"].get("tool_calls") or []]


# --- Registration ------------------------------------------------------------
_base_digest = f4.design_digest


def design_digest(leg):
    """The original digest for an original leg; for an added leg, that digest and this file's."""
    if leg not in ADDED_LEGS:
        return _base_digest(leg)
    return extension_harness.digest({"base": _base_digest(leg),
                                     "extension": host.sha256_of(Path("code") / "flagship_extra.py")})


def register():
    """Make the added legs known to the Study 4 harness. Safe to call twice."""
    flagship_providers._STEP["deepseek"], flagship_providers._RESULT["deepseek"] = _step, _result
    for model in ADDED:
        if model["model"] not in f4.LEGS:
            f4.MODELS.append(model)
            f4.LEGS.append(model["model"])
    f4.PRICES_USD_PER_MILLION.update(PRICES_USD_PER_MILLION)
    f4.design_digest = design_digest


register()


if __name__ == "__main__":
    from grade import load_dotenv
    load_dotenv()
    f4.main()
