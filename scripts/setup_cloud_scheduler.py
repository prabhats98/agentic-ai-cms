#!/usr/bin/env python3
"""
Setup Cloud Scheduler for daily renewal automation
"""

import os
import sys
from google.cloud import scheduler
from google.oauth2 import service_account
import json

def setup_daily_renewal_scheduler():
    """Set up Cloud Scheduler job for daily renewal checks"""
    
    print("🗓️ Setting up Cloud Scheduler for Daily Renewal Automation")
    print("=" * 60)
    
    try:
        # Configuration
        project_id = os.getenv("GOOGLE_CLOUD_PROJECT_ID", "your-project-id")
        location = os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1")
        
        # Your Cloud Run service URL
        service_url = os.getenv("BACKEND_SERVICE_URL", "https://your-backend-service.run.app")
        
        # Create scheduler client
        client = scheduler.CloudSchedulerClient()
        
        # Define the job
        job = {
            "name": f"projects/{project_id}/locations/{location}/jobs/daily-renewal-check",
            "description": "Daily automated renewal check for contracts",
            "schedule": "0 9 * * *",  # Every day at 9:00 AM UTC
            "time_zone": "UTC",
            "http_target": {
                "uri": f"{service_url}/renewals/daily-check",
                "http_method": scheduler.HttpMethod.POST,
                "headers": {
                    "Content-Type": "application/json"
                },
                "body": json.dumps({
                    "source": "cloud_scheduler",
                    "job_name": "daily-renewal-check"
                }).encode()
            },
            "retry_config": {
                "retry_count": 3,
                "max_retry_duration": "300s",
                "min_backoff_duration": "5s",
                "max_backoff_duration": "3600s",
                "max_doublings": 3
            }
        }
        
        # Create the job
        parent = f"projects/{project_id}/locations/{location}"
        
        try:
            # Try to create the job
            response = client.create_job(parent=parent, job=job)
            print(f"✅ Created Cloud Scheduler job: {response.name}")
            
        except Exception as e:
            if "already exists" in str(e).lower():
                print("⚠️  Job already exists, updating...")
                # Update existing job
                response = client.update_job(job=job)
                print(f"✅ Updated Cloud Scheduler job: {response.name}")
            else:
                raise e
        
        print(f"\n📋 Job Details:")
        print(f"  • Name: {response.name}")
        print(f"  • Schedule: {response.schedule} ({response.time_zone})")
        print(f"  • Target URL: {response.http_target.uri}")
        print(f"  • State: {response.state.name}")
        
        return response
        
    except Exception as e:
        print(f"❌ Failed to setup Cloud Scheduler: {str(e)}")
        return None


def setup_reminder_scheduler():
    """Set up Cloud Scheduler job for hourly reminder checks"""
    
    print("\n🔔 Setting up Cloud Scheduler for Hourly Reminder Checks")
    print("=" * 60)
    
    try:
        # Configuration
        project_id = os.getenv("GOOGLE_CLOUD_PROJECT_ID", "your-project-id")
        location = os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1")
        service_url = os.getenv("BACKEND_SERVICE_URL", "https://your-backend-service.run.app")
        
        # Create scheduler client
        client = scheduler.CloudSchedulerClient()
        
        # Define the reminder job (more frequent for time-sensitive reminders)
        job = {
            "name": f"projects/{project_id}/locations/{location}/jobs/hourly-reminder-check",
            "description": "Hourly check for urgent renewal reminders",
            "schedule": "0 * * * *",  # Every hour at minute 0
            "time_zone": "UTC",
            "http_target": {
                "uri": f"{service_url}/renewals/daily-check",
                "http_method": scheduler.HttpMethod.POST,
                "headers": {
                    "Content-Type": "application/json"
                },
                "body": json.dumps({
                    "source": "cloud_scheduler",
                    "job_name": "hourly-reminder-check",
                    "check_type": "reminders_only"
                }).encode()
            },
            "retry_config": {
                "retry_count": 2,
                "max_retry_duration": "180s",
                "min_backoff_duration": "5s",
                "max_backoff_duration": "300s",
                "max_doublings": 2
            }
        }
        
        # Create the job
        parent = f"projects/{project_id}/locations/{location}"
        
        try:
            response = client.create_job(parent=parent, job=job)
            print(f"✅ Created hourly reminder job: {response.name}")
            
        except Exception as e:
            if "already exists" in str(e).lower():
                print("⚠️  Reminder job already exists, updating...")
                response = client.update_job(job=job)
                print(f"✅ Updated hourly reminder job: {response.name}")
            else:
                raise e
        
        print(f"\n📋 Reminder Job Details:")
        print(f"  • Name: {response.name}")
        print(f"  • Schedule: {response.schedule} (every hour)")
        print(f"  • Target URL: {response.http_target.uri}")
        print(f"  • State: {response.state.name}")
        
        return response
        
    except Exception as e:
        print(f"❌ Failed to setup reminder scheduler: {str(e)}")
        return None


def list_existing_jobs():
    """List existing Cloud Scheduler jobs"""
    
    print("\n📋 Listing Existing Cloud Scheduler Jobs")
    print("=" * 60)
    
    try:
        project_id = os.getenv("GOOGLE_CLOUD_PROJECT_ID", "your-project-id")
        location = os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1")
        
        client = scheduler.CloudSchedulerClient()
        parent = f"projects/{project_id}/locations/{location}"
        
        jobs = client.list_jobs(parent=parent)
        
        renewal_jobs = []
        for job in jobs:
            if "renewal" in job.name.lower() or "reminder" in job.name.lower():
                renewal_jobs.append(job)
                print(f"\n🗓️  Job: {job.name.split('/')[-1]}")
                print(f"   • Schedule: {job.schedule}")
                print(f"   • State: {job.state.name}")
                print(f"   • Target: {job.http_target.uri}")
        
        if not renewal_jobs:
            print("No renewal-related jobs found.")
        
        return renewal_jobs
        
    except Exception as e:
        print(f"❌ Failed to list jobs: {str(e)}")
        return []


def delete_scheduler_jobs():
    """Delete existing renewal scheduler jobs (for cleanup)"""
    
    print("\n🗑️ Deleting Existing Renewal Scheduler Jobs")
    print("=" * 60)
    
    try:
        project_id = os.getenv("GOOGLE_CLOUD_PROJECT_ID", "your-project-id")
        location = os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1")
        
        client = scheduler.CloudSchedulerClient()
        
        job_names = [
            f"projects/{project_id}/locations/{location}/jobs/daily-renewal-check",
            f"projects/{project_id}/locations/{location}/jobs/hourly-reminder-check"
        ]
        
        for job_name in job_names:
            try:
                client.delete_job(name=job_name)
                print(f"✅ Deleted job: {job_name.split('/')[-1]}")
            except Exception as e:
                if "not found" in str(e).lower():
                    print(f"⚠️  Job not found: {job_name.split('/')[-1]}")
                else:
                    print(f"❌ Failed to delete {job_name.split('/')[-1]}: {str(e)}")
        
    except Exception as e:
        print(f"❌ Failed to delete jobs: {str(e)}")


def main():
    """Main setup function"""
    
    print("🚀 Cloud Scheduler Setup for Contract Renewal Automation")
    print("=" * 60)
    
    # Check environment variables
    required_env_vars = ["GOOGLE_CLOUD_PROJECT_ID", "GOOGLE_CLOUD_LOCATION", "BACKEND_SERVICE_URL"]
    missing_vars = [var for var in required_env_vars if not os.getenv(var)]
    
    if missing_vars:
        print(f"❌ Missing required environment variables: {', '.join(missing_vars)}")
        print("\nPlease set the following environment variables:")
        print("  • GOOGLE_CLOUD_PROJECT_ID=your-project-id")
        print("  • GOOGLE_CLOUD_LOCATION=us-central1")
        print("  • BACKEND_SERVICE_URL=https://your-backend-service.run.app")
        return
    
    print(f"🔧 Configuration:")
    print(f"  • Project ID: {os.getenv('GOOGLE_CLOUD_PROJECT_ID')}")
    print(f"  • Location: {os.getenv('GOOGLE_CLOUD_LOCATION')}")
    print(f"  • Service URL: {os.getenv('BACKEND_SERVICE_URL')}")
    
    # List existing jobs first
    list_existing_jobs()
    
    # Setup scheduler jobs
    daily_job = setup_daily_renewal_scheduler()
    reminder_job = setup_reminder_scheduler()
    
    if daily_job and reminder_job:
        print(f"\n✅ Cloud Scheduler Setup Complete!")
        print(f"\n📅 Scheduled Jobs:")
        print(f"  • Daily renewal check: Every day at 9:00 AM UTC")
        print(f"  • Hourly reminder check: Every hour")
        print(f"\n🔗 Monitor jobs at:")
        print(f"  https://console.cloud.google.com/cloudscheduler?project={os.getenv('GOOGLE_CLOUD_PROJECT_ID')}")
        
        print(f"\n🧪 Test the API manually:")
        print(f"  curl -X POST {os.getenv('BACKEND_SERVICE_URL')}/renewals/daily-check")
        
    else:
        print(f"\n❌ Setup failed. Check the logs above for details.")


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Setup Cloud Scheduler for renewal automation")
    parser.add_argument("--delete", action="store_true", help="Delete existing jobs")
    parser.add_argument("--list", action="store_true", help="List existing jobs only")
    
    args = parser.parse_args()
    
    if args.delete:
        delete_scheduler_jobs()
    elif args.list:
        list_existing_jobs()
    else:
        main()
