# Changes Needed for Travogram

## Overview
These scripts were originally designed for **InfiCrest** (healthcare diagnostics AI/ML platform focused on preventive care). They need to be adapted for **Travogram** (social, travel-related app).

---

## File 1: `step1_scrape_signal_lists.py`

### Changes Needed:

1. **Target Lists (Lines 15-31)**
   - Currently: healthcare/wellness-focused lists (e.g., 'wellness-fitness-pre-seed')
   - **Change to**: Travel tech, consumer social, marketplace-focused investor lists
   - Examples: 'travel-tech', 'consumer-social', 'marketplace-pre-seed', 'travel-tourism-pre-seed' (if available on NFX Signal)

2. **Output Filename (Line 181)**
   - Currently: `nfx_investors_*.csv`
   - **Change to**: `travogram_investors_*.csv` or similar

---

## File 2: `step2-7_UPDATED_investor_scoring.py`

### Major Changes Needed:

### 1. **Company Description in AI Prompts**

**Location: Line 1505**
```python
# CURRENT:
"Analyze this investor's fit for InfiCrest, a healthcare diagnostics AI/ML platform focused on preventive care. Their first product, FallProofAI, addresses the $60B elder fall crisis."

# CHANGE TO:
"Analyze this investor's fit for Travogram, a social travel app that [YOUR DESCRIPTION HERE]. [ADD YOUR VALUE PROPOSITION]"
```

**Location: Lines 1107-1132** (Validation prompt)
- Update scoring guidelines to reflect travel/social tech focus

### 2. **Website Content Analysis Keywords**

**Location: Lines 404-558** (`analyze_website_content` method)

**CURRENT Health/Tech Keywords:**
- 'longevity', 'preventative care', 'healthcare', 'medical', 'diagnostics', 'AI/ML', etc.

**CHANGE TO Travel/Social Keywords:**
- Travel tech: 'travel technology', 'tourism', 'hospitality tech', 'travel marketplace'
- Social: 'social network', 'community', 'social travel', 'travel sharing', 'user-generated content'
- Consumer: 'consumer social', 'B2C', 'marketplace', 'platform', 'sharing economy'
- Location-based: 'geolocation', 'destination', 'local experiences', 'travel discovery'

**Update `health_keywords` dictionary (lines 419-450)** to travel keywords
**Update `tech_keywords` dictionary (lines 452-465)** to reflect social/travel tech focus

### 3. **Business Model References**

**Location: Multiple places**
- Currently: References to "B2B SaaS" (line 1532)
- **Change to**: "B2C social app" or "consumer marketplace" or your specific model

### 4. **Scoring Criteria Explanations**

**Location: Lines 1678-1692** (`generate_scoring_analysis` method)

**CURRENT:**
```python
"Health Score ({scores.get('industry_fit', 0.0):.1f}): Based on healthcare expertise and investments"
"Tech Score ({scores.get('technical_expertise', 0.0):.1f}): Based on technical background and AI/ML investments"
"Deal Quality ({scores.get('deal_flow', 0.0):.1f}): Portfolio strength and relevance to healthcare/AI"
```

**CHANGE TO:**
```python
"Travel Score ({scores.get('industry_fit', 0.0):.1f}): Based on travel tech/social platform expertise and investments"
"Social/Community Score ({scores.get('technical_expertise', 0.0):.1f}): Based on social platform and community-building investments"
"Deal Quality ({scores.get('deal_flow', 0.0):.1f}): Portfolio strength and relevance to travel/social tech"
```

### 5. **Geographic Preferences**

**Location: Lines 1005-1013** (`calculate_geographic_fit` method)

**CURRENT:** Only scores 1.0 for California locations

**OPTION 1:** Remove geographic preference (score 0.0 for all)
**OPTION 2:** Update to your target markets (e.g., global travel hubs, specific regions)

### 6. **File Paths and Directories**

**Location: Lines 24, 38-60**

**CURRENT:**
- Base paths: `/Users/sparshgarg/CursorProjects/InfiCrest/LinkedIn Automator/...`
- Base directory: `Updated_Sanitization_V2/NFX_Lists`

**CHANGE TO:**
- Update base paths to Travogram project directory
- Update directory names to reflect Travogram (e.g., `Travogram_Lists`)

### 7. **Vision Analysis Prompt**

**Location: Lines 1213-1240** (`analyze_vision_content` method)

**CURRENT:** Focuses on healthcare/AI portfolio analysis

**CHANGE TO:** Focus on travel tech, social platforms, consumer marketplaces

### 8. **Investor PDF Analysis Prompt**

**Location: Lines 1496-1565** (`analyze_investor_pdfs` method)

**UPDATE:**
- Company description (line 1505)
- Evaluation criteria (lines 1517-1524)
- Scoring guidelines (lines 1546-1560)
- Minimum score requirements for angels (should reflect travel/social focus)

### 9. **Data Validation Prompt**

**Location: Lines 1107-1132**

**UPDATE:**
- Remove healthcare-specific scoring guidelines
- Add travel tech/social platform scoring guidelines
- Update minimum angel investor scores to match travel/social criteria

### 10. **Column Naming in Results**

**Location: Lines 894-896**

**CURRENT:**
```python
'Health_Score': scores.get('industry_fit', 0.0),
'Tech_Score': scores.get('technical_expertise', 0.0),
```

**CONSIDER RENAMING TO:**
```python
'Travel_Industry_Score': scores.get('industry_fit', 0.0),
'Social_Platform_Score': scores.get('technical_expertise', 0.0),
```

### 11. **Historical Data Loading**

**Location: Line 24**

**CURRENT:**
```python
self.final_scraped_df = pd.read_csv('/Users/sparshgarg/CursorProjects/InfiCrest/LinkedIn Automator/Final_Scraped.csv')
```

**CHANGE TO:** Your historical data file path (if applicable) or remove if not needed

### 12. **Search Query Categories**

**Location: Lines 1292-1313** (`search_investor_info` method)

**UPDATE** search queries from:
- `"healthcare AI technology"` → `"travel tech social platform consumer"`
- `"healthcare AI investing"` → `"travel tech investing consumer social"`

---

## Summary of Key Theme Changes

| Old Theme | New Theme |
|-----------|----------|
| Healthcare/Health Tech | Travel Tech/Social Platforms |
| Preventive Care | Travel Discovery/Social Sharing |
| Medical/Diagnostics | Tourism/Hospitality/Marketplace |
| AI/ML for Health | Social/Travel Platform Tech |
| B2B SaaS | B2C Social App/Marketplace |
| Elder Care Focus | Traveler Community Focus |
| California Geographic Fit | [Your Target Markets] |

---

## Testing Checklist

After making changes:
- [ ] Test scraping with new target lists
- [ ] Verify AI prompts return travel/social-focused analysis
- [ ] Check that keyword scoring works for travel/social terms
- [ ] Validate output CSV columns and naming
- [ ] Test file paths and directory creation
- [ ] Verify geographic scoring (if applicable)

