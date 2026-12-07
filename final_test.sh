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

echo "✅ Authentication successful"
echo ""

test_count=0
pass_count=0

run_test() {
  local test_name=$1
  local prompt=$2
  
  test_count=$((test_count + 1))
  echo "====== Test $test_count: $test_name ======"
  
  response=$(agentcore invoke --runtime CustomerSupport \
    --payload "{\"prompt\": \"$prompt\"}" \
    --session-id $SESSION_ID --bearer-token "$TOKEN" --json 2>&1)
  
  error=$(echo "$response" | jq -r '.body' | grep -o '"error"[^}]*' || echo "")
  
  if [[ -z "$error" ]]; then
    echo "✅ PASS: Got response"
    pass_count=$((pass_count + 1))
    echo "$response" | jq '.body' -r | head -100
  else
    echo "❌ FAIL: $error"
    echo "$response" | jq '.'
  fi
  echo ""
}

run_test "Return Policy for Electronics" "What'"'"'s the return policy for electronics?"
run_test "Product Information" "Tell me about the USB-C Hub (PROD-004)"
run_test "Warranty Information" "Check the warranty for PROD-002"
run_test "Recall Information" "Do you remember what I said about my purchase?"

echo "====== Test Summary ======"
echo "Total: $test_count, Passed: $pass_count, Failed: $((test_count - pass_count))"
if [ $pass_count -eq $test_count ]; then
  echo "🎉 All tests passed!"
  exit 0
else
  echo "⚠️  Some tests failed"
  exit 1
fi
