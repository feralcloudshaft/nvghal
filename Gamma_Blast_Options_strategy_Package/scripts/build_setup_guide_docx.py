# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""
Generator Script for Gamma_Blast_Options_strategy_Setup_Guide.docx
[GAMMA_BLAST_CLIENT_DISTRIBUTION_v2.0]

Builds an institutional, beautifully styled Word setup guide in simple layman terms
with comprehensive 10-section indexation, visual workflow architecture diagrams,
deep multi-broker setup guides (Dhan, Zerodha, Angel One, Fyers, Kotak Neo, Upstox,
FlatTrade, Profitmart, Sharekhan, NSE Direct), and step-by-step visual Telegram snapshots.
"""

import os
import sys
from pathlib import Path
import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import parse_xml, OxmlElement
from docx.oxml.ns import nsdecls, qn

ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = ROOT / "docs"
DOCS_DIR.mkdir(parents=True, exist_ok=True)
IMG_DIR = DOCS_DIR / "images"
TARGET_DOCX = DOCS_DIR / "Gamma_Blast_Options_strategy_Setup_Guide.docx"

# Color Palette
COLOR_NAVY = RGBColor(10, 25, 47)       # #0A192F
COLOR_BLUE = RGBColor(2, 132, 199)      # #0284C7
COLOR_CHARCOAL = RGBColor(31, 41, 55)   # #1F2937
COLOR_GRAY = RGBColor(100, 116, 139)    # #64748B
COLOR_GREEN = RGBColor(21, 128, 61)     # #15803D
COLOR_CRIMSON = RGBColor(185, 28, 28)   # #B91C1C

HEX_NAVY = "0A192F"
HEX_BLUE = "0284C7"
HEX_LIGHT_BG = "F8FAFC"
HEX_ALT_ROW = "F1F5F9"
HEX_BORDER = "CBD5E1"
HEX_NOTE_BG = "F0FDF4"
HEX_NOTE_BORDER = "16A34A"
HEX_WARN_BG = "FFFBEB"
HEX_WARN_BORDER = "D97706"
HEX_CODE_BG = "0F172A"
HEX_CODE_BORDER = "334155"

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement('w:tcMar')
    for m, val in [('w:top', top), ('w:bottom', bottom), ('w:left', left), ('w:right', right)]:
        node = OxmlElement(m)
        node.set(qn('w:w'), str(val))
        node.set(qn('w:type'), 'dxa')
        tcMar.append(node)
    tcPr.append(tcMar)

def set_cell_shading(cell, color_hex):
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{color_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shd)

def set_cell_border(cell, **kwargs):
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = OxmlElement('w:tcBorders')
    for edge in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        edge_data = kwargs.get(edge)
        if edge_data:
            tag = 'w:{}'.format(edge)
            element = OxmlElement(tag)
            element.set(qn('w:val'), edge_data.get('val', 'single'))
            element.set(qn('w:sz'), str(edge_data.get('sz', 4)))
            element.set(qn('w:space'), '0')
            element.set(qn('w:color'), edge_data.get('color', 'auto'))
            tcBorders.append(element)
    tcPr.append(tcBorders)

def add_heading_1(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(18)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(text)
    run.font.name = "Calibri"
    run.font.size = Pt(16)
    run.font.bold = True
    run.font.color.rgb = COLOR_NAVY
    return p

def add_heading_2(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(text)
    run.font.name = "Calibri"
    run.font.size = Pt(13)
    run.font.bold = True
    run.font.color.rgb = COLOR_BLUE
    return p

def add_heading_3(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(text)
    run.font.name = "Calibri"
    run.font.size = Pt(11)
    run.font.bold = True
    run.font.color.rgb = COLOR_CHARCOAL
    return p

def add_paragraph(doc, text, bold_prefix="", italic=False):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.15
    if bold_prefix:
        r_pre = p.add_run(bold_prefix)
        r_pre.font.name = "Calibri"
        r_pre.font.size = Pt(10.5)
        r_pre.font.bold = True
        r_pre.font.color.rgb = COLOR_CHARCOAL
    run = p.add_run(text)
    run.font.name = "Calibri"
    run.font.size = Pt(10.5)
    run.font.italic = italic
    run.font.color.rgb = COLOR_CHARCOAL
    return p

def add_bullet(doc, title, description=""):
    p = doc.add_paragraph(style='List Bullet')
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.15
    r_title = p.add_run(title)
    r_title.font.name = "Calibri"
    r_title.font.size = Pt(10.5)
    r_title.font.bold = True
    r_title.font.color.rgb = COLOR_NAVY
    if description:
        r_desc = p.add_run(" " + description)
        r_desc.font.name = "Calibri"
        r_desc.font.size = Pt(10.5)
        r_desc.font.color.rgb = COLOR_CHARCOAL
    return p

def add_callout(doc, text, title="IMPORTANT NOTICE", callout_type="note"):
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    cell = table.cell(0, 0)
    cell.width = Inches(6.8)
    set_cell_margins(cell, top=120, bottom=120, left=180, right=180)
    
    bg_color = HEX_NOTE_BG if callout_type == "note" else HEX_WARN_BG
    border_color = HEX_NOTE_BORDER if callout_type == "note" else HEX_WARN_BORDER
    set_cell_shading(cell, bg_color)
    set_cell_border(cell, left={"val": "single", "sz": 24, "color": border_color},
                          top={"val": "none"}, right={"val": "none"}, bottom={"val": "none"})
    
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(2)
    r_title = p.add_run(f"[{title}]\n")
    r_title.font.name = "Calibri"
    r_title.font.size = Pt(10.5)
    r_title.font.bold = True
    r_title.font.color.rgb = COLOR_GREEN if callout_type == "note" else RGBColor(217, 119, 6)
    
    r_text = p.add_run(text)
    r_text.font.name = "Calibri"
    r_text.font.size = Pt(10)
    r_text.font.color.rgb = COLOR_CHARCOAL
    
    p_after = doc.add_paragraph()
    p_after.paragraph_format.space_before = Pt(0)
    p_after.paragraph_format.space_after = Pt(4)

def add_code_block(doc, code_text, title=""):
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    cell = table.cell(0, 0)
    cell.width = Inches(6.8)
    set_cell_margins(cell, top=100, bottom=100, left=160, right=160)
    set_cell_shading(cell, HEX_CODE_BG)
    set_cell_border(cell, left={"val": "single", "sz": 8, "color": HEX_CODE_BORDER},
                          top={"val": "single", "sz": 8, "color": HEX_CODE_BORDER},
                          right={"val": "single", "sz": 8, "color": HEX_CODE_BORDER},
                          bottom={"val": "single", "sz": 8, "color": HEX_CODE_BORDER})
    
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    if title:
        r_title = p.add_run(f"# {title}\n")
        r_title.font.name = "Consolas"
        r_title.font.size = Pt(8.5)
        r_title.font.bold = True
        r_title.font.color.rgb = RGBColor(56, 189, 248) # Sky blue
    
    r_code = p.add_run(code_text)
    r_code.font.name = "Consolas"
    r_code.font.size = Pt(8.5)
    r_code.font.color.rgb = RGBColor(241, 245, 249) # Slate light
    
    p_after = doc.add_paragraph()
    p_after.paragraph_format.space_before = Pt(0)
    p_after.paragraph_format.space_after = Pt(4)

def format_table_header(row, col_widths, titles):
    for i, title in enumerate(titles):
        cell = row.cells[i]
        cell.width = Inches(col_widths[i])
        set_cell_margins(cell, top=100, bottom=100, left=120, right=120)
        set_cell_shading(cell, HEX_NAVY)
        set_cell_border(cell, bottom={"val": "single", "sz": 12, "color": HEX_BLUE})
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        run = p.add_run(title)
        run.font.name = "Calibri"
        run.font.size = Pt(9.5)
        run.font.bold = True
        run.font.color.rgb = RGBColor(255, 255, 255)

def format_table_row(row, col_widths, values, is_alt=False):
    for i, val in enumerate(values):
        cell = row.cells[i]
        cell.width = Inches(col_widths[i])
        set_cell_margins(cell, top=80, bottom=80, left=120, right=120)
        if is_alt:
            set_cell_shading(cell, HEX_ALT_ROW)
        else:
            set_cell_shading(cell, "FFFFFF")
        set_cell_border(cell, bottom={"val": "single", "sz": 4, "color": HEX_BORDER})
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.15
        run = p.add_run(str(val))
        run.font.name = "Calibri"
        run.font.size = Pt(9)
        run.font.color.rgb = COLOR_CHARCOAL

def main():
    doc = docx.Document()
    
    # Configure 0.75-inch margins
    sections = doc.sections
    for section in sections:
        section.top_margin = Inches(0.75)
        section.bottom_margin = Inches(0.75)
        section.left_margin = Inches(0.75)
        section.right_margin = Inches(0.75)

    # -------------------------------------------------------------
    # COVER / HEADER
    # -------------------------------------------------------------
    title_p = doc.add_paragraph()
    title_p.paragraph_format.space_before = Pt(12)
    title_p.paragraph_format.space_after = Pt(4)
    run_t = title_p.add_run("GAMMA BLAST OPTIONS STRATEGY")
    run_t.font.name = "Calibri"
    run_t.font.size = Pt(24)
    run_t.font.bold = True
    run_t.font.color.rgb = COLOR_NAVY

    sub_p = doc.add_paragraph()
    sub_p.paragraph_format.space_before = Pt(0)
    sub_p.paragraph_format.space_after = Pt(8)
    run_sub = sub_p.add_run("Autonomous Headless Engine, 4-Tab Client Terminal & Multi-Broker Operator's Guide")
    run_sub.font.name = "Calibri"
    run_sub.font.size = Pt(13)
    run_sub.font.color.rgb = COLOR_BLUE

    meta_p = doc.add_paragraph()
    meta_p.paragraph_format.space_before = Pt(0)
    meta_p.paragraph_format.space_after = Pt(16)
    run_meta = meta_p.add_run("Distribution: Client Edition v2.0 | NSE Stock F&O Universe (215 Equities) | Date: September 2026")
    run_meta.font.name = "Calibri"
    run_meta.font.size = Pt(9.5)
    run_meta.font.italic = True
    run_meta.font.color.rgb = COLOR_GRAY

    add_callout(doc,
        "This master documentation provides complete, step-by-step setup and operational instructions "
        "for the revamped Gamma Blast Options Strategy Client Package. The system runs autonomously 24/7 with zero daily "
        "maintenance, features one-click headless launch across Windows, macOS, and Linux, hosts an interactive 4-tab live terminal, "
        "and supports 9 Indian brokers plus a 100% free direct NSE market data fallback.",
        title="EXECUTIVE RELEASE NOTE", callout_type="note")

    # -------------------------------------------------------------
    # SECTION 1: ONE-CLICK HEADLESS STARTUP (WINDOWS, MAC, LINUX)
    # -------------------------------------------------------------
    add_heading_1(doc, "1. One-Click Headless Startup Across Operating Systems")
    add_paragraph(doc,
        "Gamma Blast is architected to run silently in the background as a headless service. It does not open lingering command "
        "prompt windows and never clutters your Windows taskbar. You can open and close your browser terminal at any time while the "
        "underlying scanner continues executing in the background."
    )

    add_heading_2(doc, "1.1 Windows Environment (One Double-Click)")
    add_bullet(doc, "Start the Runner:", "Double-click 'start_gamma_blast.bat' or 'run_gamma_blast.vbs'. The system launches via pythonw.exe in window style 0 (completely hidden). A pop-up notification confirms startup.")
    add_bullet(doc, "Open Live Dashboard:", "Double-click 'open_dashboard.bat'. This automatically opens your default browser to http://127.0.0.1:8910.")
    add_bullet(doc, "Stop the Runner:", "Double-click 'stop_gamma_blast.bat'. This terminates background processes and frees port 8910 cleanly.")

    add_heading_2(doc, "1.2 macOS & Linux Environment")
    add_bullet(doc, "Start the Runner:", "Open Terminal, navigate to the folder, and run: ./run_gamma_blast.sh (runs detached via nohup & disown).")
    add_bullet(doc, "Open Live Dashboard:", "Run ./open_dashboard.sh or open http://127.0.0.1:8910 in your browser.")
    add_bullet(doc, "Stop the Runner:", "Run ./stop_gamma_blast.sh to terminate the process cleanly.")

    doc.add_page_break()

    # -------------------------------------------------------------
    # SECTION 2: 24/7 AUTONOMOUS CLOCK ENGINE
    # -------------------------------------------------------------
    add_heading_1(doc, "2. 24/7 Autonomous Clock Engine & Daily Schedule")
    add_paragraph(doc,
        "The unified automation runner ('core/unified_automation_runner.py') contains an internal asynchronous clock state machine "
        "governed strictly by Indian Standard Time (IST = UTC+05:30). Once started, it runs continuously 24 hours a day, 7 days a week, "
        "with zero human intervention needed between trading sessions."
    )

    # Embed visual clock diagram if available
    clock_img = IMG_DIR / "architecture_unified_clock.png"
    if clock_img.exists():
        doc.add_picture(str(clock_img), width=Inches(6.8))
        caption = doc.add_paragraph()
        caption.paragraph_format.space_before = Pt(3)
        caption.paragraph_format.space_after = Pt(8)
        run_cap = caption.add_run("Figure 2.1: 24/7 Autonomous Clock State Machine & Execution Timeline")
        run_cap.font.name = "Calibri"
        run_cap.font.size = Pt(8.5)
        run_cap.font.italic = True
        run_cap.font.color.rgb = COLOR_GRAY

    add_heading_2(doc, "2.1 Phase Breakdown")
    add_bullet(doc, "09:00 AM - 09:15 AM (Pre-Market S&D Engine):", "Refreshes EOD daily candles, calculates ATR(50), 50-EMA trend alignments, evaluates Pine Script Volatility S&D staircase geometry, and populates the approaching radar for today's session.")
    add_bullet(doc, "09:15 AM - 03:30 PM (Live Market Scanner):", "Executes real-time high-speed scans every 3.5 seconds across all 215 F&O underlyings. Updates Composite Velocity/RVOL rankings, resolves near-OTM explosive strikes, monitors 5-minute candle microstructure, and emits confirmed Gamma Blast breakout alerts.")
    add_bullet(doc, "03:30 PM Onwards (Post-Market Persistence & Sleep):", "Persists final session state to disk, archives trade logs, and transitions into low-power standby mode until 09:00 AM next morning.")
    add_bullet(doc, "Weekends & NSE Holidays:", "Automatically detects Saturdays, Sundays, and scheduled NSE trading holidays, remaining in low-power sleep until the next active trading morning.")
    add_bullet(doc, "Mid-Day Startup Catchup:", "If launched during market hours (e.g. 11:30 AM), it instantly validates whether today's S&R zones exist; if not, it runs a 5-second premarket catchup and commences live scanning immediately.")

    # -------------------------------------------------------------
    # SECTION 3: STREAMLINED 4-TAB CLIENT TERMINAL
    # -------------------------------------------------------------
    add_heading_1(doc, "3. Streamlined 4-Tab Client Terminal")
    add_paragraph(doc,
        "The client dashboard ('http://127.0.0.1:8910') has been strictly streamlined to feature only the 4 essential trading tabs. "
        "All backtest research suites and developer panels have been stripped for optimal clarity and responsiveness."
    )

    tabs_data = [
        ("Tab 1", "Stock Watchlists", "Real-time list of top stocks approaching Resistance (Calls) and Support (Puts) with Composite Score, RVOL, Proximity %, and 50-EMA Trend Gate."),
        ("Tab 2", "High-Convexity Options", "Curated selection of top option contracts (Gold, Silver, Bronze) filtered by Delta (0.15-0.45), Gamma Convexity >= 0.15, and Spread Guard <= 3.0%."),
        ("Tab 3", "Trade Alerts & Ideas", "Actionable 5-minute microstructure breakout triggers with Entry, Stop-Loss (25%), Target 1 (1:2), and Target 2 (1:3.5), plus manual Force Alert button."),
        ("Tab 4", "Structural S&D Heatmap", "Interactive visual grid covering all 215 F&O equities color-coded by distance to nearest Supply/Demand zones.")
    ]
    t_table = doc.add_table(rows=len(tabs_data) + 1, cols=3)
    t_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    t_widths = [1.2, 2.0, 3.6]
    format_table_header(t_table.rows[0], t_widths, ["Tab Identifier", "Tab Name", "Core Capabilities"])
    for idx, r in enumerate(tabs_data):
        format_table_row(t_table.rows[idx + 1], t_widths, r, is_alt=(idx % 2 == 1))

    doc.add_page_break()

    # -------------------------------------------------------------
    # SECTION 4: SYSTEM DIAGNOSTIC & AUTO-RESOLVER TOOL
    # -------------------------------------------------------------
    add_heading_1(doc, "4. Layman Diagnostic & Auto-Resolver Engine")
    add_paragraph(doc,
        "To eliminate technical headaches, the package includes a standalone diagnostic tool ('diagnose_and_fix.py') with one-click "
        "launchers for Windows ('diagnose_and_fix.bat') and macOS/Linux ('diagnose_and_fix.sh')."
    )

    add_heading_2(doc, "4.1 The 7-Point Automated Health Audit")
    add_bullet(doc, "1. Python Runtime Audit:", "Verifies Python 3.9+ and 64-bit architecture.")
    add_bullet(doc, "2. Dependency Check & Auto-Install:", "Validates FastAPI, Uvicorn, Requests, Dotenv, OpenPyXL, PyOTP, etc. Offers one-click automatic installation if any package is missing.")
    add_bullet(doc, "3. Port 8910 Conflict Detector:", "Checks if port 8910 is occupied and provides immediate instructions to terminate stale processes.")
    add_bullet(doc, "4. Configuration (.env) Verification:", "Ensures valid configuration and flags any legacy OpenAlgo references.")
    add_bullet(doc, "5. Market Data Handshake:", "Performs test ping to NSE India or selected broker.")
    add_bullet(doc, "6. Telegram Bot Verification:", "Validates Bot Token with Telegram API and confirms bot username.")
    add_bullet(doc, "7. File Permissions:", "Verifies write access to data/, logs/, and reports/ directories.")

    # -------------------------------------------------------------
    # SECTION 5: ANTI-POLLUTION CLEANUP UTILITY
    # -------------------------------------------------------------
    add_heading_1(doc, "5. Anti-Pollution Cleanup Utility")
    add_paragraph(doc,
        "If you previously installed older versions of the strategy package or had OpenAlgo instances running, residual cache files "
        "and dangling port bindings can pollute your environment. Run the included cleanup utility before initial startup:"
    )
    add_bullet(doc, "Windows:", "Double-click 'cleanup_old_install.bat'.")
    add_bullet(doc, "macOS & Linux:", "Run './cleanup_old_install.sh'.")
    add_paragraph(doc,
        "This utility terminates lingering processes on port 8910, cleans all Python __pycache__ and .pyc files, removes legacy "
        "OpenAlgo configuration templates, and resets runtime cache files to pristine defaults."
    )

    doc.add_page_break()

    # -------------------------------------------------------------
    # SECTION 6: COMPREHENSIVE MULTI-BROKER SETUP GUIDE
    # -------------------------------------------------------------
    add_heading_1(doc, "6. Multi-Broker Research & Integration Suite")
    add_paragraph(doc,
        "Gamma Blast includes built-in adapters for 9 major Indian stock brokers, alongside an automated zero-broker public fallback. "
        "Select your provider by setting 'DATA_PROVIDER=...' in your '.env' file:"
    )

    brokers_table_data = [
        ("NSE Direct (Default)", "Free / Zero Login", "Permanent (Auto-Cookies)", "~1.0s", "100% Free public endpoint. No account or credentials required."),
        ("Dhan", "100% Free", "30 Days Consecutive", "<100ms", "Generate token via web.dhan.co -> My Profile -> Access DhanHQ APIs."),
        ("Zerodha", "Rs 500 / month", "1 Trading Day (06:00 AM)", "<50ms", "Generate API Key & Secret on developers.kite.trade. Daily login token exchange."),
        ("Angel One", "100% Free", "24 Hours (Auto-TOTP)", "<100ms", "Zero-touch daily auto-login via API Key, MPIN, and Google Authenticator TOTP."),
        ("FYERS", "100% Free", "1 Trading Day", "<100ms", "Create app on myapi.fyers.in. APP_ID format: XXXXXXXX-100."),
        ("Kotak Neo", "Free (Trade Free)", "24 Hours", "<120ms", "Kotak Neo API via Consumer Key, Mobile Number, Password, and 6-digit MPIN."),
        ("Upstox", "Free / Nominal", "1 Trading Day", "<100ms", "Upstox API v2 OAuth token exchange."),
        ("FlatTrade", "100% Free (Zero Brokerage)", "1 Trading Day (Auto-TOTP)", "<120ms", "Noren API with User ID, API Key, and TOTP secret."),
        ("Profitmart", "Nominal Broker Plan", "24 Hours", "<150ms", "XTS Market Data API via Symphony Fintech."),
        ("Sharekhan", "Broker API Plan", "1 Trading Day", "<150ms", "Sharekhan TradeTiger API token authentication.")
    ]
    b_table = doc.add_table(rows=len(brokers_table_data) + 1, cols=5)
    b_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    b_widths = [1.3, 1.1, 1.3, 0.7, 2.4]
    format_table_header(b_table.rows[0], b_widths, ["Broker Provider", "API Pricing", "Token Validity", "Latency", "Setup Instructions"])
    for idx, r in enumerate(brokers_table_data):
        format_table_row(b_table.rows[idx + 1], b_widths, r, is_alt=(idx % 2 == 1))

    doc.add_page_break()

    # -------------------------------------------------------------
    # SECTION 7: STEP-BY-STEP VISUAL TELEGRAM SETUP GUIDE
    # -------------------------------------------------------------
    add_heading_1(doc, "7. Step-by-Step Visual Telegram Bot Setup Guide")
    add_paragraph(doc,
        "Follow these 4 clear steps to connect Gamma Blast alerts directly to your private Telegram group or topic:"
    )

    add_heading_2(doc, "7.1 Step 1: Create Bot via @BotFather & Obtain Token")
    add_bullet(doc, "1. Open Telegram:", "Search for '@BotFather' (look for the verified blue checkmark icon).")
    add_bullet(doc, "2. Send Command:", "Type and send '/newbot'.")
    add_bullet(doc, "3. Set Display Name:", "Enter a friendly name, e.g. 'Gamma Blast Alerts'.")
    add_bullet(doc, "4. Set Username:", "Enter a unique handle ending in 'bot', e.g. 'my_gamma_blast_bot'.")
    add_bullet(doc, "5. Copy Token:", "BotFather will output your HTTP API Token. Copy this string.")

    # Embed BotFather snapshot image
    bf_img = IMG_DIR / "telegram_step1_botfather.png"
    if bf_img.exists():
        doc.add_picture(str(bf_img), width=Inches(6.8))
        caption = doc.add_paragraph()
        caption.paragraph_format.space_before = Pt(3)
        caption.paragraph_format.space_after = Pt(8)
        run_cap = caption.add_run("Figure 7.1: Telegram UI Snapshot — Creating Bot via @BotFather & Copying HTTP API Token")
        run_cap.font.name = "Calibri"
        run_cap.font.size = Pt(8.5)
        run_cap.font.italic = True
        run_cap.font.color.rgb = COLOR_GRAY

    add_heading_2(doc, "7.2 Step 2: Add Bot as Administrator to Your Group")
    add_bullet(doc, "1. Open Group Settings:", "Click group header -> Edit / Manage Group -> Administrators -> Add Administrator.")
    add_bullet(doc, "2. Select Bot:", "Search for your bot's username and add it.")
    add_bullet(doc, "3. Enable Permissions:", "Ensure 'Post Messages' (or Send Messages) permission is checked ON. Click Save.")

    add_heading_2(doc, "7.3 Step 3 & 4: Extract Numeric Chat ID and Topic ID")
    add_paragraph(doc,
        "Telegram Supergroups and Channels always have numeric IDs starting with '-100'. Topic IDs represent forum message thread numbers:"
    )

    # Embed Chat & Topic ID snapshot image
    chat_img = IMG_DIR / "telegram_step2_chat_topic_id.png"
    if chat_img.exists():
        doc.add_picture(str(chat_img), width=Inches(6.8))
        caption = doc.add_paragraph()
        caption.paragraph_format.space_before = Pt(3)
        caption.paragraph_format.space_after = Pt(8)
        run_cap = caption.add_run("Figure 7.2: Telegram UI Snapshot — Chat ID (-100...) and Topic ID Extraction Breakdown")
        run_cap.font.name = "Calibri"
        run_cap.font.size = Pt(8.5)
        run_cap.font.italic = True
        run_cap.font.color.rgb = COLOR_GRAY

    add_bullet(doc, "Chat ID Rule:", "In web.telegram.org, the URL shows: https://web.telegram.org/a/#-1001234567890_8. Your Chat ID is -1001234567890.")
    add_bullet(doc, "Topic ID Rule:", "Right click the topic header -> Copy Link -> https://t.me/c/1234567890/8. The number after the last slash is your Topic ID: 8.")

    doc.add_page_break()

    # -------------------------------------------------------------
    # SECTION 8: CLEAN ENVIRONMENT CONFIGURATION
    # -------------------------------------------------------------
    add_heading_1(doc, "8. Clean Environment Configuration (.env)")
    add_paragraph(doc,
        "All configuration is managed through a single '.env' file in the package root. All legacy OpenAlgo references "
        "have been completely removed. Here is the recommended configuration template:"
    )

    env_sample = (
        "# 1. Select Market Data Provider (nse, dhan, zerodha, angel, etc.)\n"
        "DATA_PROVIDER=nse\n"
        "DASHBOARD_PORT=8910\n\n"
        "# 2. Telegram Alert Dispatch\n"
        "TELEGRAM_ALERTS_ENABLED=false\n"
        "TELEGRAM_BOT_TOKEN=1234567890:ABCdefGHIjklMNOpqrSTUvwxYZ\n"
        "TELEGRAM_CHAT_ID=-1001234567890\n"
        "TELEGRAM_TOPIC_ID=8\n\n"
        "# 3. Broker Credentials (if DATA_PROVIDER=dhan)\n"
        "DHAN_CLIENT_ID=your_client_id_here\n"
        "DHAN_ACCESS_TOKEN=your_token_here\n"
    )
    add_code_block(doc, env_sample, title="SAMPLE .env CONFIGURATION")

    # -------------------------------------------------------------
    # SECTION 9: QUANTITATIVE BACKTEST DELIVERABLES
    # -------------------------------------------------------------
    add_heading_1(doc, "9. Quantitative Backtest Deliverables")
    add_paragraph(doc,
        "Per professional institutional standards, heavy image posters and scorecards have been stripped from the package. "
        "The complete backtest evaluation is delivered in multi-tab Excel format:"
    )
    add_bullet(doc, "Excel Model:", "reports/Gamma_Blast_Options_strategy_Report.xlsx (Multi-tab workbook containing executive summaries, yearly walk-forward breakdown, Sharpe/Sortino ratios, and raw trade logs with active formulas).")
    add_bullet(doc, "Markdown Summary:", "reports/Gamma_Blast_Options_strategy_Report.md (Executive summary report).")

    # -------------------------------------------------------------
    # SECTION 10: FAQ & OPERATIONAL RUNBOOK
    # -------------------------------------------------------------
    add_heading_1(doc, "10. Operational Runbook & Frequently Asked Questions")
    
    add_bullet(doc, "Q1: Can I run this without any broker account?", 
        "Yes! By keeping DATA_PROVIDER=nse, the scanner operates directly on official NSE India market feeds with zero login.")
    add_bullet(doc, "Q2: Does the scanner show up on my taskbar?", 
        "No. On Windows, double-clicking start_gamma_blast.bat launches via pythonw.exe in hidden window style 0, leaving zero taskbar presence.")
    add_bullet(doc, "Q3: How do I stop the scanner?", 
        "Double-click stop_gamma_blast.bat (Windows) or execute ./stop_gamma_blast.sh (Mac/Linux).")
    add_bullet(doc, "Q4: Are Telegram alerts muted by default?", 
        "Yes. Telegram alerts start in STOPPED (MUTED) mode. You can toggle them live via the dashboard top bar button or setting TELEGRAM_ALERTS_ENABLED=true in .env.")

    doc.save(str(TARGET_DOCX))
    print(f"[SUCCESS] Setup Guide successfully created at: {TARGET_DOCX}")

if __name__ == "__main__":
    main()
