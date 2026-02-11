import os
import requests
import json
try:
    from dotenv import load_dotenv
    # Load environment variables from .env file
    load_dotenv()
except ImportError:
    # This is expected in a production environment where variables are set directly.
    pass
from app.crud import create_entity, get_entity

def get_gcp_access_token():
    """Get GCP access token for authentication"""
    try:
        import subprocess
        result = subprocess.run(
            ["gcloud", "auth", "print-access-token"],
            capture_output=True,
            text=True,
            check=True
        )
        return result.stdout.strip()
    except Exception as e:
        print(f"⚠️  GCP token not available: {e}")
        print("   This is expected on Windows if gcloud is not installed.")
        print("   For development, you can continue without the token.")
        return None

def get_connector_endpoints():
    """Get connector endpoints from settings"""
    from app.config import settings
    
    project_id = settings.PROJECT_ID
    region = settings.REGION
    
    print(f"🔍 Using project_id: {project_id}")
    print(f"🔍 Using region: {region}")
    
    return {
        "salesforce": {
            "endpoint": f"https://integrations.googleapis.com/v2/projects/{project_id}/locations/{region}/integrations/salesforce:execute?triggerId=api_trigger/salesforce_API_1",
            "connection_id": "salesforce"
        },
        "docusign": {
            "endpoint": f"https://integrations.googleapis.com/v2/projects/{project_id}/locations/{region}/integrations/docusign:execute?triggerId=api_trigger/docusign_API_1",
            "connection_id": "docusign"
        },
        "stripe": {
            "endpoint": f"https://integrations.googleapis.com/v2/projects/{project_id}/locations/{region}/integrations/stripe:execute?triggerId=api_trigger/stripe_API_1",
            "connection_id": "stripe"
        }
    }

# Get actual connector endpoints
connector_endpoints = get_connector_endpoints()
token = get_gcp_access_token()

# Common connector configuration
common_headers = {
    "Authorization": f"Bearer {token}" if token else "Bearer <GCP_TOKEN>",
    "Content-Type": "application/json"
}

# Universal Clause Library - Core clause types that work for ALL contract types
MASTER_CLAUSES = {
    "clause_purpose": {
        "name": "Contract Purpose and Objective",
        "description": "Universal purpose clause that defines the objective and scope of any contract type with context-aware content.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {
            "operation": None,
            "field_mapping": {}
        }
    },
    "clause_engagement_and_po": {
        "name": "Engagement and Purchase Orders",
        "description": "Defines engagement via written Purchase Orders that become part of the Agreement when signed; governs conflicts at the PO level.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_client_communications": {
        "name": "Client Communications Protocol",
        "description": "All client communications handled solely by KR Elixir unless directed; unauthorized communications constitute material breach.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_ip_assignment_deliverables": {
        "name": "Deliverables and IP Assignment",
        "description": "Defines Deliverables and assigns all rights worldwide to KRE or its client; prohibits contractor reuse.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_time_records": {
        "name": "Time Records and Approvals",
        "description": "Requires client‑approved weekly time records submitted by Monday 12:00 p.m. and allows procedure updates by KRE.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_pass_through_billing": {
        "name": "Pass‑Through Billing and Non‑Payment by Client",
        "description": "KRE not obligated to pay amounts not received from client; overpayments recoverable or offset; repayment within 30 days upon request.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_expense_reimbursement": {
        "name": "Expense Reimbursement",
        "description": "Pre‑approved, documented expenses reimbursed after client payment.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_background_checks": {
        "name": "Pre‑Employment Verification Costs",
        "description": "Background check/drug test may be required; actual costs borne by Contractor and reimbursed in first invoice.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_policy_compliance": {
        "name": "Policy Compliance and Drug‑Free Workplace",
        "description": "Contractor must follow KRE and client policies; agrees to drug/alcohol testing per policy.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_exclusivity": {
        "name": "Exclusivity During Assignment",
        "description": "Contractor/consultants provide full‑time services to KRE and will not perform conflicting services for others.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_representatives_confidentiality": {
        "name": "Representative Access and Responsibility",
        "description": "Disclosure limited to Representatives with need‑to‑know who are bound to this Agreement; Contractor responsible for their breaches.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_return_of_materials": {
        "name": "Return of Materials and Property",
        "description": "Upon termination, Contractor must immediately return all KRE/client property and confidential materials.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_non_solicitation": {
        "name": "Non‑Solicitation and Non‑Engagement",
        "description": "One‑year restrictions on soliciting KRE employees/contractors or customers; potential liquidated damages.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_non_recruitment": {
        "name": "Non‑Recruitment of Customer Personnel",
        "description": "No recruiting/retaining customer personnel known through KRE during the engagement and one year thereafter.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_property_responsibility": {
        "name": "Responsibility for Property",
        "description": "Contractor responsible for loss/damage to KRE/client property due to negligent acts/omissions; replacement or payment required.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_indemnification": {
        "name": "Indemnification and Risk of Loss",
        "description": "Contractor indemnifies KRE, its agents, employees, and clients for claims/damages arising from Contractor’s intentional conduct or nonperformance.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_limitation_of_liability": {
        "name": "Limitation of Liability",
        "description": "Excludes special/indirect/incidental/consequential damages; aggregate cap limited to fees paid under the applicable PO.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_financial_penalties": {
        "name": "Financial Penalties and Immediate Termination",
        "description": "Penalties (up to 100%) for hybrid work non‑compliance, unauthorized client contact, protocol breaches, failure to relocate; KRE may terminate immediately for severe breaches.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_notices": {
        "name": "Notices",
        "description": "Defines notice methods, addresses, effectiveness, and confirmation requirements (including email with follow‑up).",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_publicity": {
        "name": "Publicity Restrictions",
        "description": "No disclosure/advertising of this Agreement or client work without KRE’s prior written consent.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_government_contracts": {
        "name": "Government Contracts Compliance",
        "description": "When services relate to government contracts, Contractor will comply with applicable laws and flow‑down clauses will be incorporated.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_entire_agreement": {
        "name": "Entire Agreement; No Waiver or Modification",
        "description": "MSA + applicable POs comprise the entire agreement; changes require written signatures; no waiver by failure to enforce.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_supplier_warranties": {
        "name": "Supplier Warranties and Compliance",
        "description": "Supplier warrants professional, workmanlike Services, non-infringement, legal capacity, and compliance with applicable laws and privacy requirements.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_relationship_of_parties": {
        "name": "Relationship of the Parties",
        "description": "Independent contractor relationship; Supplier employees are not employees of the Company; Supplier responsible for compensation and taxes.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_on_site_security": {
        "name": "On-Site Conduct and Security Requirements",
        "description": "Supplier employees must comply with onsite conduct rules, background checks, drug tests, and external party security standards; work performed within approved locations.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_assignment_subcontracting": {
        "name": "Assignment, Subcontracting and Successors",
        "description": "Supplier requires consent to assign or subcontract; company may assign to affiliates or acquirer; agreement binds successors and permitted assigns.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_force_majeure": {
        "name": "Force Majeure",
        "description": "Performance excused due to specified force majeure events with notice and mitigation; obligations resume when effects end.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_insurance_requirements": {
        "name": "Insurance Requirements",
        "description": "Supplier maintains specified insurance (CGL, Umbrella, Auto, Workers’ Comp, Professional, Cyber, Crime) with additional insured and waivers as applicable.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_audit_rights": {
        "name": "Audit and Inspection Rights",
        "description": "Company may audit Supplier facilities, records, and processes with notice; Supplier to complete security questionnaires and cooperate.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_supplier_diversity": {
        "name": "Supplier Diversity Program",
        "description": "Supplier supports diversity efforts and reporting; targets for diverse subcontracting participation as requested.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_confidential_information": {
        "name": "Confidential Information and Data Protection",
        "description": "Universal confidentiality clause that protects sensitive information across all contract types with context-aware content.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {
            "operation": None,
            "field_mapping": {}
        }
    },
    "clause_duration": {
        "name": "Contract Duration and Term",
        "description": "Universal duration clause that specifies the term and timeline for any contract type with context-aware content.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {
            "operation": None,
            "field_mapping": {}
        }
    },
    "clause_scope": {
        "name": "Contract Scope and Deliverables",
        "description": "Universal scope clause that defines the extent and deliverables for any contract type with context-aware content.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {
            "operation": None,
            "field_mapping": {}
        },
    },
    "clause_terms": {
        "name": "Contract Terms and Conditions",
        "description": "Universal terms clause that specifies the key conditions and obligations for any contract type with context-aware content.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {
            "operation": None,
            "field_mapping": {}
        },
    },
    "clause_contact_management": {
        "name": "Contact Management and Party Information",
        "description": "Universal contact clause that manages party information across all contract types with context-aware content.",
        "connector_id": "salesforce_connector",
        "redirect_to_system": True,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {
            "operation": "CreateContact",
            "field_mapping": {
                "client_email": "Email",
                "client_phone": "Phone",
                "client_address": "MailingStreet",
                "client_city": "MailingCity",
                "client_state": "MailingState",
                "client_zip": "MailingPostalCode",
                "client_country": "MailingCountry",
                "first_name": "FirstName",
                "last_name": "LastName",
                "company": "Department"
            }
        },
    },
    "clause_payment_terms": {
        "name": "Payment Terms and Financial Arrangements",
        "description": "Universal payment clause that handles financial terms across all contract types with context-aware content.",
        "connector_id": "stripe_connector",
        "redirect_to_system": True,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {
            "operation": "CreatePaymentIntent",
            "field_mapping": {
                "contract_value": "Amount",
                "payment_description": "Description",
                "currency": "Currency",
                "customer_email": "ReceiptEmail"
            }
        },
    },
    "clause_governing_law": {
        "name": "Governing Law and Jurisdiction",
        "description": "Universal governing law clause that specifies legal framework across all contract types with context-aware content.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {
            "operation": None,
            "field_mapping": {}
        },
    },
    "clause_non_confidential_exceptions": {
        "name": "Non‑Confidential Information Exceptions",
        "description": "Defines exceptions where information is not Confidential (prior knowledge, public, rightfully obtained, independently developed, authorized disclosures).",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_third_party_disclosure": {
        "name": "Disclosure to Third Parties and Title",
        "description": "Limits disclosure to third parties to need‑to‑know under equal or greater confidentiality; reserves title in Disclosing Party; improvements belong to Disclosing Party.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_internal_use_and_compelled": {
        "name": "Internal Use and Compelled Disclosure",
        "description": "Restricts internal circulation to what’s necessary; allows compelled disclosure with prompt notice and cooperation; compliance permitted when legally required.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_internal_monitoring": {
        "name": "Internal Monitoring and Safeguards",
        "description": "Receiving Party will implement protections at least as strong as for its own information; notify promptly of unauthorized use or disclosure.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_return_or_destruction": {
        "name": "Return or Destruction of Confidential Information",
        "description": "Upon demand or end of purpose, destroy or return all Confidential Information and certify destruction.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_notice_of_breach": {
        "name": "Notice of Breach and Cooperation",
        "description": "Immediate notice of any unauthorized use or disclosure and cooperation to regain possession and prevent further misuse.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_no_license": {
        "name": "No License",
        "description": "No license is granted or implied under trademarks, patents, copyrights, or other IP by disclosure of Confidential Information.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_no_warranty": {
        "name": "No Warranty on Confidential Information",
        "description": "Confidential Information is provided as‑is with no warranties and without assurances of non‑infringement.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_independent_development": {
        "name": "Independent Development",
        "description": "Receiving Party may independently develop or receive similar information without violating this Agreement.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_nda_term_and_survival": {
        "name": "Term, Termination, and Survival",
        "description": "Agreement governs disclosures until terminated by notice; confidentiality survives 3 years (5 years for source code) or as otherwise stated.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_injunctive_relief": {
        "name": "Injunctive Relief",
        "description": "Acknowledges that injunctive relief is appropriate for breach or threatened breach.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_assignment_and_successors": {
        "name": "Assignment and Successors",
        "description": "Agreement is personal and non‑assignable without consent; binds successors, assigns, and designees.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_attorneys_fees": {
        "name": "Attorneys’ Fees",
        "description": "In litigation regarding this Agreement, the non‑prevailing Party pays the prevailing Party’s reasonable attorneys’ fees and expenses.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_language": {
        "name": "Language",
        "description": "Agreement and related documentation will be in the English language.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {"operation": None, "field_mapping": {}}
    },
    "clause_termination_conditions": {
        "name": "Termination Conditions and Procedures",
        "description": "Universal termination clause that defines exit conditions across all contract types with context-aware content.",
        "connector_id": None,
        "redirect_to_system": False,
        "content_type": "clause_information",
        "is_signature_clause": False,
        "mapping_rules": {
            "operation": None,
            "field_mapping": {}
        },
    },
    "clause_renewal": {
        "name": "Contract Renewal and Extension Terms",
        "description": "Universal renewal clause that defines renewal terms, conditions, and procedures across all contract types with automated scheduling capabilities.",
        "connector_id": "renewal_automation",
        "redirect_to_system": True,
        "content_type": "renewal_information",
        "is_signature_clause": False,
        "mapping_rules": {
            "operation": "schedule_renewal",
            "field_mapping": {
                "expiration_date": "contract_end_date",
                "renewal_frequency": "renewal_period",
                "notice_period": "renewal_notice_days",
                "auto_renewal": "automatic_renewal_flag",
                "renewal_terms": "renewal_conditions"
            }
        },
    }
}

# Utility functions for managing the master clause library
def get_clause_by_id(clause_id: str):
    """Get a clause definition from the master library"""
    return MASTER_CLAUSES.get(clause_id)

def get_clauses_by_category(category: str):
    """Get all clauses that belong to a specific category"""
    category_clauses = {}
    for clause_id, clause_data in MASTER_CLAUSES.items():
        if clause_id.startswith(f"clause_{category}"):
            category_clauses[clause_id] = clause_data
    return category_clauses

def get_universal_clauses():
    """Get all universal clauses that can be used across multiple taxonomies"""
    return MASTER_CLAUSES  # All clauses are now universal

def get_clause_content_for_taxonomy(clause_id: str, taxonomy_id: str):
    """Get the appropriate content template for a clause based on taxonomy"""
    # Get taxonomy to find content templates
    taxonomy = None
    for t in sample_data["taxonomies"]:
        if t["id"] == taxonomy_id:
            taxonomy = t
            break
    
    if taxonomy and "content_templates" in taxonomy:
        return taxonomy["content_templates"].get(clause_id, "")
    
    # Fallback to clause description
    clause = MASTER_CLAUSES.get(clause_id)
    return clause["description"] if clause else ""

def generate_sample_contract_data(taxonomy_type: str):
    """Generate sample contract data for testing template-based creation"""
    sample_data = {
        "master_service_agreement": {
            "contract_title": "Master Service Agreement",
            "parties": {
                "party_1": {
                    "name": "KR Elixir, Inc.",
                    "role": "KRE",
                    "address": "3568 Old Milton Pkwy, Alpharetta, GA 30005",
                    "contact": "accounts@krelixir.com"
                },
                "party_2": {
                    "name": "Contractor Company",
                    "role": "Contractor",
                    "address": "[Contractor Address]",
                    "contact": "[Contractor Contact]"
                }
            },
            "contract_terms": {
                "effective_date": "August 16, 2023",
                "expiration_date": "",
                "renewal_terms": "",
                "termination_conditions": "KRE may terminate anytime; Contractor with two weeks’ notice"
            }
        },
        "house_rental": {
            "contract_title": "Residential Lease Agreement",
            "parties": {
                "party_1": {
                    "name": "John Smith",
                    "role": "Landlord",
                    "address": "123 Main St, Anytown, ST 12345",
                    "contact": "john.smith@email.com, (555) 123-4567"
                },
                "party_2": {
                    "name": "Jane Doe",
                    "role": "Tenant",
                    "address": "456 Oak Ave, Anytown, ST 12345",
                    "contact": "jane.doe@email.com, (555) 987-6543"
                }
            },
            "contract_terms": {
                "effective_date": "January 1, 2024",
                "expiration_date": "December 31, 2024",
                "renewal_terms": "Automatic renewal for 12 months unless 30 days notice given",
                "termination_conditions": "Either party may terminate with 30 days written notice"
            }
        },
        "service_agreement": {
            "contract_title": "Software Development Services Agreement",
            "parties": {
                "party_1": {
                    "name": "TechCorp Solutions",
                    "role": "Service Provider",
                    "address": "789 Business Blvd, Tech City, TC 54321",
                    "contact": "contact@techcorp.com, (555) 456-7890"
                },
                "party_2": {
                    "name": "Global Retail Corp",
                    "role": "Client",
                    "address": "321 Commerce St, Retail City, RC 67890",
                    "contact": "procurement@globalretail.com, (555) 234-5678"
                }
            },
            "contract_terms": {
                "effective_date": "March 1, 2024",
                "expiration_date": "August 31, 2024",
                "renewal_terms": "Renewable for additional 6-month periods by mutual agreement",
                "termination_conditions": "Either party may terminate with 60 days written notice"
            }
        },
        "sales_agreement": {
            "contract_title": "Product Sales Agreement",
            "parties": {
                "party_1": {
                    "name": "Manufacturing Inc",
                    "role": "Seller",
                    "address": "555 Industrial Way, Factory City, FC 11111",
                    "contact": "sales@manufacturing.com, (555) 345-6789"
                },
                "party_2": {
                    "name": "Retail Chain LLC",
                    "role": "Buyer",
                    "address": "777 Store Street, Retail Town, RT 22222",
                    "contact": "purchasing@retailchain.com, (555) 456-7890"
                }
            },
            "contract_terms": {
                "effective_date": "February 15, 2024",
                "expiration_date": "February 14, 2025",
                "renewal_terms": "Annual renewal with price adjustment based on market conditions",
                "termination_conditions": "Either party may terminate with 90 days written notice"
            }
        },
        "nda": {
            "contract_title": "Mutual Non-Disclosure Agreement",
            "parties": {
                "party_1": {
                    "name": "Innovation Labs",
                    "role": "Disclosing Party",
                    "address": "999 Research Drive, Innovation City, IC 33333",
                    "contact": "legal@innovationlabs.com, (555) 567-8901"
                },
                "party_2": {
                    "name": "Partner Corp",
                    "role": "Receiving Party",
                    "address": "111 Partnership Ave, Partner City, PC 44444",
                    "contact": "legal@partnercorp.com, (555) 678-9012"
                }
            },
            "contract_terms": {
                "effective_date": "April 1, 2024",
                "expiration_date": "March 31, 2025",
                "renewal_terms": "Automatic renewal for 12-month periods unless terminated",
                "termination_conditions": "Either party may terminate with 30 days written notice"
            }
        }
    }
    
    return sample_data.get(taxonomy_type, {
        "contract_title": f"{taxonomy_type.replace('_', ' ').title()} Agreement",
        "parties": {
            "party_1": {"name": "", "role": "", "address": "", "contact": ""},
            "party_2": {"name": "", "role": "", "address": "", "contact": ""}
        },
        "contract_terms": {
            "effective_date": "",
            "expiration_date": "",
            "renewal_terms": "",
            "termination_conditions": ""
        }
    })

def validate_taxonomy_clauses(taxonomy_clause_ids: list):
    """Validate that all clause IDs in a taxonomy exist in the master library"""
    missing_clauses = []
    for clause_id in taxonomy_clause_ids:
        if clause_id not in MASTER_CLAUSES:
            missing_clauses.append(clause_id)
    
    if missing_clauses:
        print(f"⚠️  Warning: Missing clauses in taxonomy: {missing_clauses}")
        return False
    return True

def print_master_clause_summary():
    """Print a summary of the universal clause library"""
    print("\n📋 UNIVERSAL CLAUSE LIBRARY SUMMARY:")
    print("=" * 50)
    
    total_clauses = len(MASTER_CLAUSES)
    print(f"Total Universal Clauses: {total_clauses}")
    print(f"Supported Contract Types: 4 (Sales, NDA, House Rental, Service)")
    
    print(f"\nUNIVERSAL CLAUSE TYPES:")
    for clause_id, clause_data in MASTER_CLAUSES.items():
        connector_info = f" → {clause_data['connector_id']}" if clause_data['connector_id'] else " → Static Content"
        print(f"  • {clause_id}{connector_info}")
        print(f"    {clause_data['description']}")
    
    print(f"\nCLAUSE DISTRIBUTION BY TAXONOMY:")
    taxonomy_clause_counts = {}
    for taxonomy in sample_data["taxonomies"]:
        taxonomy_name = taxonomy["name"]
        clause_count = len(taxonomy["clause_ids"])
        taxonomy_clause_counts[taxonomy_name] = clause_count
        print(f"  • {taxonomy_name}: {clause_count} clauses")
    
    print(f"\nCONTENT TEMPLATES:")
    for taxonomy in sample_data["taxonomies"]:
        if "content_templates" in taxonomy:
            print(f"  • {taxonomy['name']} ({taxonomy['taxonomy_type']}):")
            for clause_id, template in taxonomy["content_templates"].items():
                print(f"    - {clause_id}: {template[:50]}...")
    
    print("\n" + "=" * 50)

sample_data = {
    "taxonomies": [
        {
            "id": "taxonomy_supplier_service_agreement",
            "name": "Supplier Service Agreement",
            "description": "Equifax Supplier Services Agreement (LRD April 2022) with sections for engagement, term, termination, services, payment, proprietary rights, confidentiality, warranties, indemnification, liability limits, relationship, security, assignment, and miscellaneous.",
            "clause_ids": [
                "clause_purpose",
                "clause_engagement_and_po",
                "clause_duration",
                "clause_termination_conditions",
                "clause_terms",
                "clause_scope",
                "clause_time_records",
                "clause_payment_terms",
                "clause_pass_through_billing",
                "clause_expense_reimbursement",
                "clause_policy_compliance",
                "clause_background_checks",
                "clause_ip_assignment_deliverables",
                "clause_confidential_information",
                "clause_supplier_warranties",
                "clause_indemnification",
                "clause_limitation_of_liability",
                "clause_relationship_of_parties",
                "clause_on_site_security",
                "clause_audit_rights",
                "clause_assignment_subcontracting",
                "clause_insurance_requirements",
                "clause_supplier_diversity",
                "clause_governing_law",
                "clause_notices",
                "clause_entire_agreement"
            ],
            "taxonomy_type": "supplier_service_agreement",
            "content_templates": {
                "clause_purpose": "Engagement: Supplier will provide Services at mutually agreed rates under this Agreement and any Schedules or Statements of Work (SOWs).",
                "clause_engagement_and_po": "Engagement & SOWs: Services will be described in Schedules or SOWs attached or added by mutual agreement; SOWs become part of the Agreement when signed.",
                "clause_duration": "Term: Commences on Effective Date and continues for three (3) years; remains in effect coterminous with any active SOW. Renewable by mutual written agreement.",
                "clause_termination_conditions": "Termination: Convenience—Equifax may terminate the Agreement or any SOW upon ten (10) business days’ written notice; Cause—either party may terminate for material breach (after notice and cure), IP/confidentiality breach, insolvency/bankruptcy. Post‑termination obligations include survival of proprietary rights, confidentiality, warranties, indemnification; payment for accepted Services; delivery of work‑in‑progress; and cooperation for orderly transition.",
                "clause_terms": "Rights & Obligations: Survival of key provisions; documentation and delivery of work‑in‑progress; cooperation post‑termination.",
                "clause_scope": "Performance of Services: Supplier employees will be appropriately skilled; Equifax may request removal/ replacement; Supplier to ensure continuity and qualified replacements.",
                "clause_time_records": "Timekeeping: Supplier employees submit weekly/monthly timekeeping records to Equifax’s systems by posted cut‑offs; records must detail actual hours and be approved by authorized Equifax personnel; invoices must align; nonconformity may delay or forfeit payment and can be grounds for termination after repeated high‑value errors.",
                "clause_payment_terms": "Payment: Monthly in arrears unless SOW states otherwise; 60‑day payment term (excluding bona fide disputes); USD; PO/requisition required before Services commence; Supplier bears its own expenses unless SOW pre‑approves; expense invoices require prior written approval.",
                "clause_pass_through_billing": "Taxes & Withholding: Supplier assesses applicable Taxes; Equifax pays properly billed Taxes unless tax‑exempt; Supplier responsible for licensing/filings and late‑billed Taxes; refunds remitted to Equifax; Equifax may withhold required taxes and will provide receipts; Supplier provides tax forms (e.g., W‑8BEN‑E).",
                "clause_expense_reimbursement": "Expenses: Only pre‑approved, documented expenses reimbursable as specified in SOWs; Supplier responsible for subcontractor payments and its operating costs.",
                "clause_policy_compliance": "Compliance: Supplier complies with all applicable laws (FLSA, Title VII, FCPA, GLBA, export, privacy, etc.), maintains policies, controls, and training; consumer privacy restrictions and deletion/access cooperation as directed by Equifax.",
                "clause_background_checks": "Security Screening: Drug screening and background checks (identity, criminal, education, SSN, address trace, employment, OFAC). Disqualification criteria per Schedule B; ongoing testing as required.",
                "clause_ip_assignment_deliverables": "Proprietary Rights: Deliverables, Work Product, and property are Equifax property; works made for hire; assignment of rights to Equifax; Supplier grants license to preexisting materials embedded in Deliverables.",
                "clause_confidential_information": "Confidential Information: Mutual obligations; exceptions for public/known/rightfully received/independently developed; compelled disclosure with notice; injunctive relief available.",
                "clause_supplier_warranties": "Warranties: Workmanlike performance; non‑infringement; legal capacity; compliance with laws and privacy; debarment certification; PPACA compliance where applicable.",
                "clause_indemnification": "Indemnification: Mutual indemnities—Supplier covers IP infringement, warranty/legal/security breaches, employment claims, property/personal injury caused by Supplier, willful misconduct; Equifax covers confidentiality breach, willful misconduct.",
                "clause_limitation_of_liability": "Limitation of Liability: No lost profits, incidental, consequential, punitive, or exemplary damages; direct damages capped at amounts paid or payable in prior 18 months (or estimated for first 18 months). Exclusions for confidentiality/security breaches and indemnified claims.",
                "clause_relationship_of_parties": "Independent Contractor: No agency, partnership, or employment; Supplier employees are Supplier’s responsibility; Supplier provides tools and complies with ACA.",
                "clause_on_site_security": "On‑Site Conduct & Security: Adherence to Equifax rules; background/drug checks; External Party Security Standard compliance; work within US unless SOW states otherwise; audit cooperation and security questionnaires.",
                "clause_audit_rights": "Audit Rights: Equifax may inspect facilities, records, and interview personnel with prior notice; maintain records three (3) years post‑term; provide performance reviews and progress reporting.",
                "clause_assignment_subcontracting": "Assignment/Subcontracting: Supplier requires consent to assign or subcontract; Equifax may assign to affiliates or acquirer; binds successors and permitted assigns.",
                "clause_insurance_requirements": "Insurance: Maintain CGL, umbrella, auto, workers’ comp, professional/E&O, cyber/privacy, and crime/fidelity per Schedule C; additional insureds and waivers where required; evidence of insurance and notice of cancellation.",
                "clause_supplier_diversity": "Supplier Diversity: Encourage use/reporting of diverse subcontractors; support goals and provide periodic reports as requested; equal opportunity compliance.",
                "clause_governing_law": "Governing Law & Venue: State of Georgia; exclusive jurisdiction and venue in its state or federal courts.",
                "clause_notices": "Notices: Written notices delivered by overnight courier or certified mail to specified addresses; addresses may be updated by notice.",
                "clause_entire_agreement": "Entire Agreement: Includes Schedules; conflicts with SOW resolved per Agreement unless SOW explicitly lists deviations; amendments in writing; non‑waiver; severability; non‑exclusivity."
            }
        },
        {
            "id": "taxonomy_master_service_agreement",
            "name": "Master Service Agreement",
            "description": "KR Elixir MSA covering consulting engagement, invoicing, confidentiality, non-solicitation, liability limits, and termination.",
            "clause_ids": [
                "clause_purpose",
                "clause_scope",
                "clause_engagement_and_po",
                "clause_client_communications",
                "clause_ip_assignment_deliverables",
                "clause_time_records",
                "clause_terms",
                "clause_duration",
                "clause_contact_management",
                "clause_payment_terms",
                "clause_pass_through_billing",
                "clause_expense_reimbursement",
                "clause_background_checks",
                "clause_policy_compliance",
                "clause_exclusivity",
                "clause_confidential_information",
                "clause_representatives_confidentiality",
                "clause_return_of_materials",
                "clause_non_solicitation",
                "clause_non_recruitment",
                "clause_property_responsibility",
                "clause_indemnification",
                "clause_limitation_of_liability",
                "clause_financial_penalties",
                "clause_governing_law",
                "clause_notices",
                "clause_publicity",
                "clause_government_contracts",
                "clause_entire_agreement",
                "clause_termination_conditions"
            ],
            "taxonomy_type": "master_service_agreement",
            "content_templates": {
                "clause_purpose": "Purpose: KR Elixir, Inc. engages Contractor to provide consulting services to KRE’s clients under this Master Service Agreement and subsequent Purchase Orders.",
                "clause_scope": "Scope: Contractor provides consulting services per each PO; roles, start/end dates, rates, deliverables, and milestones are defined in the PO.",
                "clause_engagement_and_po": "Engagement & PO: Engagements will be documented in written Purchase Orders signed by both parties and deemed part of the MSA. If a conflict exists, the PO controls for that engagement.",
                "clause_client_communications": "Client Contact: All client communications (including payment, extensions, acceptance) are conducted solely by KRE unless directed otherwise. Unauthorized communication is a material breach.",
                "clause_ip_assignment_deliverables": "Deliverables & IP: All Deliverables (including inventions, software—source/object code, documentation, processes) developed by Contractor are assigned to KRE or its client. Contractor shall not reuse or license Deliverables.",
                "clause_time_records": "Time Records: Contractor must obtain client approval on weekly time records; submit by Monday 12:00 p.m. to accounts@krelixir.com. Procedures may be updated by KRE and must be followed.",
                "clause_terms": "Key Terms: 1) Client communications to be handled solely by KRE unless directed otherwise. 2) Timekeeping with weekly client‑approved records. 3) Invoicing to accounts@krelixir.com; ACH payments by KRE. 4) Pass‑through billing; no KRE obligation beyond client payment; overpayments recoverable/offset. 5) Expenses require prior approval and documentation. 6) Background/drug tests costs borne by Contractor when required. 7) Compliance with KRE/client policies. 8) Assignment exclusivity to avoid conflicts. 9) Non‑Solicitation/Non‑Recruitment for one year. 10) Property responsibility and indemnification. 11) Liability limitation. 12) Financial penalties for defined violations.",
                "clause_duration": "Term: Effective as of 08/16/2023 and continuing until terminated. Termination: KRE may terminate the Agreement or any PO at any time; Contractor may terminate with two (2) weeks’ notice.",
                "clause_contact_management": "Parties: KR Elixir, Inc. (KRE) and Contractor, including legal names, addresses, tax IDs, and primary contacts for invoicing and notices.",
                "clause_payment_terms": "Invoicing & Payment: Contractor invoices monthly with client‑approved time sheets. ACH payments by KRE.",
                "clause_pass_through_billing": "Pass‑Through Billing: KRE is not obligated to pay for hours/amounts not paid by the client; overpayments are recoverable or offset. Contractor must repay remaining balances within 30 days upon request.",
                "clause_expense_reimbursement": "Expenses: Only pre‑approved expenses with documentation are reimbursable, and only after KRE receives payment from the client.",
                "clause_background_checks": "Pre‑Employment Verification: Background checks/drug tests may be required by client; actual costs borne by Contractor and reimbursed on first invoice.",
                "clause_policy_compliance": "Policies: Contractor must comply with KRE/client policies and submit to drug/alcohol testing per policy.",
                "clause_exclusivity": "Exclusivity: During assignments, Contractor/consultants will not perform services for other vendors/clients that create conflicts; violation may result in immediate termination.",
                "clause_confidential_information": "Confidentiality: Contractor will protect KRE and client Proprietary and Confidential Information, notify of compelled disclosure, and return/destroy materials upon termination.",
                "clause_representatives_confidentiality": "Representatives: Disclosure limited to Representatives with a need‑to‑know who agree to be bound; Contractor is responsible for their compliance.",
                "clause_return_of_materials": "Return of Materials: Upon termination, Contractor will immediately return all KRE/client materials, equipment, and credentials, and all Deliverables.",
                "clause_non_solicitation": "Non‑Solicitation: During the term and for one year after termination, no solicitation/engagement of KRE employees, contractors, suppliers, or customers; potential liquidated damages apply.",
                "clause_non_recruitment": "Non‑Recruitment: No recruiting/retaining of customers’ personnel met through KRE during the engagement and for one year thereafter.",
                "clause_property_responsibility": "Property Responsibility: Contractor is responsible for loss/damage to KRE/client property due to negligence/dishonesty; may be required to replace items at Contractor expense.",
                "clause_indemnification": "Indemnification: Contractor will indemnify KRE, its agents, employees, and clients from claims, damages, and costs arising from Contractor’s intentional conduct or nonperformance.",
                "clause_limitation_of_liability": "Limitation of Liability: No special, indirect, incidental, or consequential damages; aggregate cap limited to fees paid under the applicable PO.",
                "clause_financial_penalties": "Financial Penalties & Termination: Penalties up to 100% for hybrid work non‑compliance, unauthorized client contact, protocol breaches, and failure to relocate; KRE may terminate immediately for severe breaches.",
                "clause_governing_law": "Governing Law & Venue: State of Georgia; exclusive jurisdiction of state or federal courts in Georgia.",
                "clause_notices": "Notices: Written notices to addresses in the preamble; deemed given per specified methods; email requires confirmation and record of transmission.",
                "clause_publicity": "Publicity: No disclosure/advertising of this Agreement or any client work without KRE’s prior written consent.",
                "clause_government_contracts": "Government Contracts: When services relate to government contracts, Contractor shall comply with all applicable laws; required flow‑down clauses are incorporated by reference.",
                "clause_entire_agreement": "Entire Agreement: This MSA and POs are the entire agreement; amendments require written signatures; no waiver by failure to enforce.",
                "clause_termination_conditions": "Termination & Materials: Upon termination of the Agreement or any PO, Contractor will immediately return all KRE/client property and Deliverables; confidentiality, non‑solicitation, IP assignment, and limitation of liability survive."
            }
        },
        {
            "id": "taxonomy_house_rental",
            "name": "House Rental Agreement",
            "description": "Universal residential rental agreement using core universal clauses with rental-specific content templates.",
            "clause_ids": [
                "clause_purpose",
                "clause_scope",
                "clause_terms",
                "clause_duration",
                "clause_contact_management",
                "clause_payment_terms",
                "clause_governing_law",
                "clause_termination_conditions",
                "clause_renewal"
            ],
            "taxonomy_type": "house_rental",
            "content_templates": {
                "clause_purpose": "Purpose: To establish the terms for the rental of [Property Address] from Landlord to Tenant for residential use, including all terms and conditions governing the tenancy relationship.",
                "clause_scope": "Scope: The property includes [Property Details] with [Included Items] such as appliances and fixtures, and [Excluded Items] such as personal belongings. The property is located at [Property Address] and consists of [Property Description].",
                "clause_terms": "Terms: Maintenance [Maintenance Terms], Pet policy [Pet Terms], Guest policy [Guest Terms], Noise restrictions [Noise Terms], and Property care [Care Terms] as specified in this agreement.",
                "clause_duration": "Duration: This lease begins on [Start Date] and ends on [End Date] with [Renewal Options] available. The initial term is [Lease Term] months with automatic renewal unless terminated with proper notice.",
                "clause_contact_management": "Parties: Landlord [Landlord Details] and Tenant(s) [Tenant Details] with contact information including names, addresses, phone numbers, and email addresses for all parties involved.",
                "clause_payment_terms": "Payment: Monthly rent [Rent Amount] due [Due Date] with [Late Fees] for overdue payments and [Security Deposit] required. Payment methods include [Payment Methods] and all payments must be made in [Currency].",
                "clause_governing_law": "Governing Law: This Rental Agreement shall be governed by the laws of [State/Country] and any disputes shall be resolved in the courts of [Jurisdiction].",
                "clause_termination_conditions": "Termination: Either party may terminate with [Notice Period] written notice and [Move-out Requirements] including property inspection, key return, and final cleaning as specified.",
                "clause_renewal": "Renewal: Lease may be renewed for [Renewal Period] with [Notice Period] notice. New rent: [Rent Adjustment] effective [Renewal Date] and updated terms will be provided in writing."
            }
        },
        {
            "id": "taxonomy_simple_service_agreement",
            "name": "Simple Service Agreement",
            "description": "Universal service agreement using core universal clauses with service-specific content templates.",
            "clause_ids": [
                "clause_purpose",
                "clause_scope",
                "clause_terms",
                "clause_duration",
                "clause_contact_management",
                "clause_payment_terms",
                "clause_governing_law",
                "clause_termination_conditions",
                "clause_renewal"
            ],
            "taxonomy_type": "service_agreement",
            "content_templates": {
                "clause_purpose": "Purpose: To define the scope of services to be provided by Service Provider to Client, including deliverables, timelines, and performance standards as outlined in this agreement.",
                "clause_scope": "Scope: Services include [Service Description] with deliverables [Deliverables] and milestones [Milestones]. The work will be performed according to [Service Standards] and completed within [Timeline].",
                "clause_terms": "Terms: Service standards [Service Standards], Quality requirements [Quality Terms], Performance metrics [Performance Terms], and compliance with [Industry Standards] as specified in this agreement.",
                "clause_duration": "Duration: This agreement is effective from [Start Date] to [End Date] with [Extension Terms] available. The initial term is [Service Term] with possible extensions by mutual agreement.",
                "clause_contact_management": "Parties: Service Provider [Provider Details] and Client [Client Details] with contact information including names, addresses, phone numbers, and email addresses for all parties involved.",
                "clause_payment_terms": "Payment: [Service Amount] due [Payment Schedule] with [Milestone Payments] and [Final Payment]. Payment methods include [Payment Methods] and all payments must be made in [Currency].",
                "clause_governing_law": "Governing Law: This Service Agreement shall be governed by the laws of [State/Country] and any disputes shall be resolved in the courts of [Jurisdiction].",
                "clause_termination_conditions": "Termination: Either party may terminate with [Notice Period] written notice and [Transition Requirements] including knowledge transfer, documentation handover, and final deliverables as specified.",
                "clause_renewal": "Renewal: Service agreement renews for [Renewal Period] with [Notice Period] notice. Updated terms include [Service Changes] and [Rate Adjustments] effective [Renewal Date]."
            }
        },
        {
            "id": "taxonomy_sales_agreement",
            "name": "Sales Agreement",
            "description": "Universal sales agreement using core universal clauses with sales-specific content templates.",
            "clause_ids": [
                "clause_purpose",
                "clause_scope",
                "clause_terms",
                "clause_duration",
                "clause_contact_management",
                "clause_payment_terms",
                "clause_governing_law",
                "clause_termination_conditions",
                "clause_renewal"
            ],
            "taxonomy_type": "sales_agreement",
            "content_templates": {
                "clause_purpose": "Purpose: To set forth the terms for the sale of [Goods/Services] from Seller to Buyer, including pricing, delivery, and all terms and conditions governing the transaction.",
                "clause_scope": "Scope: The goods/services covered include [Detailed Description] with specifications [Specs] and quality standards [Quality Standards]. The order includes [Order Details] and excludes [Excluded Items].",
                "clause_terms": "Terms: Delivery [Delivery Terms], Inspection [Inspection Period], Warranties [Warranty Terms], Returns [Return Policy], and Quality assurance [Quality Terms] as specified in this agreement.",
                "clause_duration": "Duration: This agreement commences on [Start Date] and concludes upon [Completion Event] with delivery expected by [Delivery Date] and payment due within [Payment Terms].",
                "clause_contact_management": "Parties: Seller [Seller Details] and Buyer [Buyer Details] with full contact information including names, addresses, phone numbers, and email addresses for all parties involved.",
                "clause_payment_terms": "Payment: [Total Amount] due [Payment Schedule] with [Payment Methods] accepted. Payment terms include [Payment Terms] and all amounts must be paid in [Currency].",
                "clause_governing_law": "Governing Law: This Sales Agreement shall be governed by the laws of [State/Country] and any disputes shall be resolved in the courts of [Jurisdiction].",
                "clause_termination_conditions": "Termination: Either party may terminate with [Notice Period] written notice and [Termination Consequences] including return of goods, refund of payments, and final settlement as specified.",
                "clause_renewal": "Renewal: This agreement may be renewed for [Renewal Period] upon [Notice Period] written notice. Renewal terms include [Price Adjustment] and [Term Modifications] effective [Renewal Date]."
            }
        },
        {
            "id": "taxonomy_nda",
            "name": "Non-Disclosure Agreement (NDA)",
            "description": "Mutual NDA with comprehensive confidentiality, exceptions, compelled disclosure, return, injunctive relief, and Georgia governing law.",
            "clause_ids": [
                "clause_purpose",
                "clause_confidential_information",
                "clause_duration",
                "clause_terms",
                "clause_contact_management",
                "clause_payment_terms",
                "clause_governing_law",
                "clause_termination_conditions",
                "clause_renewal"
            ],
            "taxonomy_type": "nda",
            "content_templates": {
                "clause_purpose": "Purpose: To establish confidentiality obligations for [Business Purpose] between Disclosing Party and Receiving Party, ensuring protection of sensitive information and trade secrets.",
                "clause_confidential_information": "Confidential Information: Business plans, financial data, intellectual property, prototypes, and strategic information including [Specific Information Types] that may be disclosed during [Business Purpose].",
                "clause_duration": "",
                "clause_terms": "",
                "clause_contact_management": "",
                "clause_payment_terms": "",
                "clause_governing_law": "Governing Law & Venue: State of Georgia, USA; exclusive jurisdiction in its courts.",
                "clause_termination_conditions": "",
                "clause_renewal": ""
            }
        }
    ],
    "connectors": [
        {
            "id": "salesforce_connector",
            "name": "Salesforce",
            "type": "salesforce",
            "endpoint": connector_endpoints.get("salesforce", {}).get("endpoint", "https://REGION-CONNECTOR-ID-CONNECTION-ID.integrationconnectors.googleapis.com/v1/projects/PROJECT_ID/locations/REGION/connections/CONNECTION_ID/entities/Contact"),
            "connection_id": connector_endpoints.get("salesforce", {}).get("connection_id", "your-salesforce-connection-id"),
            "headers": common_headers,
            "operations": ["CreateContact", "UpdateContact", "GetContact", "ListContacts", "DeleteContact"],
            "field_mappings": {
                "email": "Email",
                "company": "Company",
                "contract_value": "Amount",
                "contract_type": "Type",
                "first_name": "FirstName",
                "last_name": "LastName",
                "mobile_phone": "MobilePhone",
                "external_id": "External_Id__c"
            },
            "schemas": {
                "CreateContact": {
                    "llm_prompt": "You are creating a Salesforce Contact record. Extract relevant contact information from the clause content including name, email, phone, address, and company details. Focus on identifying the primary contact person for this contract. Use FirstName and LastName fields instead of Name (which is read-only). Sanitize all personal information before mapping.",
                    "content_type": "clause_information",
                    "available_fields": {
                        "Name": {"type": "string", "description": "Contact name (required)"},
                        "Email": {"type": "string", "description": "Contact email address", "nullable": True},
                        "FirstName": {"type": "string", "description": "First name", "nullable": True},
                        "LastName": {"type": "string", "description": "Last name", "nullable": True},
                        "MobilePhone": {"type": "string", "description": "Mobile phone number", "nullable": True},
                        "Phone": {"type": "string", "description": "Business phone", "nullable": True},
                        "HomePhone": {"type": "string", "description": "Home phone", "nullable": True},
                        "Fax": {"type": "string", "description": "Business fax", "nullable": True},
                        "Title": {"type": "string", "description": "Contact title", "nullable": True},
                        "Department": {"type": "string", "description": "Department", "nullable": True},
                        "Description": {"type": "string", "description": "Contact description", "nullable": True},
                        "Salutation": {"type": "string", "description": "Salutation", "nullable": True},
                        "LeadSource": {"type": "string", "description": "Lead source", "nullable": True},
                        "Birthdate": {"type": "string", "description": "Birthdate", "nullable": True},
                        "MailingStreet": {"type": "string", "description": "Mailing street", "nullable": True},
                        "MailingCity": {"type": "string", "description": "Mailing city", "nullable": True},
                        "MailingState": {"type": "string", "description": "Mailing state", "nullable": True},
                        "MailingPostalCode": {"type": "string", "description": "Mailing postal code", "nullable": True},
                        "MailingCountry": {"type": "string", "description": "Mailing country", "nullable": True},
                        "OtherStreet": {"type": "string", "description": "Other street", "nullable": True},
                        "OtherCity": {"type": "string", "description": "Other city", "nullable": True},
                        "OtherState": {"type": "string", "description": "Other state", "nullable": True},
                        "OtherPostalCode": {"type": "string", "description": "Other postal code", "nullable": True},
                        "OtherCountry": {"type": "string", "description": "Other country", "nullable": True},
                        "AssistantName": {"type": "string", "description": "Assistant's name", "nullable": True},
                        "AssistantPhone": {"type": "string", "description": "Assistant phone", "nullable": True},
                        "ReportsToId": {"type": "string", "description": "Reports to ID", "nullable": True},
                        "AccountId": {"type": "string", "description": "Account ID", "nullable": True},
                        "OwnerId": {"type": "string", "description": "Owner ID", "nullable": True},
                        "IndividualId": {"type": "string", "description": "Individual ID", "nullable": True},
                        "MasterRecordId": {"type": "string", "description": "Master record ID", "nullable": True},
                        "Jigsaw": {"type": "string", "description": "Data.com key", "nullable": True},
                        "JigsawContactId": {"type": "string", "description": "Jigsaw contact ID", "nullable": True},
                        "CleanStatus": {"type": "string", "description": "Clean status", "nullable": True},
                        "Level__c": {"type": "string", "description": "Level", "nullable": True},
                        "Languages__c": {"type": "string", "description": "Languages", "nullable": True},
                        "IsEmailBounced": {"type": "boolean", "description": "Is email bounced"},
                        "IsDeleted": {"type": "boolean", "description": "Deleted"},
                        "IsPriorityRecord": {"type": "boolean", "description": "Important"},
                        "MailingLatitude": {"type": "number", "description": "Mailing latitude", "nullable": True},
                        "MailingLongitude": {"type": "number", "description": "Mailing longitude", "nullable": True},
                        "MailingGeocodeAccuracy": {"type": "string", "description": "Mailing geocode accuracy", "nullable": True},
                        "OtherLatitude": {"type": "number", "description": "Other latitude", "nullable": True},
                        "OtherLongitude": {"type": "number", "description": "Other longitude", "nullable": True},
                        "OtherGeocodeAccuracy": {"type": "string", "description": "Other geocode accuracy", "nullable": True},
                        "MailingStateCode": {"type": "string", "description": "Mailing state code", "nullable": True},
                        "MailingCountryCode": {"type": "string", "description": "Mailing country code", "nullable": True},
                        "OtherStateCode": {"type": "string", "description": "Other state code", "nullable": True},
                        "OtherCountryCode": {"type": "string", "description": "Other country code", "nullable": True},
                        "ContactSource": {"type": "string", "description": "Creation source", "nullable": True},
                        "PhotoUrl": {"type": "string", "description": "Photo URL", "nullable": True},
                        "EmailBouncedDate": {"type": "string", "description": "Email bounced date", "nullable": True},
                        "EmailBouncedReason": {"type": "string", "description": "Email bounced reason", "nullable": True},
                        "LastViewedDate": {"type": "string", "description": "Last viewed date", "nullable": True},
                        "LastReferencedDate": {"type": "string", "description": "Last referenced date", "nullable": True},
                        "LastActivityDate": {"type": "string", "description": "Last activity date", "nullable": True},
                        "LastCURequestDate": {"type": "string", "description": "Last stay-in-touch request date", "nullable": True},
                        "LastCUUpdateDate": {"type": "string", "description": "Last stay-in-touch save date", "nullable": True},
                        "CreatedDate": {"type": "string", "description": "Created date"},
                        "LastModifiedDate": {"type": "string", "description": "Last modified date", "nullable": True},
                        "SystemModstamp": {"type": "string", "description": "System modstamp"},
                        "CreatedById": {"type": "string", "description": "Created by ID"},
                        "LastModifiedById": {"type": "string", "description": "Last modified by ID", "nullable": True},
                        "Id": {"type": "string", "description": "Contact ID"}
                    },
                    "example_payload": {
                        "Email": "procurement@globalretail.com",
                        "FirstName": "Sarah",
                        "LastName": "Johnson",
                        "Title": "Director of Information Technology",
                        "Department": "Information Technology",
                        "Phone": "(212) 555-0456",
                        "MobilePhone": "(212) 555-0457",
                        "MailingStreet": "5678 Commerce Plaza",
                        "MailingCity": "New York",
                        "MailingState": "New York",
                        "MailingPostalCode": "10001",
                        "MailingCountry": "United States",
                        "Description": "Software Development Services Agreement - Global Retail Corp - E-commerce Platform Development Project"
                    },
                    "transformation_rules": {
                        "general_guidance": "Always use valid Salesforce picklist values for address fields. When in doubt, prefer full country and state names as they appear in Salesforce UI. Avoid abbreviations unless explicitly allowed. Double-check all address and picklist fields for compliance with Salesforce requirements.",
                        "extract_contact_info": "Extract primary contact person details from contract clauses",
                        "sanitize_personal_data": "Replace real names, emails, and phone numbers with generic values",
                        "map_company_info": "Include company name and address from contract context",
                        "validate_required_fields": "Ensure FirstName and LastName are provided",
                        "validate_country_state": "ALWAYS use 'United States' for MailingCountry (never 'USA'). ALWAYS use full state names like 'New York' for MailingState (never abbreviations like 'NY')",
                        "country_state_mapping": "Map country/state values: 'USA'→'United States', 'NY'→'New York', 'CA'→'California', 'TX'→'Texas'",
                    }
                }
            },
            "status": "active"
        },
        {
            "id": "docusign_connector",
            "name": "DocuSign",
            "type": "docusign",
            "endpoint": connector_endpoints.get("docusign", {}).get("endpoint", "https://integrationconnectors.googleapis.com/v1/projects/PROJECT_ID/locations/REGION/connections/CONNECTION_ID/actions/CreateAndSendEnvelope:execute"),
            "connection_id": connector_endpoints.get("docusign", {}).get("connection_id", "your-docusign-connection-id"),
            "headers": common_headers,
            "operations": ["CreateAndSendEnvelope", "GetEnvelope", "ListEnvelopes", "UpdateEnvelope", "DeleteEnvelope"],
            "field_mappings": {
                "Status": "Status",
                "EmailSubject": "EmailSubject",
                "FileName": "FileName",
                "ContentBytes": "ContentBytes",
                "SignersEmail": "SignersEmail",
                "SignersName": "SignersName",
                "SignersRecipientId": "SignersRecipientId",
                "DocumentId": "DocumentId"
            },
            "schemas": {
                "CreateAndSendEnvelope": {
                    "llm_prompt": "You are creating a DocuSign envelope for document signing. This operation requires the full PDF document content in base64 format. The ContentBytes field must contain the actual base64-encoded PDF data, not placeholder text. Extract signature requirements and signer information from the clause content. Use the original PDF file for the document content.",
                    "content_type": "full_file_content",
                    "required_fields": ["FileName", "ContentBytes"],
                    "available_fields": {
                        "FileName": {"type": "string", "description": "Document name with extension (required)"},
                        "ContentBytes": {"type": "string", "description": "Base64-encoded PDF content (required when HasBytes is true)"},
                        "Status": {"type": "string", "description": "Set to 'sent' to send envelope, 'created' for draft", "default": "sent"},
                        "EmailSubject": {"type": "string", "description": "Email subject for the envelope", "default": "Please sign this document"},
                        "SignersEmail": {"type": "string", "description": "Email of document signers", "default": "jane@example.com"},
                        "SignersName": {"type": "string", "description": "Name of document signers", "default": "Jane Doe"},
                        "SignersRecipientId": {"type": "string", "description": "Signer recipient ID", "default": "1"},
                        "DocumentId": {"type": "string", "description": "ID for the document", "default": "1"},
                        "HasBytes": {"type": "boolean", "description": "Whether to upload content as bytes", "default": False},
                        "CcEmail": {"type": "string", "description": "Email of CC recipients"},
                        "CcName": {"type": "string", "description": "Name of CC recipients"},
                        "CcRecipientId": {"type": "string", "description": "CC recipient ID"},
                        "SignersRoutingOrder": {"type": "string", "description": "Routing order of signers"},
                        "CcRoutingOrder": {"type": "string", "description": "CC routing order"},
                        "Content": {"type": "string", "description": "Content field (use ContentBytes when HasBytes is true)"},
                        "DocumentsAggregate": {"type": "string", "description": "Documents aggregate"},
                        "SignersAggregate": {"type": "string", "description": "Signers aggregate"},
                        "CarbonCopiesAggregate": {"type": "string", "description": "Carbon copies aggregate"},
                        "CustomFieldAggregate": {"type": "string", "description": "Custom field aggregate"}
                    },
                    "example_payload": {
                        "FileName": "software_development_services_agreement.pdf",
                        "ContentBytes": "<BASE64_PDF_CONTENT>",
                        "Status": "sent",
                        "EmailSubject": "Please sign the Software Development Services Agreement - Global Retail Corp",
                        "SignersEmail": "procurement@globalretail.com",
                        "SignersName": "Sarah Johnson",
                        "SignersRecipientId": "1",
                        "DocumentId": "1",
                        "HasBytes": True
                    },
                    "transformation_rules": {
                        "use_full_pdf": "Always use the complete PDF document for DocuSign operations",
                        "extract_signer_info": "Extract signer name and email from contract clauses",
                        "validate_pdf_content": "Ensure ContentBytes contains valid base64 PDF data",
                        "set_envelope_status": "Set Status to 'sent' to immediately send the envelope"
                    }
                },
                "GetEnvelope": {
                    "required_fields": ["EnvelopeId"],
                    "available_fields": {
                        "EnvelopeId": {"type": "string", "description": "ID of the envelope to retrieve (required)"}
                    },
                    "example_payload": {
                        "EnvelopeId": "envelope_123"
                    }
                },
                "ListEnvelopes": {
                    "required_fields": [],
                    "available_fields": {
                        "FromDate": {"type": "string", "description": "Filter envelopes from this date"},
                        "ToDate": {"type": "string", "description": "Filter envelopes to this date"},
                        "Status": {"type": "string", "description": "Filter by envelope status"}
                    },
                    "example_payload": {
                        "FromDate": "2024-01-01",
                        "Status": "sent"
                    }
                }
            },
            "status": "active"
        },
        {
            "id": "stripe_connector",
            "name": "Stripe",
            "type": "stripe",
            "endpoint": connector_endpoints.get("stripe", {}).get("endpoint", "https://REGION-CONNECTOR-ID-CONNECTION-ID.integrationconnectors.googleapis.com/v1/projects/PROJECT_ID/locations/REGION/connections/CONNECTION_ID/entities/PaymentIntent"),
            "connection_id": connector_endpoints.get("stripe", {}).get("connection_id", "your-stripe-connection-id"),
            "headers": common_headers,
            "operations": ["CreatePaymentIntent", "UpdatePaymentIntent", "GetPaymentIntent", "ListPaymentIntents", "DeletePaymentIntent"],
            "field_mappings": {
                "amount": "Amount",
                "currency": "Currency",
                "customer_email": "receipt_email",
                "description": "description",
                "payment_method": "PaymentMethod",
                "payment_intent_id": "PaymentIntentId",
                "customer_id": "CustomerId",
                "payment_method_id": "PaymentMethodId",
                "invoice_id": "InvoiceId",
                "quote_id": "QuoteId",
                "return_url": "ReturnUrl"
            },
            "schemas": {
                "CreatePaymentIntent": {
                    "llm_prompt": "You are creating a Stripe Payment Intent for contract payment processing. Extract payment amount, currency, and payment terms from the clause content. Focus on identifying the total contract value and payment schedule. Sanitize financial data before mapping.",
                    "content_type": "clause_information",
                    "required_fields": ["Amount"],
                    "available_fields": {
                        "Amount": {"type": "integer", "description": "Amount in cents (required)"},
                        "Currency": {"type": "string", "description": "Currency code", "default": "usd"},
                        "Description": {"type": "string", "description": "Description of the payment"},
                        "ReceiptEmail": {"type": "string", "description": "Email for receipt"},
                        "CaptureMethod": {"type": "string", "description": "Capture method (automatic or manual)", "default": "automatic"},
                        "Customer": {"type": "string", "description": "Customer ID"},
                        "PaymentMethod": {"type": "string", "description": "Payment method ID"},
                        "SetupFutureUsage": {"type": "string", "description": "Setup future usage"}
                    },
                    "example_payload": {
                        "Amount": 12500000,
                        "Currency": "usd",
                        "Description": "Payment for Software Development Services Agreement - E-commerce Platform Development",
                        "ReceiptEmail": "procurement@globalretail.com",
                        "CaptureMethod": "automatic",
                    },
                    "transformation_rules": {
                        "extract_payment_amount": "Extract total contract value from payment terms clause",
                        "convert_to_cents": "Convert dollar amounts to cents for Stripe API",
                        "sanitize_financial_data": "Use generic amounts for testing (e.g., 1000000 for $10,000)",
                        "map_payment_terms": "Include payment description and terms from contract"
                    }
                }
            },
            "status": "active"
        },
        {
            "id": "renewal_automation",
            "name": "Contract Renewal Automation",
            "type": "renewal_automation",
            "endpoint": "internal://renewal-automation-service",
            "connection_id": "renewal_automation_internal",
            "headers": {
                "Content-Type": "application/json",
                "X-Service-Type": "internal"
            },
            "operations": ["ScheduleRenewal", "UpdateRenewalStatus", "ExecuteRenewal", "GetRenewalStatus"],
            "field_mappings": {
                "contract_id": "contract_id",
                "expiration_date": "expiration_date",
                "renewal_frequency": "renewal_frequency",
                "notice_period": "notice_period_days",
                "auto_renewal": "auto_renewal",
                "parties": "contract_parties",
                "renewal_terms": "renewal_terms",
                "required_signatures": "required_signatures"
            },
            "schemas": {
                "ScheduleRenewal": {
                    "type": "object",
                    "properties": {
                        "contract_id": {"type": "string", "description": "Unique contract identifier"},
                        "expiration_date": {"type": "string", "format": "date", "description": "Contract expiration date"},
                        "renewal_frequency": {"type": "string", "description": "Renewal frequency (annual, monthly, etc.)"},
                        "notice_period_days": {"type": "integer", "description": "Notice period in days"},
                        "auto_renewal": {"type": "boolean", "description": "Whether contract auto-renews"},
                        "parties": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "name": {"type": "string"},
                                    "email": {"type": "string", "format": "email"},
                                    "role": {"type": "string"}
                                }
                            }
                        },
                        "renewal_terms": {"type": "object", "description": "Renewal terms and conditions"},
                        "required_signatures": {"type": "array", "items": {"type": "string"}}
                    },
                    "required": ["contract_id", "expiration_date"]
                },
                "UpdateRenewalStatus": {
                    "type": "object",
                    "properties": {
                        "contract_id": {"type": "string"},
                        "status": {"type": "string", "enum": ["scheduled", "awaiting_signatures", "in_progress", "completed", "failed"]},
                        "docusign_envelope_id": {"type": "string"},
                        "completion_percentage": {"type": "number", "minimum": 0, "maximum": 100}
                    },
                    "required": ["contract_id", "status"]
                }
            },
            "ai_instructions": {
                "extraction_prompts": {
                    "identify_renewal_clause": "Identify contract renewal, extension, or automatic renewal clauses",
                    "extract_expiration_date": "Extract contract end date, expiration date, or term completion date",
                    "extract_renewal_frequency": "Extract renewal period (annual, monthly, quarterly, etc.)",
                    "extract_notice_period": "Extract required notice period for renewal or termination",
                    "extract_parties": "Extract all contract parties with contact information",
                    "extract_renewal_terms": "Extract specific renewal terms, price adjustments, or modifications"
                },
                "transformation_prompts": {
                    "schedule_renewal_automation": "Set up automated renewal scheduling based on extracted terms",
                    "create_reminder_schedule": "Create intelligent reminder schedule based on notice period",
                    "generate_renewal_document": "Generate renewal document using AI based on original contract terms",
                    "validate_renewal_data": "Validate extracted renewal information for completeness and accuracy"
                }
            },
            "status": "active"
        }
    ],
    "clauses": [
        # Build clauses dynamically from master library
        *[{"id": clause_id, **clause_data} for clause_id, clause_data in MASTER_CLAUSES.items()]
    ]
}

async def main():
    print("Starting bulk load with Universal Clause Types System...")
    
    # Print universal clause library summary
    print_master_clause_summary()
    
    # Debug environment variables
    print(f"🔍 GOOGLE_APPLICATION_CREDENTIALS: {os.getenv('GOOGLE_APPLICATION_CREDENTIALS', 'NOT_SET')}")
    print(f"🔍 GOOGLE_CLOUD_PROJECT: {os.getenv('GOOGLE_CLOUD_PROJECT', 'NOT_SET')}")
    print(f"🔍 GOOGLE_CLOUD_REGION: {os.getenv('GOOGLE_CLOUD_REGION', 'NOT_SET')}")
    
    # Check if we're in test mode
    test_mode = os.getenv('TEST_MODE', 'false').lower() == 'true'
    
    if test_mode:
        print("🧪 Running in TEST MODE - no Firestore connection required")
        print("📋 Sample data structure:")
        print(json.dumps(sample_data, indent=2)[:2000] + "...")
        print("\n✅ Test mode complete. Set up credentials to load to Firestore.")
        return
    
    try:
        # Test Firestore connection first
        print("Testing Firestore connection...")
        test_entity = get_entity("connectors", "test")
        print("✅ Firestore connection successful")
        
        # Validate all taxonomy clause references
        print("🔍 Validating taxonomy clause references...")
        for taxonomy in sample_data["taxonomies"]:
            if not validate_taxonomy_clauses(taxonomy["clause_ids"]):
                print(f"❌ Taxonomy {taxonomy['id']} has invalid clause references")
                return
        print("✅ All taxonomy clause references are valid")
        
        # Load connectors if not already present
        for connector in sample_data["connectors"]:
            if not get_entity("connectors", connector["id"]):
                print(f"Creating connector: {connector['id']}")
                await create_entity("connectors", connector)
            else:
                print(f"Connector already exists: {connector['id']}")

        # Load clauses if not already present
        for clause in sample_data["clauses"]:
            if not get_entity("clauses", clause["id"]):
                print(f"Creating clause: {clause['id']}")
                await create_entity("clauses", clause)
            else:
                print(f"Clause already exists: {clause['id']}")

        # Load taxonomies if not already present
        for taxonomy in sample_data["taxonomies"]:
            if not get_entity("taxonomies", taxonomy["id"]):
                print(f"Creating taxonomy: {taxonomy['id']}")
                await create_entity("taxonomies", taxonomy)
            else:
                print(f"Taxonomy already exists: {taxonomy['id']}")

        print("✅ Bulk load complete with GCP Integration Connectors.")
        
    except Exception as e:
        print(f"❌ Error during bulk load: {e}")
        print("\n🔧 Troubleshooting steps:")
        print("1. Set up Google Cloud credentials:")
        print("   - Install Google Cloud SDK: https://cloud.google.com/sdk/docs/install")
        print("   - Run: gcloud auth login")
        print("   - Run: gcloud auth application-default login")
        print("2. Or set GOOGLE_APPLICATION_CREDENTIALS environment variable:")
        print("   - Download service account key from Google Cloud Console")
        print("   - Set: set GOOGLE_APPLICATION_CREDENTIALS=path/to/key.json")
        print("3. For development, run in test mode:")
        print("   - set TEST_MODE=true")
        print("   - python bulk_loader.py")
        print("\n📋 Sample data structure:")
        print(json.dumps(sample_data, indent=2)[:1000] + "...")

if __name__ == "__main__":
    import asyncio
    asyncio.run(main()) 