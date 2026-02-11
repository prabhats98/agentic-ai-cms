#!/usr/bin/env python3
"""
Install script for renewal automation dependencies

This script installs the required Google Cloud dependencies for renewal automation.
"""

import subprocess
import sys
import os

def install_dependencies():
    """Install the required dependencies for renewal automation"""
    
    print("🔧 Installing Renewal Automation Dependencies")
    print("=" * 50)
    
    # List of required packages
    required_packages = [
        "google-cloud-scheduler",
        "google-cloud-tasks"
    ]
    
    print(f"Installing packages: {', '.join(required_packages)}")
    
    try:
        # Install packages
        for package in required_packages:
            print(f"\n📦 Installing {package}...")
            result = subprocess.run([
                sys.executable, "-m", "pip", "install", package
            ], capture_output=True, text=True)
            
            if result.returncode == 0:
                print(f"✅ {package} installed successfully")
            else:
                print(f"❌ Failed to install {package}")
                print(f"Error: {result.stderr}")
                return False
        
        print("\n✅ All dependencies installed successfully!")
        
        # Test imports
        print("\n🧪 Testing imports...")
        try:
            from google.cloud import scheduler_v1
            from google.cloud import tasks_v2
            print("✅ All imports successful!")
            return True
        except ImportError as e:
            print(f"❌ Import test failed: {e}")
            return False
            
    except Exception as e:
        print(f"❌ Installation failed: {e}")
        return False

def check_existing_installation():
    """Check if dependencies are already installed"""
    print("🔍 Checking existing installation...")
    
    try:
        from google.cloud import scheduler_v1
        from google.cloud import tasks_v2
        print("✅ All renewal automation dependencies are already installed!")
        return True
    except ImportError:
        print("⚠️  Some renewal automation dependencies are missing")
        return False

if __name__ == "__main__":
    print("🚀 Renewal Automation Dependency Installer")
    print("=" * 60)
    
    # Check if already installed
    if not check_existing_installation():
        print("\n📥 Installing missing dependencies...")
        if install_dependencies():
            print("\n🎉 Installation completed successfully!")
            print("\nYou can now:")
            print("1. Run the renewal automation setup: python scripts/setup_renewal_automation.py")
            print("2. Start the backend server: uvicorn api.main:app --reload")
            print("3. Test the renewal integration: python test_renewal_clause_integration.py")
        else:
            print("\n❌ Installation failed. Please check the errors above.")
            sys.exit(1)
    else:
        print("\n🎉 All dependencies are ready!")
        print("\nYou can run:")
        print("- uvicorn api.main:app --reload")
        print("- python test_renewal_clause_integration.py")
