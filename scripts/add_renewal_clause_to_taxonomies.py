#!/usr/bin/env python3
"""
Script to add renewal clause to existing taxonomies

This script adds the new renewal clause to existing taxonomies in Firestore.
"""

import os
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.models import get_firestore_client
from app.crud import get_entity, update_entity, list_entities

def add_renewal_clause_to_taxonomies():
    """Add the renewal clause to all existing taxonomies"""
    print("🔄 Adding renewal clause to existing taxonomies...")
    
    try:
        # Get all taxonomies
        taxonomies = list_entities("taxonomies")
        
        if not taxonomies:
            print("ℹ️  No taxonomies found")
            return
        
        print(f"📋 Found {len(taxonomies)} taxonomies")
        
        # Check if renewal clause exists
        renewal_clause = get_entity("clauses", "clause_renewal")
        if not renewal_clause:
            print("❌ Renewal clause not found. Please run bulk_loader.py first to create the renewal clause.")
            return
        
        print("✅ Renewal clause found")
        
        updated_count = 0
        skipped_count = 0
        
        for taxonomy in taxonomies:
            taxonomy_id = taxonomy.get("id")
            taxonomy_name = taxonomy.get("name", "Unknown")
            clause_ids = taxonomy.get("clause_ids", [])
            
            # Check if renewal clause is already in the taxonomy
            if "clause_renewal" in clause_ids:
                print(f"⏭️  Skipping {taxonomy_name} - renewal clause already present")
                skipped_count += 1
                continue
            
            # Add renewal clause to the taxonomy
            updated_clause_ids = clause_ids + ["clause_renewal"]
            
            try:
                # Update the taxonomy
                update_result = update_entity("taxonomies", taxonomy_id, {
                    "clause_ids": updated_clause_ids
                })
                
                if update_result:
                    print(f"✅ Updated {taxonomy_name} - added renewal clause")
                    updated_count += 1
                else:
                    print(f"⚠️  Failed to update {taxonomy_name}")
                    
            except Exception as e:
                print(f"❌ Error updating {taxonomy_name}: {str(e)}")
        
        print(f"\n📊 Summary:")
        print(f"   • Updated: {updated_count} taxonomies")
        print(f"   • Skipped: {skipped_count} taxonomies")
        print(f"   • Total: {len(taxonomies)} taxonomies")
        
        if updated_count > 0:
            print("✅ Renewal clause successfully added to taxonomies!")
        else:
            print("ℹ️  No taxonomies needed updating")
            
    except Exception as e:
        print(f"❌ Error adding renewal clause to taxonomies: {str(e)}")
        raise

def verify_renewal_clause_in_taxonomies():
    """Verify that renewal clause is present in taxonomies"""
    print("\n🔍 Verifying renewal clause in taxonomies...")
    
    try:
        taxonomies = list_entities("taxonomies")
        
        if not taxonomies:
            print("ℹ️  No taxonomies found")
            return
        
        total_count = 0
        with_renewal_count = 0
        
        for taxonomy in taxonomies:
            taxonomy_name = taxonomy.get("name", "Unknown")
            clause_ids = taxonomy.get("clause_ids", [])
            
            total_count += 1
            
            if "clause_renewal" in clause_ids:
                with_renewal_count += 1
                print(f"✅ {taxonomy_name} - has renewal clause ({len(clause_ids)} total clauses)")
            else:
                print(f"❌ {taxonomy_name} - missing renewal clause ({len(clause_ids)} total clauses)")
        
        print(f"\n📊 Verification Summary:")
        print(f"   • Taxonomies with renewal clause: {with_renewal_count}/{total_count}")
        
        if with_renewal_count == total_count:
            print("✅ All taxonomies have the renewal clause!")
        else:
            print(f"⚠️  {total_count - with_renewal_count} taxonomies are missing the renewal clause")
            
    except Exception as e:
        print(f"❌ Error verifying renewal clause: {str(e)}")

def list_renewal_clause_details():
    """List details of the renewal clause"""
    print("\n📋 Renewal Clause Details:")
    
    try:
        renewal_clause = get_entity("clauses", "clause_renewal")
        
        if not renewal_clause:
            print("❌ Renewal clause not found")
            return
        
        print(f"   • ID: {renewal_clause.get('id')}")
        print(f"   • Name: {renewal_clause.get('name')}")
        print(f"   • Description: {renewal_clause.get('description', 'N/A')}")
        print(f"   • Connector ID: {renewal_clause.get('connector_id', 'N/A')}")
        print(f"   • Content Type: {renewal_clause.get('content_type', 'N/A')}")
        print(f"   • Redirect to System: {renewal_clause.get('redirect_to_system', False)}")
        print(f"   • Is Signature Clause: {renewal_clause.get('is_signature_clause', False)}")
        
        mapping_rules = renewal_clause.get('mapping_rules', {})
        if mapping_rules:
            print(f"   • Mapping Operation: {mapping_rules.get('operation', 'N/A')}")
            print(f"   • Field Mappings: {len(mapping_rules.get('field_mapping', {}))} fields")
        
    except Exception as e:
        print(f"❌ Error getting renewal clause details: {str(e)}")

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Add renewal clause to existing taxonomies")
    parser.add_argument("--action", choices=["add", "verify", "details", "all"], default="all",
                       help="Action to perform")
    
    args = parser.parse_args()
    
    print("🔧 Renewal Clause Taxonomy Update Script")
    print("=" * 50)
    
    try:
        if args.action in ["add", "all"]:
            add_renewal_clause_to_taxonomies()
        
        if args.action in ["verify", "all"]:
            verify_renewal_clause_in_taxonomies()
        
        if args.action in ["details", "all"]:
            list_renewal_clause_details()
        
        print("\n🎉 Script completed successfully!")
        
    except Exception as e:
        print(f"❌ Script failed: {str(e)}")
        sys.exit(1)
