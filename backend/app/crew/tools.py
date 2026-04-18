from crewai.tools import tool

try:
    from duckduckgo_search import DDGS

    HAS_DDGS = True
except ImportError:
    HAS_DDGS = False


@tool("Web Search")
def web_search(query: str) -> str:
    """Search the web for up-to-date information on a topic. Returns relevant search results with titles, URLs, and descriptions. Use this to find recent data, news, statistics, and factual information to support your arguments."""
    if not HAS_DDGS:
        return "Web search is not available (duckduckgo_search not installed)."

    try:
        results = []
        with DDGS() as ddgs:
            for r in ddgs.text(query, max_results=6):
                results.append(
                    f"Title: {r.get('title', '')}\n"
                    f"URL: {r.get('href', '')}\n"
                    f"Snippet: {r.get('body', '')}\n"
                )
        if results:
            return "\n---\n".join(results)
        return f"No results found for: {query}"
    except Exception as e:
        return f"Search error: {str(e)}"


@tool("News Search")
def news_search(query: str) -> str:
    """Search for recent news articles on a topic. Use this to find the latest news, current events, and timely information to support your debate arguments."""
    if not HAS_DDGS:
        return "News search is not available (duckduckgo_search not installed)."

    try:
        results = []
        with DDGS() as ddgs:
            for r in ddgs.news(query, max_results=5):
                results.append(
                    f"Title: {r.get('title', '')}\n"
                    f"Source: {r.get('source', '')}\n"
                    f"Date: {r.get('date', '')}\n"
                    f"Snippet: {r.get('body', '')}\n"
                )
        if results:
            return "\n---\n".join(results)
        return f"No news found for: {query}"
    except Exception as e:
        return f"Search error: {str(e)}"
