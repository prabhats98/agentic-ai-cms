#!/usr/bin/env python3
"""
Install reportlab dependency for PDF generation
"""

import subprocess
import sys

def install_reportlab():
    """Install reportlab package"""
    try:
        print("📦 Installing reportlab for PDF generation...")
        
        # Install reportlab
        result = subprocess.run([
            sys.executable, "-m", "pip", "install", "reportlab"
        ], capture_output=True, text=True)
        
        if result.returncode == 0:
            print("✅ Successfully installed reportlab")
            print(result.stdout)
        else:
            print("❌ Failed to install reportlab")
            print(result.stderr)
            return False
        
        # Test the installation
        print("\n🧪 Testing reportlab installation...")
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.platypus import SimpleDocTemplate
            print("✅ reportlab installed and working correctly")
            return True
        except ImportError as e:
            print(f"❌ reportlab installation test failed: {e}")
            return False
            
    except Exception as e:
        print(f"❌ Error installing reportlab: {e}")
        return False

if __name__ == "__main__":
    success = install_reportlab()
    if success:
        print("\n🎉 reportlab is ready for PDF generation!")
        print("You can now run the daily renewal check again.")
    else:
        print("\n💡 Manual installation:")
        print("pip install reportlab")
    
    sys.exit(0 if success else 1)
