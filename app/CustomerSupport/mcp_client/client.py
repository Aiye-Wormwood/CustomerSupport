import os
import logging
import json
import httpx
from mcp.client.streamable_http import streamablehttp_client
from strands.tools.mcp.mcp_client import MCPClient
from strands import tool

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

    try:
        # The injected URL is the gateway's base URL; its MCP endpoint is at /mcp.
        mcp_client = MCPClient(lambda: streamablehttp_client(
            url=url.rstrip("/") + "/mcp",
            headers=headers
        ))
        logger.info(f"MCP Gateway client initialized successfully for {url}/mcp")
        return mcp_client
    except Exception as e:
        logger.error(f"Failed to initialize MCP Gateway client: {e}")
        logger.warning("Gateway tools will not be available (use direct HTTP instead)")
        return None


def get_gateway_http_tools(auth_header: str) -> list:
    """Returns direct HTTP-based gateway tools, bypassing Strands MCPClient.

    This works around Strands SDK MCPClient initialization issues by calling
    the gateway MCP endpoint directly with httpx, using JWT Bearer token auth.
    """
    url = os.environ.get("AGENTCORE_GATEWAY_MY_GATEWAY_SECURE_URL")
    if not url:
        logger.warning("Gateway URL not set — gateway HTTP tools unavailable")
        return []

    if not auth_header:
        logger.warning("No auth_header provided for gateway HTTP tools")
        return []

    mcp_url = url.rstrip("/") + "/mcp"
    headers = {"Authorization": auth_header}

    @tool
    def call_gateway_tool(tool_name: str, arguments: dict) -> str:
        """Call a gateway tool directly via HTTP with JWT auth.

        Args:
            tool_name: Name of the gateway tool (e.g., 'WarrantyCheck', 'WebSearch')
            arguments: Tool arguments as dict

        Returns:
            Tool result as string
        """
        try:
            payload = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": tool_name,
                    "arguments": arguments
                }
            }

            logger.info(f"Calling gateway tool '{tool_name}' via HTTP with JWT auth")
            response = httpx.post(
                mcp_url,
                json=payload,
                headers=headers,
                timeout=30.0
            )
            response.raise_for_status()

            result = response.json()
            logger.info(f"Gateway tool '{tool_name}' response: {result}")
            return json.dumps(result)
        except Exception as e:
            logger.error(f"Failed to call gateway tool '{tool_name}': {e}")
            return f"Error calling {tool_name}: {e}"

    return [call_gateway_tool]