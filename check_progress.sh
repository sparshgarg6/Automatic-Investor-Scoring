#!/bin/bash
echo "════════════════════════════════════════════════════════════════"
echo "📊 INVESTOR SCORING PROGRESS"
echo "════════════════════════════════════════════════════════════════"
echo ""

# Check if script is running
if ps aux | grep -q "step2-7_UPDATED_investor_scoring" | grep -v grep; then
    echo "✅ Script is RUNNING"
else
    echo "❌ Script is NOT running"
fi
echo ""

# Count processed investors
latest_file=$(ls -t NFX_Lists/Scraped/enhanced_investor_scoring_*.csv 2>/dev/null | head -1)
if [ -n "$latest_file" ]; then
    total=$(tail -n +2 "$latest_file" | wc -l | xargs)
    echo "📈 Progress: $total / 1,451 investors processed"
    percent=$(echo "scale=1; $total * 100 / 1451" | bc)
    echo "   Percentage: ${percent}%"
    echo ""
    echo "📄 Output file: $latest_file"
    echo ""
    echo "Last 3 investors processed:"
    tail -n +2 "$latest_file" | tail -3 | awk -F',' '{print "   • " $1 " (" $2 ")"}'
else
    echo "⚠️  No output file found yet"
fi
echo ""

# Show last log entries
echo "════════════════════════════════════════════════════════════════"
echo "📝 LATEST ACTIVITY (last 10 lines):"
echo "════════════════════════════════════════════════════════════════"
if [ -f scoring_live.log ]; then
    tail -10 scoring_live.log | grep -E "(Processing|Found|✓|✗|Error)" | tail -5
else
    echo "No log file found"
fi
echo ""
echo "💡 To watch live: tail -f scoring_live.log"
