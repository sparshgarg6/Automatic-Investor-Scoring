#!/usr/bin/env python3
"""Test workflow with 5 investors"""

import sys
import os
import importlib.util

# Load the main script module
spec = importlib.util.spec_from_file_location("investor_scoring", "step2-7_UPDATED_investor_scoring.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

print("="*70)
print("🧪 TESTING WORKFLOW WITH 5 INVESTORS")
print("="*70)
print()

# Initialize scorer
sanitized_lists_dir = '/Users/sparshgarg/CursorProjects/Travogram/Sanitized_Lists'
scorer = module.UpdatedInvestorScoring(sanitized_lists_dir)

# Limit to first 5 investors
print(f"Total investors available: {len(scorer.all_investors)}")
test_investors = scorer.all_investors.head(5).copy()

print(f"\n📋 Testing with {len(test_investors)} investors:")
for idx, (_, row) in enumerate(test_investors.iterrows(), 1):
    print(f"  {idx}. {row['Name']} - {row.get('Firm', 'N/A')}")

# Temporarily replace all_investors
original_investors = scorer.all_investors
scorer.all_investors = test_investors

print("\n" + "="*70)
print("🚀 Starting processing...")
print("="*70)
print()

# Process with limit
try:
    results_df = scorer.process_investors(limit=5)
    
    if results_df is not None and len(results_df) > 0:
        print("\n" + "="*70)
        print("✅ SUCCESS! Workflow completed")
        print("="*70)
        print(f"\nProcessed {len(results_df)} investors")
        print(f"\nResults saved to: {scorer.directories['scraped_results']}")
        print("\nSample results:")
        for idx, row in results_df.iterrows():
            print(f"\n  {idx+1}. {row.get('Name', 'N/A')}")
            print(f"     Travel Score: {row.get('Travel_Industry_Score', 0):.2f}")
            print(f"     Social Score: {row.get('Social_Platform_Score', 0):.2f}")
            print(f"     Total Score: {row.get('New_Total_Score', 0):.2f}")
    else:
        print("\n⚠️  No results generated")
        
except Exception as e:
    print(f"\n❌ Error during processing: {e}")
    import traceback
    traceback.print_exc()
finally:
    # Restore original investors list
    scorer.all_investors = original_investors

