#!/bin/bash
# =============================================================
# EC2 Deployment Script for India Geo SaaS Platform
# =============================================================
# Prerequisites:
#   - AWS CLI installed and configured (aws configure)
#   - Proper IAM permissions to create roles, security groups, and EC2 instances
# =============================================================

set -e

# --- Configuration ---
APP_NAME="india-geo-saas"
REGION="us-east-1"
INSTANCE_TYPE="t3.medium"
KEY_PAIR_NAME="india-geo-saas-key"
AMI_ID="ami-0c02fb55956c7d316"  # Amazon Linux 2023 (us-east-1) - update if needed
SECURITY_GROUP_NAME="${APP_NAME}-sg"
IAM_ROLE_NAME="${APP_NAME}-ec2-role"
INSTANCE_PROFILE_NAME="${APP_NAME}-instance-profile"

echo "=========================================="
echo "  India Geo SaaS - EC2 Deployment"
echo "=========================================="

# --- Step 1: Create IAM Role for EC2 ---
echo ""
echo "[1/6] Creating IAM Role for EC2..."

# Trust policy allowing EC2 to assume the role
cat > /tmp/ec2-trust-policy.json << 'EOF'
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Service": "ec2.amazonaws.com"
      },
      "Action": "sts:AssumeRole"
    }
  ]
}
EOF

# Create the role (ignore error if already exists)
aws iam create-role \
  --role-name "$IAM_ROLE_NAME" \
  --assume-role-policy-document file:///tmp/ec2-trust-policy.json \
  --description "IAM role for India Geo SaaS EC2 instance" \
  --region "$REGION" 2>/dev/null || echo "  Role already exists, continuing..."

# Attach policies for Bedrock access
echo "  Attaching Bedrock policy..."
cat > /tmp/bedrock-policy.json << 'EOF'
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
EOF

aws iam put-role-policy \
  --role-name "$IAM_ROLE_NAME" \
  --policy-name "${APP_NAME}-permissions" \
  --policy-document file:///tmp/bedrock-policy.json

# Create instance profile and attach role
echo "  Creating instance profile..."
aws iam create-instance-profile \
  --instance-profile-name "$INSTANCE_PROFILE_NAME" 2>/dev/null || echo "  Instance profile already exists..."

aws iam add-role-to-instance-profile \
  --instance-profile-name "$INSTANCE_PROFILE_NAME" \
  --role-name "$IAM_ROLE_NAME" 2>/dev/null || echo "  Role already attached..."

echo "  ✓ IAM Role configured"

# --- Step 2: Create Key Pair ---
echo ""
echo "[2/6] Creating EC2 Key Pair..."

aws ec2 create-key-pair \
  --key-name "$KEY_PAIR_NAME" \
  --query 'KeyMaterial' \
  --output text \
  --region "$REGION" > "${KEY_PAIR_NAME}.pem" 2>/dev/null && {
    chmod 400 "${KEY_PAIR_NAME}.pem"
    echo "  ✓ Key pair saved to ${KEY_PAIR_NAME}.pem"
} || echo "  Key pair already exists, continuing..."

# --- Step 3: Create Security Group ---
echo ""
echo "[3/6] Creating Security Group..."

VPC_ID=$(aws ec2 describe-vpcs --filters "Name=isDefault,Values=true" --query 'Vpcs[0].VpcId' --output text --region "$REGION")

SG_ID=$(aws ec2 create-security-group \
  --group-name "$SECURITY_GROUP_NAME" \
  --description "Security group for India Geo SaaS Platform" \
  --vpc-id "$VPC_ID" \
  --query 'GroupId' \
  --output text \
  --region "$REGION" 2>/dev/null) || {
    SG_ID=$(aws ec2 describe-security-groups \
      --filters "Name=group-name,Values=$SECURITY_GROUP_NAME" \
      --query 'SecurityGroups[0].GroupId' \
      --output text \
      --region "$REGION")
    echo "  Security group already exists: $SG_ID"
}

# Allow SSH (port 22), HTTP (port 80), HTTPS (port 443), App (port 8000)
echo "  Adding inbound rules..."
aws ec2 authorize-security-group-ingress --group-id "$SG_ID" --protocol tcp --port 22 --cidr 0.0.0.0/0 --region "$REGION" 2>/dev/null || true
aws ec2 authorize-security-group-ingress --group-id "$SG_ID" --protocol tcp --port 80 --cidr 0.0.0.0/0 --region "$REGION" 2>/dev/null || true
aws ec2 authorize-security-group-ingress --group-id "$SG_ID" --protocol tcp --port 443 --cidr 0.0.0.0/0 --region "$REGION" 2>/dev/null || true
aws ec2 authorize-security-group-ingress --group-id "$SG_ID" --protocol tcp --port 8000 --cidr 0.0.0.0/0 --region "$REGION" 2>/dev/null || true

echo "  ✓ Security Group: $SG_ID"

# --- Step 4: Create User Data script (runs on instance boot) ---
echo ""
echo "[4/6] Preparing User Data (startup script)..."

cat > /tmp/user-data.sh << 'USERDATA'
#!/bin/bash
set -e

# Update system
yum update -y
yum install -y docker git

# Start Docker
systemctl start docker
systemctl enable docker
usermod -aG docker ec2-user

# Install Docker Compose
curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
chmod +x /usr/local/bin/docker-compose

# Clone and deploy the application
cd /home/ec2-user
git clone https://github.com/YOUR_USERNAME/india-geo-saas.git app || true
cd app

# Build and run with Docker
docker build -t india-geo-saas -f Dockerfile .
docker run -d \
  --name india-geo-saas \
  --restart unless-stopped \
  -p 80:8000 \
  -p 8000:8000 \
  --env-file .env \
  india-geo-saas

echo "Deployment complete!" > /home/ec2-user/deploy-status.txt
USERDATA

echo "  ✓ User data script prepared"

# --- Step 5: Wait for instance profile to propagate ---
echo ""
echo "[5/6] Waiting for IAM instance profile to propagate (10s)..."
sleep 10

# --- Step 6: Launch EC2 Instance ---
echo ""
echo "[6/6] Launching EC2 Instance..."

INSTANCE_ID=$(aws ec2 run-instances \
  --image-id "$AMI_ID" \
  --instance-type "$INSTANCE_TYPE" \
  --key-name "$KEY_PAIR_NAME" \
  --security-group-ids "$SG_ID" \
  --iam-instance-profile Name="$INSTANCE_PROFILE_NAME" \
  --user-data file:///tmp/user-data.sh \
  --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=${APP_NAME}},{Key=Environment,Value=production}]" \
  --query 'Instances[0].InstanceId' \
  --output text \
  --region "$REGION")

echo "  ✓ Instance launched: $INSTANCE_ID"

# Wait for instance to be running
echo "  Waiting for instance to start..."
aws ec2 wait instance-running --instance-ids "$INSTANCE_ID" --region "$REGION"

# Get public IP
PUBLIC_IP=$(aws ec2 describe-instances \
  --instance-ids "$INSTANCE_ID" \
  --query 'Reservations[0].Instances[0].PublicIpAddress' \
  --output text \
  --region "$REGION")

echo ""
echo "=========================================="
echo "  ✓ DEPLOYMENT COMPLETE!"
echo "=========================================="
echo ""
echo "  Instance ID:  $INSTANCE_ID"
echo "  Public IP:    $PUBLIC_IP"
echo "  App URL:      http://$PUBLIC_IP:8000"
echo "  API Docs:     http://$PUBLIC_IP:8000/docs"
echo ""
echo "  SSH Access:"
echo "    ssh -i ${KEY_PAIR_NAME}.pem ec2-user@$PUBLIC_IP"
echo ""
echo "  NOTE: The app may take 2-3 minutes to fully start"
echo "        (Docker needs to pull images and build)"
echo "=========================================="
