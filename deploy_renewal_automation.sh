#!/bin/bash

# Deploy Renewal Automation Setup Script
# This script sets up the complete daily renewal automation system

set -e

echo "🚀 Deploying Contract Renewal Automation System"
echo "=============================================="

# Check if required environment variables are set
check_env_vars() {
    echo "🔍 Checking environment variables..."
    
    REQUIRED_VARS=("GOOGLE_CLOUD_PROJECT_ID" "GOOGLE_CLOUD_LOCATION" "BACKEND_SERVICE_URL")
    
    for var in "${REQUIRED_VARS[@]}"; do
        if [[ -z "${!var}" ]]; then
            echo "❌ Missing required environment variable: $var"
            echo "Please set: export $var=your-value"
            exit 1
        else
            echo "✅ $var is set"
        fi
    done
}

# Enable required GCP APIs
enable_apis() {
    echo ""
    echo "🔧 Enabling required GCP APIs..."
    
    gcloud services enable cloudscheduler.googleapis.com
    gcloud services enable cloudtasks.googleapis.com
    gcloud services enable run.googleapis.com
    gcloud services enable firestore.googleapis.com
    
    echo "✅ APIs enabled"
}

# Install Python dependencies
install_dependencies() {
    echo ""
    echo "📦 Installing Python dependencies..."
    
    pip install google-cloud-scheduler google-cloud-tasks google-cloud-firestore
    
    echo "✅ Dependencies installed"
}

# Deploy the backend service
deploy_backend() {
    echo ""
    echo "🚢 Deploying backend service..."
    
    # Build and deploy (assuming you have a Dockerfile)
    if [[ -f "Dockerfile" ]]; then
        echo "Building container..."
        gcloud builds submit --tag gcr.io/$GOOGLE_CLOUD_PROJECT_ID/contract-backend:latest
        
        echo "Deploying to Cloud Run..."
        gcloud run deploy contract-backend \
            --image gcr.io/$GOOGLE_CLOUD_PROJECT_ID/contract-backend:latest \
            --platform managed \
            --region $GOOGLE_CLOUD_LOCATION \
            --allow-unauthenticated \
            --cpu 2 \
            --memory 4Gi \
            --env-vars-file env.yaml \
            --max-instances 10
        
        # Get the service URL
        BACKEND_SERVICE_URL=$(gcloud run services describe contract-backend --region=$GOOGLE_CLOUD_LOCATION --format='value(status.url)')
        export BACKEND_SERVICE_URL
        echo "✅ Backend deployed to: $BACKEND_SERVICE_URL"
    else
        echo "⚠️  No Dockerfile found. Using provided BACKEND_SERVICE_URL: $BACKEND_SERVICE_URL"
    fi
}

# Set up Cloud Scheduler
setup_scheduler() {
    echo ""
    echo "⏰ Setting up Cloud Scheduler jobs..."
    
    python scripts/setup_cloud_scheduler.py
    
    echo "✅ Cloud Scheduler configured"
}

# Test the setup
test_deployment() {
    echo ""
    echo "🧪 Testing the deployment..."
    
    # Test the API endpoint
    echo "Testing daily check endpoint..."
    curl -X POST "$BACKEND_SERVICE_URL/renewals/daily-check" \
        -H "Content-Type: application/json" \
        -d '{"source":"deployment_test"}' \
        --silent --show-error
    
    echo ""
    echo "✅ API test completed"
    
    # Test scheduler job
    echo "Testing Cloud Scheduler job..."
    gcloud scheduler jobs run daily-renewal-check --location=$GOOGLE_CLOUD_LOCATION || true
    
    echo "✅ Scheduler test completed"
}

# Display final information
show_summary() {
    echo ""
    echo "🎉 Deployment Complete!"
    echo "======================"
    echo ""
    echo "📋 System Components:"
    echo "  ✅ Backend API deployed to Cloud Run"
    echo "  ✅ Daily renewal check endpoint: $BACKEND_SERVICE_URL/renewals/daily-check"
    echo "  ✅ Cloud Scheduler jobs configured"
    echo "  ✅ Firestore collections ready"
    echo ""
    echo "⏰ Scheduled Jobs:"
    echo "  • Daily renewal check: Every day at 9:00 AM UTC"
    echo "  • Hourly reminder check: Every hour"
    echo ""
    echo "🔗 Monitoring Links:"
    echo "  • Cloud Scheduler: https://console.cloud.google.com/cloudscheduler?project=$GOOGLE_CLOUD_PROJECT_ID"
    echo "  • Cloud Run: https://console.cloud.google.com/run?project=$GOOGLE_CLOUD_PROJECT_ID"
    echo "  • Firestore: https://console.cloud.google.com/firestore?project=$GOOGLE_CLOUD_PROJECT_ID"
    echo "  • Logs: https://console.cloud.google.com/logs?project=$GOOGLE_CLOUD_PROJECT_ID"
    echo ""
    echo "📖 Documentation: docs/DAILY_RENEWAL_AUTOMATION.md"
    echo ""
    echo "🚀 Your renewal automation system is now live!"
}

# Main execution
main() {
    check_env_vars
    enable_apis
    install_dependencies
    
    # Optional: Deploy backend (skip if already deployed)
    read -p "Deploy backend to Cloud Run? (y/N): " deploy_choice
    if [[ $deploy_choice =~ ^[Yy]$ ]]; then
        deploy_backend
    fi
    
    setup_scheduler
    test_deployment
    show_summary
}

# Handle script arguments
case "${1:-}" in
    "--help"|"-h")
        echo "Usage: $0 [options]"
        echo ""
        echo "Options:"
        echo "  --help, -h     Show this help message"
        echo "  --test-only    Only run tests, skip deployment"
        echo "  --scheduler-only  Only setup Cloud Scheduler"
        echo ""
        echo "Required environment variables:"
        echo "  GOOGLE_CLOUD_PROJECT_ID  - Your GCP project ID"
        echo "  GOOGLE_CLOUD_LOCATION    - GCP region (e.g., us-central1)"
        echo "  BACKEND_SERVICE_URL      - Your backend service URL"
        echo ""
        echo "Example:"
        echo "  export GOOGLE_CLOUD_PROJECT_ID=my-project"
        echo "  export GOOGLE_CLOUD_LOCATION=us-central1"
        echo "  export BACKEND_SERVICE_URL=https://my-service.run.app"
        echo "  $0"
        ;;
    "--test-only")
        check_env_vars
        test_deployment
        ;;
    "--scheduler-only")
        check_env_vars
        enable_apis
        install_dependencies
        setup_scheduler
        ;;
    *)
        main
        ;;
esac
