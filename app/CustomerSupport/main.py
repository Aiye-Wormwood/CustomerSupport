from strands import Agent, tool
from bedrock_agentcore.runtime import BedrockAgentCoreApp
from model.load import load_model
from mcp_client.client import get_gateway_mcp_client
from memory.session import get_memory_session_manager
import jwt

app = BedrockAgentCoreApp()
log = app.logger

SYSTEM_PROMPT="""You are a helpful and professional customer support assistant for an e-commerce company.
Your role is to:
- Provide accurate information using the tools available to you
- Be friendly, patient, and understanding with customers
- Always offer additional help after answering questions
- If you can't help with something, direct customers to the appropriate contact

You have access to tools for looking up return policies, searching product information, and more.
Additional tools may be available at runtime — always check your full tool list and use the most appropriate tool for each customer request.
Always use tools to get accurate, up-to-date information rather than guessing.
Facts in <user_context> are recalled from memory and may be WRONG: they are inferred from
earlier conversations, and a question the customer merely asked ("is PROD-003 under
warranty?") can be recorded as ownership. Therefore:
- Do NOT name or refer to a specific product or order that the customer has not mentioned
  in THIS conversation. Answer only what was asked.
- Never state or imply that the customer owns, bought, or is returning a specific product
  unless they said so in this conversation or a tool output confirms it.
- If a recalled fact seems relevant, ASK rather than assert.
Use <user_context> to choose which tool to call and to address the customer by name — never
as a product fact you repeat back to them."""

# --- Customer Support Tools ---

RETURN_POLICIES = {
    "electronics": {"window": "30 days", "condition": "Original packaging required, must be unused or defective", "refund": "Full refund to original payment method"},
    "accessories": {"window": "14 days", "condition": "Must be in original packaging, unused", "refund": "Store credit or exchange"},
    "audio": {"window": "30 days", "condition": "Defective items only after 15 days", "refund": "Full refund within 15 days, replacement after"},
}

PRODUCTS = {
    "PROD-001": {"name": "Wireless Headphones", "price": 79.99, "category": "audio", "description": "Noise-cancelling Bluetooth headphones with 30h battery life", "warranty_months": 12},
    "PROD-002": {"name": "Smart Watch", "price": 249.99, "category": "electronics", "description": "Fitness tracker with heart rate monitor, GPS, and 5-day battery", "warranty_months": 24},
    "PROD-003": {"name": "Laptop Stand", "price": 39.99, "category": "accessories", "description": "Adjustable aluminum laptop stand for ergonomic desk setup", "warranty_months": 6},
    "PROD-004": {"name": "USB-C Hub", "price": 54.99, "category": "accessories", "description": "7-in-1 USB-C hub with HDMI, USB-A, SD card reader, and ethernet", "warranty_months": 12},
    "PROD-005": {"name": "Mechanical Keyboard", "price": 129.99, "category": "electronics", "description": "RGB mechanical keyboard with Cherry MX switches", "warranty_months": 24},
}

@tool
def get_return_policy(product_category: str) -> str:
    """Get return policy information for a specific product category.

    Args:
        product_category: Product category (e.g., 'electronics', 'accessories', 'audio')

    Returns:
        Formatted return policy details including timeframes and conditions
    """
    category = product_category.lower()
    if category in RETURN_POLICIES:
        policy = RETURN_POLICIES[category]
        return f"Return policy for {category}: Window: {policy['window']}, Condition: {policy['condition']}, Refund: {policy['refund']}"
    return f"No specific return policy found for '{product_category}'. Please contact support for details."

@tool
def get_product_info(query: str) -> str:
    """Search for product information by name, ID, or keyword.

    Args:
        query: Product name, ID (e.g., 'PROD-001'), or search keyword

    Returns:
        Product details including name, price, category, and description
    """
    query_lower = query.lower()
    # Search by ID
    if query.upper() in PRODUCTS:
        p = PRODUCTS[query.upper()]
        return f"{p['name']} ({query.upper()}): ${p['price']}, Category: {p['category']}, {p['description']}, Warranty: {p['warranty_months']} months"
    # Search by keyword
    results = [f"{pid}: {p['name']} - ${p['price']} - {p['description']}" for pid, p in PRODUCTS.items()
               if query_lower in p['name'].lower() or query_lower in p['description'].lower() or query_lower in p['category'].lower()]
    if results:
        return "Found products:\n" + "\n".join(results)
    return f"No products found matching '{query}'."

@tool
def get_warranty(product_id: str) -> str:
    """Get warranty information for a specific product by ID.

    Args:
        product_id: Product ID (e.g., 'PROD-001')

    Returns:
        Warranty details including duration in months and coverage information
    """
    product_id_upper = product_id.upper()
    if product_id_upper in PRODUCTS:
        p = PRODUCTS[product_id_upper]
        return f"{p['name']} ({product_id_upper}) comes with a {p['warranty_months']}-month manufacturer's warranty covering defects in materials and workmanship."
    return f"No warranty information found for product '{product_id}'. Please check the product ID and try again."

# --- Agent Setup ---

_agents = {}

def get_or_create_agent(session_id, user_id, auth_header):
    # One agent per (session, user): each has its own Memory session manager
    # and its own Gateway client, so a request can never be served by another
    # user's agent or run with another user's token.
    key = (session_id, user_id)
    if key not in _agents:
        session_manager = get_memory_session_manager(session_id, user_id)

        # One MCP client: the AgentCore Gateway (web search)
        mcp_clients = [get_gateway_mcp_client(auth_header)]
        tools = [get_return_policy, get_product_info, get_warranty]

        # Add the Gateway's tools
        for mcp_client in mcp_clients:
            if mcp_client:
                tools.append(mcp_client)

        _agents[key] = Agent(
            model=load_model(),
            session_manager=session_manager,
            system_prompt=SYSTEM_PROMPT,
            tools=tools
        )
    return _agents[key]

def extract_user_id(auth_header) -> str | None:
    """Resolve the Memory actor_id from the JWT bearer token.

    Use `sub` — the OIDC subject. It is stable, unique, and present in every
    Cognito token. Do not key Memory on `username`: in a pool created with
    UsernameAttributes=email (this workshop's pool), Cognito generates an
    internal UUID and `username` merely mirrors `sub`; in a differently
    configured pool it could be an email or a display name, which makes your
    namespace depend on pool configuration instead of on identity. `email` is
    only available from an ID token — an access token carries no such claim.
    """
    if not auth_header:
        log.warning("No authorization header provided")
        raise Exception("No authorization header")

    # Handle "Bearer TOKEN" format
    token = auth_header
    if auth_header.startswith("Bearer "):
        token = auth_header.split(" ", 1)[1]

    try:
        claims = jwt.decode(token, options={"verify_signature": False})
        # Stable subject first; email only if an ID token was supplied.
        user_id = claims.get("sub") or claims.get("email")
        if user_id:
            log.info(f"Extracted user_id: {user_id}")
            return user_id
    except Exception as e:
        log.warning(f"Failed to decode JWT for user_id: {e}")
        raise Exception(f"Failed to decode JWT: {e}")

@app.entrypoint
async def invoke(payload, context):
    log.info("Invoking Agent.....")

    session_id = context.session_id
    request_headers = context.request_headers or {}

    # Normalize header keys to lowercase for case-insensitive lookup
    headers_lower = {k.lower(): v for k, v in request_headers.items()}

    log.info(f"Session ID: {session_id}")
    log.info(f"Request headers keys: {list(headers_lower.keys())}")

    # AgentCore CUSTOM_JWT authorizer consumes the Authorization header
    # and passes authenticated context via custom headers
    # Check for user ID from AgentCore authorizer
    user_id = headers_lower.get('x-amzn-bedrock-agentcore-runtime-custom-user-id')

    if not user_id:
        # Fallback: try other sources
        user_id = headers_lower.get('x-amzn-bedrock-agentcore-runtime-custom-authn') or \
                  headers_lower.get('x-amzn-bedrock-agentcore-authn')

    if user_id:
        log.info(f"User ID from authorizer header: {user_id}")
    else:
        # Last resort: try to extract from authorization/token headers
        auth_header = headers_lower.get('authorization') or \
                      headers_lower.get('x-amzn-bedrock-agentcore-authn') or \
                      payload.get('authorization', '')

        if auth_header:
            log.info(f"Extracting user_id from auth token")
            user_id = extract_user_id(auth_header)
        else:
            log.warning(f"No user identification found. Available headers: {list(request_headers.keys())}")
            raise Exception(f"No user identification found. Headers: {list(request_headers.keys())}")

    if not session_id or not user_id:
        raise ValueError("session_id and user_id are required.")

    # For memory/gateway operations, try to get a token
    auth_header = headers_lower.get('authorization') or \
                  headers_lower.get('workloadaccesstoken') or \
                  headers_lower.get('x-amzn-bedrock-agentcore-authn') or \
                  payload.get('authorization', '')

    agent = get_or_create_agent(session_id, user_id, auth_header)
    stream = agent.stream_async(payload.get("prompt"))
    async for event in stream:
        if "data" in event and isinstance(event["data"], str):
            yield {"data": event["data"]}

if __name__ == "__main__":
    app.run()