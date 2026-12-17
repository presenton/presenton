from datetime import datetime
from typing import Any, Optional

from llmai.shared import JSONSchemaResponse, SystemMessage, UserMessage

from utils.llm_utils import DisconnectChecker, generate_structured_with_schema_retries

SEARCH_QUERY_GENERATION_PROMPT = """
Generate a concise web search query that finds useful factual context for a presentation.

# Steps
1. Analyze CONTENT and INSTRUCTIONS to identify the presentation topic and information needs.
2. Consider today's date when the request needs current or time-sensitive information.
3. Return one search-engine-style query that would add useful factual context.

# Rules
- Keep the query focused and at most 12 words.
- Preserve important names, places, dates, products, and technical terms.
- Include terms such as "latest", the relevant year, statistics, trends, or examples when
  they would improve the presentation.
- Do not answer the user's request.
- Do not include explanations, quotation marks, search operators, or multiple queries.
""".strip()

SEARCH_QUERY_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "query": {
            "type": "string",
            "minLength": 1,
            "maxLength": 200,
        },
    },
    "required": ["query"],
    "additionalProperties": False,
}


# Used only when the selected web search provider is Keenable, which accepts an
# optional `objective` next to the query. Every other provider keeps the
# query-only prompt and schema above.
OBJECTIVE_PROMPT_ADDITION = """
# Objective
- Also return an optional `objective`: two or three plain sentences on the facts,
  figures or names a useful page would state, what kinds of sources count, and what
  the presentation still needs to know.
- Use only public, task-relevant context. Never include personal, confidential or
  sensitive details, and never copy the user's text. If the search cannot be
  described without them, omit `objective`.
- At most 1,000 characters.
""".strip()

SEARCH_QUERY_WITH_OBJECTIVE_RESPONSE_SCHEMA = {
    **SEARCH_QUERY_RESPONSE_SCHEMA,
    "properties": {
        **SEARCH_QUERY_RESPONSE_SCHEMA["properties"],
        "objective": {"type": "string", "maxLength": 1000},
    },
}


async def generate_web_search_query(
    client: Any,
    model: str,
    content: str,
    instructions: Optional[str] = None,
    disconnect_checker: Optional[DisconnectChecker] = None,
) -> Optional[str]:
    query, _ = await _generate_web_search_request(
        client, model, content, instructions, disconnect_checker, with_objective=False
    )
    return query


async def generate_web_search_query_with_objective(
    client: Any,
    model: str,
    content: str,
    instructions: Optional[str] = None,
    disconnect_checker: Optional[DisconnectChecker] = None,
) -> tuple[Optional[str], Optional[str]]:
    """Like generate_web_search_query, but also returns an optional objective."""
    return await _generate_web_search_request(
        client, model, content, instructions, disconnect_checker, with_objective=True
    )


async def _generate_web_search_request(
    client: Any,
    model: str,
    content: str,
    instructions: Optional[str],
    disconnect_checker: Optional[DisconnectChecker],
    with_objective: bool,
) -> tuple[Optional[str], Optional[str]]:
    schema = (
        SEARCH_QUERY_WITH_OBJECTIVE_RESPONSE_SCHEMA
        if with_objective
        else SEARCH_QUERY_RESPONSE_SCHEMA
    )
    system_prompt = (
        f"{SEARCH_QUERY_GENERATION_PROMPT}\n\n{OBJECTIVE_PROMPT_ADDITION}"
        if with_objective
        else SEARCH_QUERY_GENERATION_PROMPT
    )
    response_format = JSONSchemaResponse(
        name="web_search_query",
        json_schema=schema,
        strict=False,
    )
    response = await generate_structured_with_schema_retries(
        client,
        model,
        messages=[
            SystemMessage(content=system_prompt),
            UserMessage(
                content=(
                    f"TODAY'S DATE: {datetime.now().strftime('%Y-%m-%d')}\n\n"
                    f"CONTENT: {content}\n\n"
                    f"INSTRUCTIONS: {instructions or ''}"
                )
            ),
        ],
        response_format=response_format,
        json_schema=schema,
        strict=False,
        validate_schema=True,
        disconnect_checker=disconnect_checker,
    )
    query = response.get("query")
    if not isinstance(query, str):
        return None, None
    normalized_query = " ".join(query.split())[:200] or None
    objective = response.get("objective") if with_objective else None
    if isinstance(objective, str):
        objective = " ".join(objective.split())[:1000] or None
    else:
        objective = None
    return normalized_query, objective
