from enum import Enum


class WebSearchProvider(Enum):
    AUTO = "auto"
    NATIVE = "native"
    SEARXNG = "searxng"
    TAVILY = "tavily"
    EXA = "exa"
    BRAVE = "brave"
    KEENABLE = "keenable"
    SERPER = "serper"
    FIRECRAWL = "firecrawl"
    WEBROUTER = "webrouter"
    TINYFISH = "tinyfish"
    SEARCHAPI = "searchapi"
