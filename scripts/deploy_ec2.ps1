# =============================================================
# EC2 Deployment Script for India Geo SaaS Platform (Windows)
# =============================================================
# Prerequisites:
#   - AWS CLI v2 installed (restart terminal after install)
#   - Run: aws configure (with your IAM credentials)
# =============================================================

$ErrorActionPreference = "Stop"

# --- Configuration ---
$APP_NAME = "india-geo-saas"
$REGION = "us-east-1"
$INSTANCE_TYPE = "t3.medium"
$KEY_PAIR_NAME = "india-geo-saas-key"
$AMI_ID = "ami-0c02fb55956c7d316"  # Amazon Linux 2023 (us-east-1)
$SECURITY_GROUP_NAME = "$APP_NAME-sg"
$IAM_ROLE_NAME = "$APP_NAME-ec2-role"
$INSTANCE_PROFILE_NAME = "$APP_NAME-instance-profile"

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "  India Geo SaaS - EC2 Deployment" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

# --- Step 1: Create IAM Role ---
Write-Host "`n[1/6] Creating IAM Role for EC2..." -ForegroundColor Yellow

$trustPolicy = @'
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": { "Service": "ec2.amazonaws.com" },
      "Action": "sts:AssumeRole"
    }
  ]
}
'@

$trustPolicy | Out-File -FilePath "$env:TEMP\ec2-trust-policy.json" -Encoding utf8

try {
    aws iam create-role `
        --role-name $IAM_ROLE_NAME `
        --assume-role-policy-document "file://$env:TEMP\ec2-trust-policy.json" `
        --description "IAM role for India Geo SaaS EC2 instance" `
        --region $REGION
    Write-Host "  Role created" -ForegroundColor Green
} catch {
    Write-Host "  Role already exists, continuing..." -ForegroundColor Gray
}

# Attach Bedrock + Secrets Manager + CloudWatch permissions
$bedrockPolicy = @'
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "bedrock:InvokeModel",
        "bedrock:InvokeModelWithResponseStream",
        "bedrock:ListFoundationModels"
      ],
      "Resource": "*"
    },
    {
      "Effect": "Allow",
      "Action": [
        "secretsmanager:GetSecretValue",
        "secretsmanager:DescribeSecret"
      ],
      "Resource": "arn:aws:secretsmanager:*:*:secret:india-geo-saas/*"
    },
    {
      "Effect": "Allow",
      "Action": [
        "logs:CreateLogGroup",
        "logs:CreateLogStream",
        "logs:PutLogEvents"
      ],
      "Resource": "*"
    }
  ]
}
'@

$bedrockPolicy | Out-File -FilePath "$env:TEMP\bedrock-policy.json" -Encoding utf8

aws iam put-role-policy `
    --role-name $IAM_ROLE_NAME `
    --policy-name "$APP_NAME-permissions" `
    --policy-document "file://$env:TEMP\bedrock-policy.json"

# Create instance profile
try {
    aws iam create-instance-profile --instance-profile-name $INSTANCE_PROFILE_NAME
} catch { Write-Host "  Instance profile already exists" -ForegroundColor Gray }

try {
    aws iam add-role-to-instance-profile `
        --instance-profile-name $INSTANCE_PROFILE_NAME `
        --role-name $IAM_ROLE_NAME
} catch { Write-Host "  Role already attached" -ForegroundColor Gray }

Write-Host "  Done: IAM Role configured" -ForegroundColor Green

# --- Step 2: Create Key Pair ---
Write-Host "`n[2/6] Creating EC2 Key Pair..." -ForegroundColor Yellow

try {
    $keyMaterial = aws ec2 create-key-pair `
        --key-name $KEY_PAIR_NAME `
        --query 'KeyMaterial' `
        --output text `
        --region $REGION
    $keyMaterial | Out-File -FilePath "$KEY_PAIR_NAME.pem" -Encoding ascii
    Write-Host "  Key pair saved to $KEY_PAIR_NAME.pem" -ForegroundColor Green
    Write-Host "  IMPORTANT: Keep this file safe! You need it to SSH into your instance." -ForegroundColor Red
} catch {
    Write-Host "  Key pair already exists, continuing..." -ForegroundColor Gray
}

# --- Step 3: Create Security Group ---
Write-Host "`n[3/6] Creating Security Group..." -ForegroundColor Yellow

$VPC_ID = aws ec2 describe-vpcs --filters "Name=isDefault,Values=true" --query 'Vpcs[0].VpcId' --output text --region $REGION

try {
    $SG_ID = aws ec2 create-security-group `
        --group-name $SECURITY_GROUP_NAME `
        --description "Security group for India Geo SaaS Platform" `
        --vpc-id $VPC_ID `
        --query 'GroupId' `
        --output text `
        --region $REGION
} catch {
    $SG_ID = aws ec2 describe-security-groups `
        --filters "Name=group-name,Values=$SECURITY_GROUP_NAME" `
        --query 'SecurityGroups[0].GroupId' `
        --output text `
        --region $REGION
    Write-Host "  Security group already exists: $SG_ID" -ForegroundColor Gray
}

# Add inbound rules (SSH, HTTP, HTTPS, App port)
$ports = @(22, 80, 443, 8000)
foreach ($port in $ports) {
    try {
        aws ec2 authorize-security-group-ingress --group-id $SG_ID --protocol tcp --port $port --cidr "0.0.0.0/0" --region $REGION 2>$null
    } catch { }
}
Write-Host "  Security Group: $SG_ID" -ForegroundColor Green

# --- Step 4: User Data Script ---
Write-Host "`n[4/6] Preparing startup script..." -ForegroundColor Yellow

$userData = @'
#!/bin/bash
set -e
yum update -y
yum install -y docker git
systemctl start docker
systemctl enable docker
usermod -aG docker ec2-user

# Install Docker Compose
curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
chmod +x /usr/local/bin/docker-compose

# Deploy application
cd /home/ec2-user
git clone https://github.com/YOUR_USERNAME/india-geo-saas.git app || true
cd app
docker build -t india-geo-saas -f Dockerfile .
docker run -d --name india-geo-saas --restart unless-stopped -p 80:8000 -p 8000:8000 --env-file .env india-geo-saas
echo "Deployment complete!" > /home/ec2-user/deploy-status.txt
'@

# Encode user data as base64
$userDataBase64 = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($userData))
$userDataBase64 | Out-File -FilePath "$env:TEMP\user-data-b64.txt" -Encoding ascii

Write-Host "  Done" -ForegroundColor Green

# --- Step 5: Wait for IAM propagation ---
Write-Host "`n[5/6] Waiting for IAM to propagate (10s)..." -ForegroundColor Yellow
Start-Sleep -Seconds 10

# --- Step 6: Launch EC2 Instance ---
Write-Host "`n[6/6] Launching EC2 Instance..." -ForegroundColor Yellow

$INSTANCE_ID = aws ec2 run-instances `
    --image-id $AMI_ID `
    --instance-type $INSTANCE_TYPE `
    --key-name $KEY_PAIR_NAME `
    --security-group-ids $SG_ID `
    --iam-instance-profile "Name=$INSTANCE_PROFILE_NAME" `
    --user-data $userDataBase64 `
    --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=$APP_NAME},{Key=Environment,Value=production}]" `
    --query 'Instances[0].InstanceId' `
    --output text `
    --region $REGION

Write-Host "  Instance launched: $INSTANCE_ID" -ForegroundColor Green

# Wait for running state
Write-Host "  Waiting for instance to start..." -ForegroundColor Gray
aws ec2 wait instance-running --instance-ids $INSTANCE_ID --region $REGION

# Get public IP
$PUBLIC_IP = aws ec2 describe-instances `
    --instance-ids $INSTANCE_ID `
    --query 'Reservations[0].Instances[0].PublicIpAddress' `
    --output text `
    --region $REGION

Write-Host ""
Write-Host "==========================================" -ForegroundColor Green
Write-Host "  DEPLOYMENT COMPLETE!" -ForegroundColor Green
Write-Host "==========================================" -ForegroundColor Green
Write-Host ""
Write-Host "  Instance ID:  $INSTANCE_ID"
Write-Host "  Public IP:    $PUBLIC_IP"
Write-Host "  App URL:      http://${PUBLIC_IP}:8000"
Write-Host "  API Docs:     http://${PUBLIC_IP}:8000/docs"
Write-Host ""
Write-Host "  SSH Access:" -ForegroundColor Cyan
Write-Host "    ssh -i $KEY_PAIR_NAME.pem ec2-user@$PUBLIC_IP"
Write-Host ""
Write-Host "  NOTE: App takes 2-3 min to fully start (Docker build)" -ForegroundColor Yellow
Write-Host "==========================================" -ForegroundColor Green
