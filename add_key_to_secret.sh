#!/bin/bash

# Script to add service account key to existing app_secret
# This script adds your service account key to the existing Secret Manager secret

set -e

PROJECT_ID="113875395623"
SECRET_NAME="app_secret"

echo "🔐 Adding service account key to existing secret: $SECRET_NAME"
echo "Project ID: $PROJECT_ID"
echo ""

# Check if service account key file exists
if [ ! -f "service-account-key.json" ]; then
    echo "❌ service-account-key.json not found in current directory"
    echo ""
    echo "Please download your service account key:"
    echo "1. Go to https://console.cloud.google.com/"
    echo "2. Navigate to IAM & Admin > Service Accounts"
    echo "3. Find service account: 113875395623-compute@developer.gserviceaccount.com"
    echo "4. Click on the service account name"
    echo "5. Go to the Keys tab"
    echo "6. Click Add Key > Create new key"
    echo "7. Choose JSON format"
    echo "8. Download and save as 'service-account-key.json' in this directory"
    echo ""
    echo "After downloading the key, run this script again."
    exit 1
fi

echo "✅ Found service-account-key.json"
echo ""

# Add the service account key to the existing secret
echo "📋 Adding service account key to secret '$SECRET_NAME'..."
gcloud secrets versions add $SECRET_NAME --data-file="service-account-key.json" --project=$PROJECT_ID
echo "✅ Service account key added to secret successfully"
echo ""

# Grant access to the service account
echo "📋 Granting Secret Manager access to service account..."
gcloud secrets add-iam-policy-binding $SECRET_NAME \
    --member="serviceAccount:113875395623-compute@developer.gserviceaccount.com" \
    --role="roles/secretmanager.secretAccessor" \
    --project=$PROJECT_ID
echo "✅ Secret Manager access granted"
echo ""

# Grant required permissions to service account
echo "📋 Granting required permissions to service account..."

# Storage Admin
echo "Granting Storage Admin role..."
gcloud projects add-iam-policy-binding $PROJECT_ID \
    --member="serviceAccount:113875395623-compute@developer.gserviceaccount.com" \
    --role="roles/storage.admin"

# Integrations Admin
echo "Granting Integrations Admin role..."
gcloud projects add-iam-policy-binding $PROJECT_ID \
    --member="serviceAccount:113875395623-compute@developer.gserviceaccount.com" \
    --role="roles/integrations.admin"

# Document AI API User
echo "Granting Document AI API User role..."
gcloud projects add-iam-policy-binding $PROJECT_ID \
    --member="serviceAccount:113875395623-compute@developer.gserviceaccount.com" \
    --role="roles/documentai.apiUser"

# AI Platform User
echo "Granting AI Platform User role..."
gcloud projects add-iam-policy-binding $PROJECT_ID \
    --member="serviceAccount:113875395623-compute@developer.gserviceaccount.com" \
    --role="roles/aiplatform.user"

echo "✅ All permissions granted"
echo ""

# Test the secret
echo "📋 Testing secret access..."
if gcloud secrets versions access latest --secret=$SECRET_NAME --project=$PROJECT_ID >/dev/null 2>&1; then
    echo "✅ Secret access test successful"
else
    echo "❌ Secret access test failed"
    echo "Please check the permissions and try again"
    exit 1
fi
echo ""

# Clean up the local key file (optional)
echo "📋 Security cleanup..."
read -p "Do you want to delete the local service-account-key.json file for security? (y/N): " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    rm -f service-account-key.json
    echo "✅ Local service account key file deleted"
else
    echo "⚠️  Local service account key file kept (remember to delete it manually)"
fi
echo ""

echo "🎉 Setup complete!"
echo ""
echo "Next steps:"
echo "1. Deploy your application:"
echo "   gcloud builds submit --tag gcr.io/$PROJECT_ID/ai-contract-management:latest"
echo ""
echo "2. Deploy to Cloud Run:"
echo "   gcloud run deploy ai-contract-management \\"
echo "     --image gcr.io/$PROJECT_ID/ai-contract-management:latest \\"
echo "     --platform managed \\"
echo "     --region us-central1 \\"
echo "     --service-account 113875395623-compute@developer.gserviceaccount.com \\"
echo "     --set-env-vars-file env.yaml \\"
echo "     --allow-unauthenticated"
echo ""
echo "✅ Your application will now use the 'app_secret' from Secret Manager for authentication." 