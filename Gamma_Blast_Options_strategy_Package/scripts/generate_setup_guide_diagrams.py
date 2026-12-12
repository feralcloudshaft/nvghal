# free signals: https://194-242-56-10.sslip.io/m/gh
"""
Generate High-Resolution Visual Snapshots and Architectural Diagrams for Setup Guide
[GAMMA_BLAST_CLIENT_DISTRIBUTION]
"""

import matplotlib.pyplot as plt
import matplotlib.patches as patches
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMG_DIR = ROOT / "docs" / "images"
IMG_DIR.mkdir(parents=True, exist_ok=True)

def generate_botfather_snapshot():
    """Generates a realistic Telegram UI mockup for BotFather setup."""
    fig, ax = plt.subplots(figsize=(10, 6.2), dpi=200)
    fig.patch.set_facecolor('#0E1621')
    ax.set_facecolor('#17212B')
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis('off')

    # Top Telegram Header Bar
    rect_header = patches.Rectangle((0, 88), 100, 12, facecolor='#17212B', edgecolor='#242F3D', linewidth=1.5)
    ax.add_patch(rect_header)
    
    # Avatar Circle
    avatar = patches.Circle((6, 94), 3.5, facecolor='#2B5278', edgecolor='#3E6D9C', linewidth=1)
    ax.add_patch(avatar)
    ax.text(6, 94, "BF", color='white', fontsize=12, fontweight='bold', ha='center', va='center')
    
    ax.text(12, 95.5, "BotFather", color='#F5F5F5', fontsize=13, fontweight='bold', va='center')
    ax.text(12, 92, "bot - official Telegram Bot Management", color='#6C7883', fontsize=9, va='center')

    # Message 1: User command /newbot
    rect_m1 = patches.FancyBboxPatch((55, 77), 40, 7, boxstyle="round,pad=1.2", facecolor='#2B5278', edgecolor='none')
    ax.add_patch(rect_m1)
    ax.text(58, 80.5, "/newbot", color='white', fontsize=11, fontweight='bold', va='center')
    ax.text(92, 78.5, "09:01", color='#7E9BB8', fontsize=8, va='center')

    # Message 2: BotFather Reply
    rect_m2 = patches.FancyBboxPatch((5, 62), 65, 11, boxstyle="round,pad=1.2", facecolor='#182533', edgecolor='#2B5278', linewidth=0.8)
    ax.add_patch(rect_m2)
    ax.text(7, 70, "Alright, a new bot. How are we going to call it?", color='white', fontsize=9.5, va='center')
    ax.text(7, 65.5, "Please choose a name for your bot.", color='white', fontsize=9.5, va='center')
    ax.text(65, 63.5, "09:01", color='#6C7883', fontsize=8, va='center')

    # Message 3: User bot name
    rect_m3 = patches.FancyBboxPatch((50, 52), 45, 7, boxstyle="round,pad=1.2", facecolor='#2B5278', edgecolor='none')
    ax.add_patch(rect_m3)
    ax.text(53, 55.5, "Gamma Blast Alerts Bot", color='white', fontsize=10.5, va='center')
    ax.text(92, 53.5, "09:02", color='#7E9BB8', fontsize=8, va='center')

    # Message 4: BotFather token output
    rect_m4 = patches.FancyBboxPatch((5, 12), 88, 36, boxstyle="round,pad=1.5", facecolor='#182533', edgecolor='#00A86B', linewidth=1.5)
    ax.add_patch(rect_m4)
    ax.text(7, 44, "Done! Congratulations on your new bot.", color='#52B788', fontsize=10.5, fontweight='bold', va='center')
    ax.text(7, 39, "You will find it at t.me/my_gamma_blast_bot. You can now add a description...", color='#C9D1D9', fontsize=9, va='center')
    ax.text(7, 34, "Use this token to access the HTTP API:", color='#F39C12', fontsize=9.5, fontweight='bold', va='center')

    # Token Highlight Box
    rect_tok = patches.Rectangle((7, 21), 84, 9, facecolor='#0D1117', edgecolor='#F39C12', linestyle='--', linewidth=1.2)
    ax.add_patch(rect_tok)
    ax.text(9, 25.5, "1234567890:ABCdefGHIjklMNOpqrSTUvwxYZ", color='#00FFCC', fontsize=10.5, fontfamily='monospace', fontweight='bold', va='center')
    ax.text(78, 25.5, "[COPY THIS]", color='#F39C12', fontsize=9, fontweight='bold', va='center')

    ax.text(7, 15, "Keep your token secure and store it safely, it can be used by anyone to control your bot.", color='#8B949E', fontsize=8.5, va='center')

    plt.tight_layout()
    out_path = IMG_DIR / "telegram_step1_botfather.png"
    plt.savefig(out_path, facecolor=fig.get_facecolor(), edgecolor='none', bbox_inches='tight')
    plt.close()
    print("Generated:", out_path)

def generate_chat_topic_id_snapshot():
    """Generates visual guide showing Chat ID (-100...) and Topic ID extraction."""
    fig, ax = plt.subplots(figsize=(10, 6.2), dpi=200)
    fig.patch.set_facecolor('#0E1621')
    ax.set_facecolor('#17212B')
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis('off')

    # Header Card
    ax.text(50, 93, "TELEGRAM CHAT ID & TOPIC ID EXTRACTION GUIDE", color='white', fontsize=14, fontweight='bold', ha='center', va='center')
    ax.text(50, 87, "Understanding Supergroup ID (-100 prefix) & Topic Thread Number", color='#64B5F6', fontsize=10, ha='center', va='center')

    # Left Container: Web Telegram URL Breakdown
    rect_left = patches.FancyBboxPatch((4, 42), 92, 38, boxstyle="round,pad=1.2", facecolor='#1E2C3A', edgecolor='#388E3C', linewidth=1.5)
    ax.add_patch(rect_left)
    ax.text(7, 75, "Method A: Browser / Web Telegram URL Structure", color='#81C784', fontsize=12, fontweight='bold', va='center')
    
    # URL Box
    rect_url = patches.Rectangle((7, 56), 86, 12, facecolor='#0D1B2A', edgecolor='#415A77', linewidth=1)
    ax.add_patch(rect_url)
    ax.text(9, 62, "https://web.telegram.org/a/#-1001234567890_8", color='white', fontsize=12, fontfamily='monospace', va='center')

    # Annotation Arrows / Highlights
    ax.text(38, 50, "^^^^^^^^^^^^^^^", color='#4DD0E1', fontsize=10, fontfamily='monospace', fontweight='bold')
    ax.text(38, 45, "CHAT ID: -1001234567890", color='#4DD0E1', fontsize=10.5, fontweight='bold')

    ax.text(82, 50, "^", color='#FFB74D', fontsize=12, fontfamily='monospace', fontweight='bold')
    ax.text(72, 45, "TOPIC ID: 8", color='#FFB74D', fontsize=10.5, fontweight='bold')

    # Right Container: Desktop App Right-Click Method
    rect_right = patches.FancyBboxPatch((4, 6), 92, 32, boxstyle="round,pad=1.2", facecolor='#1E2C3A', edgecolor='#0288D1', linewidth=1.5)
    ax.add_patch(rect_right)
    ax.text(7, 33, "Method B: Desktop App (Right Click Topic -> Copy Link)", color='#4FC3F7', fontsize=12, fontweight='bold', va='center')

    rect_url2 = patches.Rectangle((7, 18), 86, 10, facecolor='#0D1B2A', edgecolor='#415A77', linewidth=1)
    ax.add_patch(rect_url2)
    ax.text(9, 23, "Link Copied:  https://t.me/c/1234567890/8", color='#E0E0E0', fontsize=11, fontfamily='monospace', va='center')

    ax.text(9, 11, "Rule: Prepend '-100' to the channel number (1234567890) -> Chat ID = -1001234567890", color='#81C784', fontsize=9.5, fontweight='bold')
    ax.text(9, 7.5, "The number after the last slash is your Topic ID -> Topic ID = 8", color='#FFB74D', fontsize=9.5, fontweight='bold')

    plt.tight_layout()
    out_path = IMG_DIR / "telegram_step2_chat_topic_id.png"
    plt.savefig(out_path, facecolor=fig.get_facecolor(), edgecolor='none', bbox_inches='tight')
    plt.close()
    print("Generated:", out_path)

def generate_unified_clock_architecture():
    """Generates visual workflow of the 24/7 autonomous clock state machine."""
    fig, ax = plt.subplots(figsize=(10, 5.8), dpi=200)
    fig.patch.set_facecolor('#0B0F19')
    ax.set_facecolor('#0B0F19')
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis('off')

    ax.text(50, 94, "GAMMA BLAST 24/7 AUTONOMOUS CLOCK STATE MACHINE", color='white', fontsize=13, fontweight='bold', ha='center')

    # Box 1: Premarket
    b1 = patches.FancyBboxPatch((4, 52), 26, 32, boxstyle="round,pad=1.2", facecolor='#121826', edgecolor='#F59E0B', linewidth=1.5)
    ax.add_patch(b1)
    ax.text(17, 78, "09:00 - 09:15 AM", color='#F59E0B', fontsize=10.5, fontweight='bold', ha='center')
    ax.text(17, 73, "PRE-MARKET ENGINE", color='white', fontsize=10, fontweight='bold', ha='center')
    ax.text(17, 65, "- Refreshes EOD Candles\n- Computes ATR & 50-EMA\n- Detects S&D Zones\n- Populates Approaching", color='#9CA3AF', fontsize=8, ha='center')

    # Arrow 1 -> 2
    ax.annotate("", xy=(34, 68), xytext=(30, 68), arrowprops=dict(arrowstyle="->", color='#3B82F6', lw=2.5))

    # Box 2: Live Market
    b2 = patches.FancyBboxPatch((36, 52), 28, 32, boxstyle="round,pad=1.2", facecolor='#121826', edgecolor='#10B981', linewidth=1.5)
    ax.add_patch(b2)
    ax.text(50, 78, "09:15 AM - 03:30 PM", color='#10B981', fontsize=10.5, fontweight='bold', ha='center')
    ax.text(50, 73, "LIVE MARKET SCANNER", color='white', fontsize=10, fontweight='bold', ha='center')
    ax.text(50, 65, "- 3.5s Live F&O Scan Loop\n- Dynamic Composite Ranking\n- 5m Microstructure Daemon\n- Gamma Blast Triggers", color='#9CA3AF', fontsize=8, ha='center')

    # Arrow 2 -> 3
    ax.annotate("", xy=(68, 68), xytext=(64, 68), arrowprops=dict(arrowstyle="->", color='#3B82F6', lw=2.5))

    # Box 3: Post-Market Standby
    b3 = patches.FancyBboxPatch((70, 52), 26, 32, boxstyle="round,pad=1.2", facecolor='#121826', edgecolor='#8B5CF6', linewidth=1.5)
    ax.add_patch(b3)
    ax.text(83, 78, "03:30 PM ONWARDS", color='#8B5CF6', fontsize=10.5, fontweight='bold', ha='center')
    ax.text(83, 73, "STANDBY & PERSIST", color='white', fontsize=10, fontweight='bold', ha='center')
    ax.text(83, 65, "- Persists Daily State\n- Archives Session Summary\n- Standby Sleep Mode\n- 24/7 Dashboard Active", color='#9CA3AF', fontsize=8, ha='center')

    # Bottom Container: Autonomous Overnight & Weekend Wakeup
    b4 = patches.FancyBboxPatch((4, 10), 92, 32, boxstyle="round,pad=1.2", facecolor='#162032', edgecolor='#0284C7', linewidth=1.5)
    ax.add_patch(b4)
    ax.text(50, 35, "AUTONOMOUS TRADING DAY WAKE-UP LOGIC", color='#38BDF8', fontsize=11, fontweight='bold', ha='center')
    ax.text(50, 26, "Overnight Sleep: Low-power CPU loop waking every 60s checking Indian Standard Time (IST).", color='white', fontsize=9, ha='center')
    ax.text(50, 20, "Weekends & NSE Holidays: Stays in standby sleep until next Monday / Trading Morning 09:00 AM.", color='#CBD5E1', fontsize=9, ha='center')
    ax.text(50, 14, "Zero Daily Maintenance: Start once, leave running 24/7 on laptop or cloud VPS.", color='#4ADE80', fontsize=9.5, fontweight='bold', ha='center')

    plt.tight_layout()
    out_path = IMG_DIR / "architecture_unified_clock.png"
    plt.savefig(out_path, facecolor=fig.get_facecolor(), edgecolor='none', bbox_inches='tight')
    plt.close()
    print("Generated:", out_path)

if __name__ == "__main__":
    generate_botfather_snapshot()
    generate_chat_topic_id_snapshot()
    generate_unified_clock_architecture()
