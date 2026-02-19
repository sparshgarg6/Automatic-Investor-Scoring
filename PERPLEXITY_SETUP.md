# 🔑 Perplexity API Key Setup

## Where to Set Your Perplexity API Key

You have **two options** to set your Perplexity API key:

### Option 1: Set in the Script (Line 45-46)

Edit the file: `step2-7_UPDATED_investor_scoring.py`

Find line 45-46:
```python
# Option 1: Set directly (replace with your key):
self.PERPLEXITY_API_KEY = os.getenv('PERPLEXITY_API_KEY', 'YOUR_PERPLEXITY_API_KEY_HERE')
```

Replace `'YOUR_PERPLEXITY_API_KEY_HERE'` with your actual API key:
```python
self.PERPLEXITY_API_KEY = os.getenv('PERPLEXITY_API_KEY', 'pplx-your-actual-api-key-here')
```

### Option 2: Set as Environment Variable (Recommended)

This is more secure and keeps your key out of the code.

**In your terminal, run:**
```bash
export PERPLEXITY_API_KEY='pplx-your-actual-api-key-here'
```

**To make it permanent**, add it to your shell profile:

**For zsh (macOS default):**
```bash
echo 'export PERPLEXITY_API_KEY="pplx-your-actual-api-key-here"' >> ~/.zshrc
source ~/.zshrc
```

**For bash:**
```bash
echo 'export PERPLEXITY_API_KEY="pplx-your-actual-api-key-here"' >> ~/.bashrc
source ~/.bashrc
```

## Get Your Perplexity API Key

1. Visit: https://www.perplexity.ai/api-platform
2. Sign up or log in
3. Go to API Keys section
4. Generate a new API key
5. Copy the key (starts with `pplx-`)

## Verify It's Working

After setting the key, when you run the script, you should see:
```
✓ Perplexity client initialized
```

If you see:
```
⚠️  Perplexity API key not set - search will be limited
```

Then the key isn't set correctly. Check your environment variable or the script.

## Current Configuration

- **Location in script:** Line 45 of `step2-7_UPDATED_investor_scoring.py`
- **Environment variable name:** `PERPLEXITY_API_KEY`
- **Fallback:** If not set, script will still run but without Perplexity search

