# 📊 Monitoring Guide - Investor Scoring Script

## ✅ Script Status
- **Running**: PID 13988 (check with `ps aux | grep step2-7`)
- **Location**: `/Users/sparshgarg/CursorProjects/Travogram/`
- **Log File**: `scoring_output.log`
- **Results**: `NFX_Lists/Scraped/enhanced_investor_scoring_*.csv`

## 📺 View Live Output in Terminal

### Option 1: Tail the log file (Recommended)
```bash
cd /Users/sparshgarg/CursorProjects/Travogram
tail -f scoring_output.log
```

This will show real-time output as investors are processed.

### Option 2: Check current progress
```bash
cd /Users/sparshgarg/CursorProjects/Travogram
tail -50 scoring_output.log
```

### Option 3: Watch for new results
```bash
cd /Users/sparshgarg/CursorProjects/Travogram
watch -n 5 'ls -lth NFX_Lists/Scraped/*.csv | head -1'
```

## 🔍 What You'll See

The log shows:
- `Processing X/1449: [Investor Name]` - Current investor being processed
- Search results and website scraping
- AI analysis progress
- `Saved progress: X investors processed` - Progress saves

## ⚠️ Expected Behavior

1. **Web search errors are normal** - Some searches may fail, script continues
2. **Processing time**: ~30-60 seconds per investor
3. **Progress saves automatically** after each investor
4. **You can stop/restart** - Script resumes from where it left off

## 🛑 Stop Script

```bash
pkill -f "step2-7_UPDATED_investor_scoring"
```

## 🔄 Restart Script

```bash
cd /Users/sparshgarg/CursorProjects/Travogram
source venv/bin/activate
python -u step2-7_UPDATED_investor_scoring.py > scoring_output.log 2>&1 &
```

## 📊 Check Results

```bash
# See latest results file
ls -lth /Users/sparshgarg/CursorProjects/Travogram/NFX_Lists/Scraped/*.csv

# Count processed investors
wc -l /Users/sparshgarg/CursorProjects/Travogram/NFX_Lists/Scraped/*.csv
```

## ✅ Everything Configured

- ✅ OpenAI API key: Set in script (line 36)
- ✅ Input data: 1,451 investors loaded
- ✅ Web scraping: Fixed timeout issues
- ✅ Auto-save: Enabled (saves after each investor)

