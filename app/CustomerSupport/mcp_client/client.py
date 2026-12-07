import os
import logging
from mcp.client.streamable_http import streamablehttp_client
from strands.tools.mcp.mcp_client import MCPClient

logger = logging.getLogger(__name__)

def get_gateway_mcp_client(auth_header: str) -> MCPClient | None:
    """Returns an MCP Client for AgentCore Gateway, if configured"""
    url = os.environ.get("AGENTCORE_GATEWAY_MY_GATEWAY_SECURE_URL")
    if not url:
        logger.warning("Gateway URL not set — gateway tools unavailable")
        return None

    # Build headers - only include Authorization if we have a token
    headers = {}
    if auth_header:
        headers["Authorization"] = auth_header
        logger.info("Using provided auth_header for gateway")
    else:
        logger.warning("No auth_header provided for gateway — gateway may not authenticate requests")

    # The injected URL is the gateway's base URL; its MCP endpoint is at /mcp.
    return MCPClient(lambda: streamablehttp_client(
        url=url.rstrip("/") + "/mcp",
        headers=headers
    ))