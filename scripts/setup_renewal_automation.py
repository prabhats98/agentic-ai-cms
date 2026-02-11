#!/usr/bin/env python3
"""
Setup script for Contract Renewal Automation GCP Services

This script sets up the required GCP services and infrastructure for
the AI-powered contract renewal automation system.
"""

import os
import json
from google.cloud import firestore
from google.api_core import exceptions

# Optional imports for Cloud Scheduler and Tasks
try:
    from google.cloud import scheduler_v1
    from google.cloud import tasks_v2
    from google.cloud import secretmanager
    SCHEDULER_AVAILABLE = True
except ImportError:
    scheduler_v1 = None
    tasks_v2 = None
    secretmanager = None
    SCHEDULER_AVAILABLE = False

def setup_renewal_automation_infrastructure():
    """Setup GCP infrastructure for renewal automation"""
    
    # Configuration
    project_id = os.getenv("GOOGLE_CLOUD_PROJECT_ID")
    location = os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1")
    backend_url = os.getenv("BACKEND_URL", "https://your-backend-url.com")
    
    if not project_id:
        raise ValueError("GOOGLE_CLOUD_PROJECT_ID environment variable must be set")
    
    print(f"Setting up renewal automation infrastructure for project: {project_id}")
    print(f"Location: {location}")
    print(f"Backend URL: {backend_url}")
    
    try:
        # 1. Setup Cloud Scheduler (if available)
        if SCHEDULER_AVAILABLE:
            setup_cloud_scheduler(project_id, location, backend_url)
        else:
            print("⚠️  Cloud Scheduler libraries not available. Skipping scheduler setup.")
            print("   Install with: pip install google-cloud-scheduler google-cloud-tasks")
        
        # 2. Setup Firestore collections
        setup_firestore_collections(project_id)
        
        # 3. Setup Cloud Tasks (if needed and available)
        if SCHEDULER_AVAILABLE:
            setup_cloud_tasks(project_id, location)
        else:
            print("⚠️  Cloud Tasks libraries not available. Skipping tasks setup.")
        
        # 4. Create service account and permissions (if needed)
        setup_service_account(project_id)
        
        print("✅ Renewal automation infrastructure setup completed successfully!")
        
    except Exception as e:
        print(f"❌ Setup failed: {str(e)}")
        raise

def setup_cloud_scheduler(project_id: str, location: str, backend_url: str):
    """Setup Cloud Scheduler for batch renewal checks"""
    print("🔧 Setting up Cloud Scheduler...")
    
    try:
        client = scheduler_v1.CloudSchedulerClient()
        parent = f"projects/{project_id}/locations/{location}"
        
        # Daily batch check job
        batch_check_job = {
            "name": f"{parent}/jobs/renewal-batch-check-daily",
            "description": "Daily batch check for contract renewal status",
            "schedule": "0 9 * * *",  # Daily at 9 AM UTC
            "time_zone": "UTC",
            "http_target": {
                "uri": f"{backend_url}/contracts/renewal/batch-check",
                "http_method": "POST",
                "headers": {
                    "Content-Type": "application/json",
                    "User-Agent": "Google-Cloud-Scheduler"
                },
                "body": json.dumps({
                    "source": "cloud_scheduler",
                    "job_type": "batch_check"
                }).encode()
            },
            "retry_config": {
                "retry_count": 3,
                "max_retry_duration": "300s",
                "min_backoff_duration": "5s",
                "max_backoff_duration": "60s"
            }
        }
        
        try:
            # Try to create the job
            job = client.create_job(parent=parent, job=batch_check_job)
            print(f"✅ Created batch check scheduler job: {job.name}")
        except exceptions.AlreadyExists:
            print("ℹ️  Batch check scheduler job already exists")
        except Exception as e:
            print(f"⚠️  Failed to create batch check job: {e}")
        
        # Weekly cleanup job
        cleanup_job = {
            "name": f"{parent}/jobs/renewal-cleanup-weekly",
            "description": "Weekly cleanup of completed renewal tracking records",
            "schedule": "0 2 * * 0",  # Weekly on Sunday at 2 AM UTC
            "time_zone": "UTC",
            "http_target": {
                "uri": f"{backend_url}/api/renewal/cleanup",
                "http_method": "POST",
                "headers": {
                    "Content-Type": "application/json",
                    "User-Agent": "Google-Cloud-Scheduler"
                },
                "body": json.dumps({
                    "source": "cloud_scheduler",
                    "job_type": "cleanup",
                    "cleanup_older_than_days": 90
                }).encode()
            },
            "retry_config": {
                "retry_count": 2,
                "max_retry_duration": "180s"
            }
        }
        
        try:
            # Try to create the cleanup job
            job = client.create_job(parent=parent, job=cleanup_job)
            print(f"✅ Created cleanup scheduler job: {job.name}")
        except exceptions.AlreadyExists:
            print("ℹ️  Cleanup scheduler job already exists")
        except Exception as e:
            print(f"⚠️  Failed to create cleanup job: {e}")
            
    except Exception as e:
        print(f"❌ Cloud Scheduler setup failed: {e}")
        raise

def setup_firestore_collections(project_id: str):
    """Setup Firestore collections and indexes for renewal automation"""
    print("🔧 Setting up Firestore collections...")
    
    try:
        db = firestore.Client(project=project_id)
        
        # Create sample documents to initialize collections
        collections_to_setup = [
            "contract_renewal_analysis",
            "contract_renewal_tracking", 
            "contract_renewal_settings"
        ]
        
        for collection_name in collections_to_setup:
            # Check if collection exists by trying to get a document
            try:
                docs = list(db.collection(collection_name).limit(1).stream())
                if not docs:
                    # Create a placeholder document to initialize the collection
                    placeholder_doc = {
                        "_placeholder": True,
                        "created_at": firestore.SERVER_TIMESTAMP,
                        "description": f"Placeholder document for {collection_name} collection"
                    }
                    db.collection(collection_name).document("_placeholder").set(placeholder_doc)
                    print(f"✅ Initialized Firestore collection: {collection_name}")
                else:
                    print(f"ℹ️  Firestore collection already exists: {collection_name}")
            except Exception as e:
                print(f"⚠️  Could not setup collection {collection_name}: {e}")
        
        # Create compound indexes (these would typically be created via Firebase console or gcloud)
        print("ℹ️  Note: Create these Firestore indexes manually if not already created:")
        print("   - contract_renewal_tracking: status (ascending), expiration_date (ascending)")
        print("   - contract_renewal_analysis: contract_id (ascending), created_at (descending)")
        
    except Exception as e:
        print(f"❌ Firestore setup failed: {e}")
        raise

def setup_cloud_tasks(project_id: str, location: str):
    """Setup Cloud Tasks queues for renewal processing"""
    print("🔧 Setting up Cloud Tasks...")
    
    try:
        client = tasks_v2.CloudTasksClient()
        parent = f"projects/{project_id}/locations/{location}"
        
        # Create renewal processing queue
        queue_config = {
            "name": f"{parent}/queues/renewal-processing",
            "rate_limits": {
                "max_dispatches_per_second": 10,
                "max_burst_size": 100,
                "max_concurrent_dispatches": 50
            },
            "retry_config": {
                "max_attempts": 5,
                "max_retry_duration": "300s",
                "min_backoff": "5s",
                "max_backoff": "60s",
                "max_doublings": 3
            }
        }
        
        try:
            queue = client.create_queue(parent=parent, queue=queue_config)
            print(f"✅ Created Cloud Tasks queue: {queue.name}")
        except exceptions.AlreadyExists:
            print("ℹ️  Cloud Tasks queue already exists")
        except Exception as e:
            print(f"⚠️  Failed to create Cloud Tasks queue: {e}")
            
    except Exception as e:
        print(f"❌ Cloud Tasks setup failed: {e}")
        # Don't raise - this is optional

def setup_service_account(project_id: str):
    """Setup service account and IAM permissions"""
    print("🔧 Checking service account permissions...")
    
    try:
        # This would typically be done via gcloud CLI or Terraform
        # For now, just print the required permissions
        print("ℹ️  Ensure your service account has these IAM roles:")
        print("   - Cloud Scheduler Admin (for creating scheduled jobs)")
        print("   - Cloud Tasks Admin (for creating task queues)")
        print("   - Firestore User (for database operations)")
        print("   - Vertex AI User (for AI/ML operations)")
        print("   - Storage Object Viewer (for reading contract files)")
        print("   - Secret Manager Secret Accessor (if using Secret Manager)")
        
    except Exception as e:
        print(f"⚠️  Service account check failed: {e}")

def cleanup_renewal_automation_infrastructure():
    """Cleanup renewal automation infrastructure (for development/testing)"""
    print("🧹 Cleaning up renewal automation infrastructure...")
    
    project_id = os.getenv("GOOGLE_CLOUD_PROJECT_ID")
    location = os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1")
    
    if not project_id:
        raise ValueError("GOOGLE_CLOUD_PROJECT_ID environment variable must be set")
    
    try:
        # Cleanup Cloud Scheduler jobs
        scheduler_client = scheduler_v1.CloudSchedulerClient()
        parent = f"projects/{project_id}/locations/{location}"
        
        jobs_to_delete = [
            "renewal-batch-check-daily",
            "renewal-cleanup-weekly"
        ]
        
        for job_name in jobs_to_delete:
            try:
                job_path = f"{parent}/jobs/{job_name}"
                scheduler_client.delete_job(name=job_path)
                print(f"✅ Deleted scheduler job: {job_name}")
            except exceptions.NotFound:
                print(f"ℹ️  Scheduler job not found: {job_name}")
            except Exception as e:
                print(f"⚠️  Failed to delete job {job_name}: {e}")
        
        # Cleanup Cloud Tasks queues
        tasks_client = tasks_v2.CloudTasksClient()
        try:
            queue_path = f"{parent}/queues/renewal-processing"
            tasks_client.delete_queue(name=queue_path)
            print("✅ Deleted Cloud Tasks queue: renewal-processing")
        except exceptions.NotFound:
            print("ℹ️  Cloud Tasks queue not found")
        except Exception as e:
            print(f"⚠️  Failed to delete queue: {e}")
        
        print("✅ Cleanup completed!")
        
    except Exception as e:
        print(f"❌ Cleanup failed: {e}")
        raise

def test_renewal_automation_setup():
    """Test the renewal automation setup"""
    print("🧪 Testing renewal automation setup...")
    
    project_id = os.getenv("GOOGLE_CLOUD_PROJECT_ID")
    
    if not project_id:
        raise ValueError("GOOGLE_CLOUD_PROJECT_ID environment variable must be set")
    
    try:
        # Test Firestore connection
        db = firestore.Client(project=project_id)
        test_doc = db.collection("contract_renewal_tracking").document("test").get()
        print("✅ Firestore connection successful")
        
        # Test Cloud Scheduler connection
        scheduler_client = scheduler_v1.CloudSchedulerClient()
        location = os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1")
        parent = f"projects/{project_id}/locations/{location}"
        jobs = list(scheduler_client.list_jobs(parent=parent))
        print(f"✅ Cloud Scheduler connection successful ({len(jobs)} jobs found)")
        
        # Test Cloud Tasks connection
        tasks_client = tasks_v2.CloudTasksClient()
        queues = list(tasks_client.list_queues(parent=parent))
        print(f"✅ Cloud Tasks connection successful ({len(queues)} queues found)")
        
        print("✅ All tests passed!")
        
    except Exception as e:
        print(f"❌ Test failed: {e}")
        raise

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Setup Contract Renewal Automation Infrastructure")
    parser.add_argument("--action", choices=["setup", "cleanup", "test"], default="setup",
                       help="Action to perform")
    parser.add_argument("--project-id", help="Google Cloud Project ID")
    parser.add_argument("--location", default="us-central1", help="Google Cloud Location")
    parser.add_argument("--backend-url", help="Backend URL for webhooks")
    
    args = parser.parse_args()
    
    # Set environment variables from arguments if provided
    if args.project_id:
        os.environ["GOOGLE_CLOUD_PROJECT_ID"] = args.project_id
    if args.location:
        os.environ["GOOGLE_CLOUD_LOCATION"] = args.location
    if args.backend_url:
        os.environ["BACKEND_URL"] = args.backend_url
    
    try:
        if args.action == "setup":
            setup_renewal_automation_infrastructure()
        elif args.action == "cleanup":
            cleanup_renewal_automation_infrastructure()
        elif args.action == "test":
            test_renewal_automation_setup()
    except Exception as e:
        print(f"❌ Operation failed: {e}")
        exit(1)
    
    print("🎉 Operation completed successfully!")
