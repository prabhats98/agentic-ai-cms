#!/usr/bin/env python3
"""
Debug script to check party information extraction
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.crud import get_contract_extracted_clauses
from app.logger import get_logger

logger = get_logger("DebugPartyExtraction")

def debug_contract_clauses(contract_id):
    """Debug the structure of extracted clauses for a contract"""
    
    print(f"🔍 Debugging Contract Clauses for: {contract_id}")
    print("=" * 60)
    
    # Get extracted clauses
    contract_data = get_contract_extracted_clauses(contract_id)
    
    if not contract_data:
        print("❌ No contract data found")
        return
    
    print(f"📋 Contract Data Structure:")
    print(f"  • Keys: {list(contract_data.keys())}")
    
    clauses = contract_data.get('clauses', [])
    print(f"  • Total clauses: {len(clauses)}")
    
    if clauses:
        print(f"\n📝 Sample Clause Structure:")
        sample_clause = clauses[0]
        print(f"  • Keys: {list(sample_clause.keys())}")
        
        # Look for party-related clauses
        party_clauses = []
        for clause in clauses:
            clause_name = clause.get('clause_name', '').lower()
            clause_id = clause.get('clause_id', '').lower()
            
            if any(keyword in clause_name or keyword in clause_id for keyword in [
                'contact', 'party', 'parties', 'signature', 'management'
            ]):
                party_clauses.append(clause)
        
        print(f"\n👥 Party-Related Clauses Found: {len(party_clauses)}")
        
        for i, clause in enumerate(party_clauses):
            print(f"\n  📞 Clause {i+1}:")
            print(f"    • Name: {clause.get('clause_name')}")
            print(f"    • ID: {clause.get('clause_id')}")
            print(f"    • Connector: {clause.get('connector_id')}")
            
            clause_value = clause.get('clause_value', '')
            if clause_value:
                print(f"    • Value: {clause_value[:200]}{'...' if len(clause_value) > 200 else ''}")
            else:
                print(f"    • Value: (empty)")
            
            matches = clause.get('matches', [])
            print(f"    • Matches: {len(matches)}")
            
            for j, match in enumerate(matches[:3]):  # Show first 3 matches
                match_value = match.get('value', '')
                print(f"      - Match {j+1}: {match_value[:100]}{'...' if len(match_value) > 100 else ''}")
    
    print("\n" + "=" * 60)

if __name__ == "__main__":
    # Use the contract ID from the Firestore screenshot
    contract_id = "b90475ef-38d3-44ca-ae11-a97085703101"
    debug_contract_clauses(contract_id)
