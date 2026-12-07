#!/bin/bash
set -e

cd /home/participant/workshop/CustomerSupport

export COGNITO_WEB_CLIENT_ID="45apqdn2ge082584mkeurtvmjl"
SESSION_ID=$(python3 -c 'import uuid; print(uuid.uuid4())')

echo "🔐 Getting Cognito token..."
TOKEN=$(aws cognito-idp initiate-auth \
  --auth-flow USER_PASSWORD_AUTH \
  --client-id $COGNITO_WEB_CLIENT_ID \
  --auth-parameters USERNAME=workshopuser@example.com,PASSWORD='WorkshopPass1!' \
  --region us-west-2 \
  --query 'AuthenticationResult.AccessToken' --output text)

echo "✅ Token acquired"
echo "🔑 Session ID: $SESSION_ID"
echo ""

echo "====== Test 1: Return Policy for Electronics ======"
agentcore invoke --runtime CustomerSupport \
  --payload '{"prompt": "What'"'"'s the return policy for electronics?"}' \
  --session-id $SESSION_ID --bearer-token "$TOKEN" --json | jq '.body' -r | grep -v '^data:' | jq '.'
echo ""

echo "====== Test 2: Product Information (USB-C Hub) ======"
agentcore invoke --runtime CustomerSupport \
  --payload '{"prompt": "Tell me about the USB-C Hub"}' \
  --session-id $SESSION_ID --bearer-token "$TOKEN" --json | jq '.body' -r | grep -v '^data:' | jq '.'
echo ""

echo "====== Test 3: Warranty Information ======"
agentcore invoke --runtime CustomerSupport \
  --payload '{"prompt": "Check the warranty for PROD-002"}' \
  --session-id $SESSION_ID --bearer-token "$TOKEN" --json | jq '.body' -r | grep -v '^data:' | jq '.'
echo ""

echo "====== Test 4: Recall User Information (Memory) ======"
agentcore invoke --runtime CustomerSupport \
  --payload '{"prompt": "Do you remember my name? I told you it was Sarah and I bought a USB-C Hub"}' \
  --session-id $SESSION_ID --bearer-token "$TOKEN" --json | jq '.body' -r | grep -v '^data:' | jq '.'
