#!/usr/bin/env bash
# Deploy the latest pushed code to the server: runs /opt/testarealm/deploy.sh
# on it through SSM (no SSH), and prints what it said.
#
#   scripts/redeploy.sh dev
#
# Push your commits first: the server builds from GitHub, not from your copy.
# Needs AWS credentials for the environment's account.
set -euo pipefail

env="${1:?usage: $0 dev|prod}"
tf() { TF_WORKSPACE="$env" terraform -chdir="$(dirname "$0")/../terraform" "$@"; }

instance="$(tf output -raw instance_id)"
region="$(tf output -raw aws_region)"

command_id="$(aws ssm send-command --region "$region" \
  --instance-ids "$instance" \
  --document-name AWS-RunShellScript \
  --comment "testarealm deploy" \
  --parameters 'commands=["/opt/testarealm/deploy.sh"],executionTimeout=["900"]' \
  --query Command.CommandId --output text)"

echo "Deploying on $instance (SSM command $command_id); this takes a few minutes..."
status=Pending
while [[ "$status" =~ ^(Pending|InProgress|Delayed)$ ]]; do
  sleep 10
  status="$(aws ssm get-command-invocation --region "$region" --command-id "$command_id" \
    --instance-id "$instance" --query Status --output text 2>/dev/null || echo Pending)"
done

aws ssm get-command-invocation --region "$region" --command-id "$command_id" --instance-id "$instance" \
  --query '[StandardOutputContent, StandardErrorContent]' --output text
echo "Result: $status"
[ "$status" = Success ]
