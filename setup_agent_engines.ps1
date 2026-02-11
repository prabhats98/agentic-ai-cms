# PowerShell script to set up Agent Engines
# Run this script to configure Agent Engines for your project

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "Agent Engines Setup Script" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Step 1: Check Python and pip
Write-Host "Step 1: Checking Python installation..." -ForegroundColor Yellow
$pythonVersion = python --version 2>&1
if ($LASTEXITCODE -eq 0) {
    Write-Host "✓ Python found: $pythonVersion" -ForegroundColor Green
} else {
    Write-Host "✗ Python not found. Please install Python 3.9+ first." -ForegroundColor Red
    exit 1
}

# Step 2: Install/Upgrade google-cloud-aiplatform with agent_engines
Write-Host ""
Write-Host "Step 2: Installing google-cloud-aiplatform[agent_engines]..." -ForegroundColor Yellow
pip install --upgrade 'google-cloud-aiplatform[agent_engines]>=1.112.0'
if ($LASTEXITCODE -eq 0) {
    Write-Host "✓ Package installed successfully" -ForegroundColor Green
} else {
    Write-Host "✗ Failed to install package" -ForegroundColor Red
    exit 1
}

# Step 3: Verify installation
Write-Host ""
Write-Host "Step 3: Verifying installation..." -ForegroundColor Yellow
python -c "from vertexai import agent_engines; print('✓ agent_engines is available')" 2>&1
if ($LASTEXITCODE -eq 0) {
    Write-Host "✓ agent_engines module is available" -ForegroundColor Green
} else {
    Write-Host "✗ agent_engines module not available. Trying alternative imports..." -ForegroundColor Yellow
    python -c "from vertexai.preview import agent_engines; print('✓ agent_engines (preview) is available')" 2>&1
    if ($LASTEXITCODE -ne 0) {
        Write-Host "✗ agent_engines is not available. Please check the installation." -ForegroundColor Red
        exit 1
    }
}

# Step 4: Check environment variables
Write-Host ""
Write-Host "Step 4: Checking environment variables..." -ForegroundColor Yellow
$projectId = $env:PROJECT_ID
if (-not $projectId) {
    $projectId = $env:GOOGLE_CLOUD_PROJECT
}
if ($projectId) {
    Write-Host "✓ PROJECT_ID: $projectId" -ForegroundColor Green
} else {
    Write-Host "⚠ PROJECT_ID not set. Please set it in your environment or env.yaml" -ForegroundColor Yellow
}

$location = $env:VERTEX_LOCATION
if (-not $location) {
    $location = "us-central1"
}
Write-Host "  VERTEX_LOCATION: $location" -ForegroundColor Gray

$stagingBucket = $env:AGENT_ENGINE_STAGING_BUCKET
if ($stagingBucket) {
    Write-Host "✓ AGENT_ENGINE_STAGING_BUCKET: $stagingBucket" -ForegroundColor Green
} else {
    Write-Host "⚠ AGENT_ENGINE_STAGING_BUCKET not set" -ForegroundColor Yellow
    if ($projectId) {
        $defaultBucket = "gs://$projectId-agent-engine-staging"
        Write-Host "  Default will be used: $defaultBucket" -ForegroundColor Gray
    }
}

# Step 5: Check Google Cloud authentication
Write-Host ""
Write-Host "Step 5: Checking Google Cloud authentication..." -ForegroundColor Yellow
$gcloudAuth = gcloud auth list --filter=status:ACTIVE --format="value(account)" 2>&1
if ($LASTEXITCODE -eq 0 -and $gcloudAuth) {
    Write-Host "✓ Authenticated as: $gcloudAuth" -ForegroundColor Green
} else {
    Write-Host "⚠ Not authenticated with gcloud. Run: gcloud auth application-default login" -ForegroundColor Yellow
}

# Step 6: Check if APIs are enabled
Write-Host ""
Write-Host "Step 6: Checking required APIs..." -ForegroundColor Yellow
if ($projectId) {
    $apis = @(
        "aiplatform.googleapis.com",
        "storage-component.googleapis.com",
        "cloudbuild.googleapis.com",
        "run.googleapis.com"
    )
    
    foreach ($api in $apis) {
        $enabled = gcloud services list --enabled --filter="name:$api" --format="value(name)" --project=$projectId 2>&1
        if ($enabled -and $enabled -eq $api) {
            Write-Host "✓ $api is enabled" -ForegroundColor Green
        } else {
            Write-Host "✗ $api is NOT enabled" -ForegroundColor Red
            Write-Host "  Enable with: gcloud services enable $api --project=$projectId" -ForegroundColor Yellow
        }
    }
} else {
    Write-Host "⚠ Cannot check APIs without PROJECT_ID" -ForegroundColor Yellow
}

# Step 7: Create staging bucket (if needed)
Write-Host ""
Write-Host "Step 7: Checking staging bucket..." -ForegroundColor Yellow
if ($projectId -and -not $stagingBucket) {
    $bucketName = "$projectId-agent-engine-staging"
    $bucketExists = gsutil ls -b "gs://$bucketName" 2>&1
    if ($LASTEXITCODE -eq 0) {
        Write-Host "✓ Staging bucket exists: gs://$bucketName" -ForegroundColor Green
    } else {
        Write-Host "⚠ Staging bucket does not exist: gs://$bucketName" -ForegroundColor Yellow
        $create = Read-Host "  Do you want to create it? (y/n)"
        if ($create -eq "y") {
            gsutil mb -p $projectId -l $location "gs://$bucketName"
            if ($LASTEXITCODE -eq 0) {
                Write-Host "✓ Bucket created successfully" -ForegroundColor Green
            } else {
                Write-Host "✗ Failed to create bucket" -ForegroundColor Red
            }
        }
    }
}

# Summary
Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "Setup Summary" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Next steps:" -ForegroundColor Yellow
Write-Host "1. Run the test script: python test_agent_engines_setup.py" -ForegroundColor White
Write-Host "2. Restart your FastAPI server" -ForegroundColor White
Write-Host "3. Try deploying an agent via the API" -ForegroundColor White
Write-Host ""
Write-Host "For detailed setup instructions, see: SETUP_AGENT_ENGINES.md" -ForegroundColor Gray
Write-Host ""

