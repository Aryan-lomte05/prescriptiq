# lib/card_generator.py
"""
Generates the PrescriptIQ Transparency Card as a PDF.
Uses ReportLab. Outputs bytes (suitable for returning as a FastAPI response).

Layout (A4 portrait):
- Header: PrescriptIQ logo text + date + disclaimer line
- Section 1: Patient Symptoms (comma-separated)
- Section 2: Per-Medicine Table (one row per medicine)
- Section 3: Cost Summary Box
- Section 4: Nearest Jan Aushadhi Kendra
- Section 5: Allergy Alerts (if any)
- Footer: Full disclaimer paragraph + data sources + version dates
"""
import io
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, HRFlowable
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

# Color palette
COLOR_PRIMARY = colors.HexColor("#1B4F72")     # Dark blue
COLOR_ACCENT = colors.HexColor("#2ECC71")      # Green for savings
COLOR_ALERT = colors.HexColor("#E74C3C")       # Red for allergy alerts
COLOR_LIGHT_BG = colors.HexColor("#F2F4F4")   # Light grey for table rows
COLOR_TEXT = colors.HexColor("#2C3E50")        # Dark text
COLOR_WARNING = colors.HexColor("#E67E22")     # Amber/Orange for market outliers

DISCLAIMER_TEXT = (
    "This card presents public information only. It does not constitute medical advice "
    "or a recommendation to substitute any medicine. Always consult your doctor or "
    "pharmacist before making any changes to your prescribed treatment."
)

def generate_transparency_card_pdf(card_data: dict) -> bytes:
    """
    Args:
        card_data: A dict matching the demo prescription record format.
                   Must contain: date, symptoms, medicines (list), cost_summary,
                   and optionally nearest_kendras (list of kendra dicts).
    
    Returns:
        PDF as bytes. Caller is responsible for returning it as a file response.
    
    Per-medicine table columns:
        Medicine | Composition | Branded Price/strip | NPPA Ceiling | JA Generic | JA Price/strip | Saving | Freq. Score
    
    All columns must have headers. Use zebra striping (alternate row background).
    Allergy-flagged rows must have a red left border marker.
    
    The cost summary box must show:
        - Course total (branded vs generic)
        - 30-day projection
        - 90-day projection  
        - 180-day projection
        - Total savings highlighted in green
        - Real-world equivalent in italics
    
    Footer must list each data source on its own line with version date.
    """
    # Setup document
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm
    )
    
    story = []
    
    # Styles
    styles = getSampleStyleSheet()
    
    title_style = ParagraphStyle(
        "DocTitle",
        parent=styles["Heading1"],
        textColor=COLOR_PRIMARY,
        fontSize=20,
        leading=24,
        spaceAfter=4
    )
    
    meta_style = ParagraphStyle(
        "DocMeta",
        parent=styles["Normal"],
        textColor=COLOR_TEXT,
        fontSize=10,
        leading=14,
        alignment=TA_RIGHT
    )
    
    section_heading_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        textColor=COLOR_PRIMARY,
        fontSize=12,
        leading=16,
        spaceBefore=10,
        spaceAfter=6,
        keepWithNext=True
    )
    
    body_style = ParagraphStyle(
        "BodyTextCustom",
        parent=styles["Normal"],
        textColor=COLOR_TEXT,
        fontSize=9,
        leading=12
    )
    
    body_bold_style = ParagraphStyle(
        "BodyTextBoldCustom",
        parent=body_style,
        fontName="Helvetica-Bold"
    )
    
    table_header_style = ParagraphStyle(
        "TableHeader",
        parent=styles["Normal"],
        textColor=colors.white,
        fontSize=8,
        leading=10,
        fontName="Helvetica-Bold",
        alignment=TA_CENTER
    )
    
    table_cell_style = ParagraphStyle(
        "TableCell",
        parent=styles["Normal"],
        textColor=COLOR_TEXT,
        fontSize=8,
        leading=10,
        alignment=TA_CENTER
    )
    
    table_cell_left_style = ParagraphStyle(
        "TableCellLeft",
        parent=styles["Normal"],
        textColor=COLOR_TEXT,
        fontSize=8,
        leading=10,
        alignment=TA_LEFT
    )
    
    table_cell_bold_style = ParagraphStyle(
        "TableCellBold",
        parent=table_cell_style,
        fontName="Helvetica-Bold"
    )
    
    savings_text_style = ParagraphStyle(
        "SavingsText",
        parent=body_style,
        textColor=colors.HexColor("#27AE60"),
        fontName="Helvetica-Bold"
    )
    
    real_world_style = ParagraphStyle(
        "RealWorldEquivalent",
        parent=body_style,
        fontName="Helvetica-Oblique",
        textColor=COLOR_PRIMARY,
        spaceBefore=4
    )
    
    alert_style = ParagraphStyle(
        "AlertText",
        parent=body_style,
        textColor=COLOR_ALERT,
        fontName="Helvetica-Bold"
    )
    
    footer_style = ParagraphStyle(
        "FooterText",
        parent=styles["Normal"],
        textColor=colors.HexColor("#7F8C8D"),
        fontSize=8,
        leading=10,
        alignment=TA_CENTER
    )
    
    # 1. Header Row (Title and Meta Side-by-Side)
    date_str = card_data.get("date", datetime.today().strftime("%Y-%m-%d"))
    header_data = [
        [Paragraph("PrescriptIQ", title_style), Paragraph(f"<b>Date:</b> {date_str}<br/><b>Status:</b> Completed", meta_style)]
    ]
    header_table = Table(header_data, colWidths=[9.0 * cm, 9.0 * cm])
    header_table.setStyle(TableStyle([
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('BOTTOMPADDING', (0,0), (-1,-1), 0),
        ('TOPPADDING', (0,0), (-1,-1), 0),
        ('LEFTPADDING', (0,0), (-1,-1), 0),
        ('RIGHTPADDING', (0,0), (-1,-1), 0),
    ]))
    story.append(header_table)
    
    story.append(Spacer(1, 4))
    story.append(HRFlowable(width="100%", thickness=1.5, color=COLOR_PRIMARY, spaceAfter=8))
    
    # 2. Symptoms Section
    symptoms = card_data.get("symptoms", [])
    symptoms_text = ", ".join(symptoms) if symptoms else "None reported"
    story.append(Paragraph(f"<b>Patient Symptoms:</b> {symptoms_text}", body_style))
    story.append(Spacer(1, 10))
    
    # 3. Medicines Table Section
    story.append(Paragraph("Prescribed Medicine Transparency Analysis", section_heading_style))
    
    medicines = card_data.get("medicines", [])
    if not medicines:
        story.append(Paragraph("No medicines to display", body_style))
        story.append(Spacer(1, 10))
    else:
        # Columns: Medicine | Composition | Branded Price/strip | NPPA Ceiling | JA Generic | JA Price/strip | Saving | Freq. Score
        headers = [
            Paragraph("Medicine", table_header_style),
            Paragraph("Composition", table_header_style),
            Paragraph("Branded Price/strip", table_header_style),
            Paragraph("NPPA Ceiling/unit", table_header_style),
            Paragraph("JA Generic", table_header_style),
            Paragraph("JA Price/strip", table_header_style),
            Paragraph("Saving /strip", table_header_style),
            Paragraph("Freq. Score", table_header_style)
        ]
        
        table_rows = [headers]
        
        # Keep track of table formatting commands
        t_style_cmds = [
            ('BACKGROUND', (0, 0), (-1, 0), COLOR_PRIMARY),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor("#BDC3C7")),
        ]
        
        for idx, med in enumerate(medicines, start=1):
            comp_list = med.get("resolved_composition", [])
            if comp_list:
                comp_str = " + ".join([f"{c['salt']} {c['strength']}" for c in comp_list])
            else:
                comp_str = med.get("composition", "Unknown")
            
            # Format prices (defensive to support both backend original and frontend-mapped formats)
            branded_price = med.get("branded_price_per_strip")
            if branded_price is None:
                branded_price = med.get("brandedPrice", 0.0)
                
            nppa_ceiling = med.get("nppa_ceiling_per_unit")
            nppa_str = f"INR {nppa_ceiling:.2f}" if nppa_ceiling is not None else "N/A"
            
            ja_equiv = med.get("ja_equivalent") or med.get("generic_name") or "No generic found"
            
            ja_price = med.get("ja_price_per_strip")
            if ja_price is None:
                ja_price = med.get("genericPrice", 0.0)
            
            # Render trust badge if present
            trust_badge = med.get("trust_badge")
            ja_equiv_para_text = ja_equiv
            if trust_badge:
                who_gmp = trust_badge.get("who_gmp_certified", True)
                cdsco_exempt = trust_badge.get("cdsco_be_exempt", False)
                gmp_text = f"<br/><font color='#27AE60'><b>✓ WHO-GMP Certified</b></font>"
                be_text = "CDSCO BE-Exempt (BCS Class I/III)" if cdsco_exempt else "CDSCO BE-Verified"
                be_text_formatted = f"<br/><font color='#7F8C8D'>{be_text}</font>"
                ja_equiv_para_text = f"{ja_equiv}{gmp_text}{be_text_formatted}"
            
            saving = branded_price - ja_price if branded_price and ja_price else 0.0
            saving_str = f"INR {saving:.2f}" if saving > 0 else "INR 0.00"
            
            freq_score = med.get("symptom_frequency_score")
            freq_str = f"{freq_score}%" if freq_score is not None else "N/A"
            
            brand_name = med.get('brand_name') or med.get('inputName') or 'Unknown'
            
            # Construct branded price cell text, appending outlier info if applicable
            branded_price_cell_text = f"INR {branded_price:.2f}"
            market_context = med.get("market_context") or med.get("marketContext")
            if market_context and market_context.get("is_outlier"):
                context_copy = market_context.get("context_copy")
                branded_price_cell_text += f"<br/><br/><font color='#E67E22'><b>{context_copy}</b></font>"

            row = [
                Paragraph(f"<b>{brand_name}</b>", table_cell_left_style),
                Paragraph(comp_str, table_cell_left_style),
                Paragraph(branded_price_cell_text, table_cell_style),
                Paragraph(nppa_str, table_cell_style),
                Paragraph(ja_equiv_para_text, table_cell_left_style),
                Paragraph(f"INR {ja_price:.2f}" if ja_price else "N/A", table_cell_style),
                Paragraph(f"<b>{saving_str}</b>", table_cell_bold_style),
                Paragraph(freq_str, table_cell_style)
            ]
            table_rows.append(row)
            
            # Zebra striping
            if idx % 2 == 0:
                t_style_cmds.append(('BACKGROUND', (0, idx), (-1, idx), COLOR_LIGHT_BG))
                
            # Allergy alert formatting (Red left border)
            if med.get("allergy_flag"):
                t_style_cmds.append(('LINEBEFORE', (0, idx), (0, idx), 3.0, COLOR_ALERT))
                t_style_cmds.append(('BACKGROUND', (0, idx), (-1, idx), colors.HexColor("#FDEDEC")))
                
        col_widths = [2.2 * cm, 3.2 * cm, 1.8 * cm, 1.8 * cm, 3.2 * cm, 1.8 * cm, 1.8 * cm, 2.2 * cm]
        med_table = Table(table_rows, colWidths=col_widths)
        med_table.setStyle(TableStyle(t_style_cmds))
        story.append(med_table)
        story.append(Spacer(1, 10))
        
    # 4. Cost Summary Box Section
    story.append(Paragraph("Estimated Cost Savings Projections", section_heading_style))
    cost = card_data.get("cost_summary", {})
    
    # Estimate the maximum duration_days of medicines to use as the course_days scale
    duration_days = 30
    if medicines:
        durations = [m.get("duration_days", 0) for m in medicines if m.get("duration_days")]
        if durations:
            duration_days = max(durations)
            
    # Compute consistent rows: branded, generic, savings
    branded_course = cost.get("branded_course_total", 0.0)
    generic_course = cost.get("generic_course_total", 0.0)
    savings_course = cost.get("savings_course", branded_course - generic_course)
    
    # We retrieve from cost or compute dynamically using the mathematical constraint
    def compute_cost_metrics(days, course_days, branded_c, savings_val):
        factor = days / (course_days or 30)
        branded_proj = branded_c * factor
        generic_proj = branded_proj - savings_val
        if generic_proj < 0:
            generic_proj = 0
            branded_proj = savings_val
        return branded_proj, generic_proj, savings_val

    s30 = cost.get("savings_30_days", savings_course * (30 / duration_days))
    s90 = cost.get("savings_90_days", savings_course * (90 / duration_days))
    s180 = cost.get("savings_180_days", savings_course * (180 / duration_days))
    
    b30, g30, s30 = compute_cost_metrics(30, duration_days, branded_course, s30)
    b90, g90, s90 = compute_cost_metrics(90, duration_days, branded_course, s90)
    b180, g180, s180 = compute_cost_metrics(180, duration_days, branded_course, s180)
    
    cost_table_rows = [
        [
            Paragraph("<b>Duration</b>", body_bold_style),
            Paragraph("<b>Branded Route Cost</b>", body_bold_style),
            Paragraph("<b>Generic Route Cost</b>", body_bold_style),
            Paragraph("<b>Total Savings</b>", body_bold_style)
        ],
        [
            Paragraph(f"Prescribed Course ({duration_days} days)", body_style),
            Paragraph(f"INR {branded_course:.2f}", body_style),
            Paragraph(f"INR {generic_course:.2f}", body_style),
            Paragraph(f"INR {savings_course:.2f}", savings_text_style)
        ],
        [
            Paragraph("30-Day Projection", body_style),
            Paragraph(f"INR {b30:.2f}", body_style),
            Paragraph(f"INR {g30:.2f}", body_style),
            Paragraph(f"INR {s30:.2f}", savings_text_style)
        ],
        [
            Paragraph("90-Day Projection", body_style),
            Paragraph(f"INR {b90:.2f}", body_style),
            Paragraph(f"INR {g90:.2f}", body_style),
            Paragraph(f"INR {s90:.2f}", savings_text_style)
        ],
        [
            Paragraph("180-Day Projection", body_style),
            Paragraph(f"INR {b180:.2f}", body_style),
            Paragraph(f"INR {g180:.2f}", body_style),
            Paragraph(f"INR {s180:.2f}", savings_text_style)
        ]
    ]
    
    cost_table = Table(cost_table_rows, colWidths=[5.5 * cm, 4.2 * cm, 4.2 * cm, 4.1 * cm])
    cost_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), COLOR_LIGHT_BG),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor("#BDC3C7")),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
    ]))
    story.append(cost_table)
    
    real_world_eq = cost.get("real_world_equivalent", "")
    if real_world_eq:
        story.append(Paragraph(f"<b>Real-World Savings Value:</b> <i>{real_world_eq}</i>", real_world_style))
    story.append(Spacer(1, 10))
    
    # 5. Nearest Jan Aushadhi Kendra Section
    story.append(Paragraph("Nearest Jan Aushadhi Kendras", section_heading_style))
    kendras = card_data.get("nearest_kendras", [])
    if not kendras:
        story.append(Paragraph("No kendra locations supplied or found for this search.", body_style))
    else:
        kendra_list = []
        for idx, k in enumerate(kendras, start=1):
            k_text = (
                f"<b>{idx}. {k.get('name', 'Kendra')}</b> — Distance: {k.get('distance_km', '0.0')} km<br/>"
                f"Address: {k.get('address', 'N/A')}, Pincode: {k.get('pincode', 'N/A')}, "
                f"District: {k.get('district', 'N/A')}, State: {k.get('state', 'N/A')}"
            )
            kendra_list.append([Paragraph(k_text, body_style)])
            
        kendra_table = Table(kendra_list, colWidths=[18.0 * cm])
        kendra_table.setStyle(TableStyle([
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ]))
        story.append(kendra_table)
    story.append(Spacer(1, 10))
    
    # 6. Allergy Alerts Section (Only visible if any medicine is flagged)
    allergy_medicines = [m for m in medicines if m.get("allergy_flag")]
    if allergy_medicines:
        story.append(Paragraph("Active Allergy / Sensitivity Warnings", section_heading_style))
        alerts_list = []
        for m in allergy_medicines:
            alert = m.get("allergy_alert", {})
            comp = alert.get("composition", m.get("brand_name", ""))
            sens = alert.get("declared_sensitivity", "beta-blockers")
            alert_text = alert.get("alert_text", f"Contains {comp} which overlaps with your declared profile for {sens}.")
            resolution = alert.get("resolution", "Mention this to your pharmacist or at your next consultation.")
            
            warning_text = (
                f"<b>WARNING:</b> {alert_text}<br/>"
                f"<i>Resolution:</i> {resolution}"
            )
            alerts_list.append([Paragraph(warning_text, alert_style)])
            
        alerts_table = Table(alerts_list, colWidths=[18.0 * cm])
        alerts_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor("#FDEDEC")),
            ('GRID', (0, 0), (-1, -1), 1.0, COLOR_ALERT),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('LEFTPADDING', (0, 0), (-1, -1), 8),
            ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ]))
        story.append(alerts_table)
        story.append(Spacer(1, 10))
        
    # 7. Footer & Data Sources
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#BDC3C7"), spaceBefore=10, spaceAfter=8))
    
    # Grounding metadata sources
    sources_meta = card_data.get("data_source_metadata", {})
    sources_lines = []
    if sources_meta:
        for key, val in sources_meta.items():
            sources_lines.append(f"<b>{key.capitalize()} Source:</b> {val}")
    else:
        sources_lines = [
            "<b>Medicines:</b> Indian Medicine Dataset v2.1",
            "<b>NPPA Ceiling Prices:</b> NPPA IPDMS Schedule-I March 2025",
            "<b>Jan Aushadhi Equivalents:</b> PMBJP Catalog 2025",
            "<b>Symptom Matching:</b> BODHI Ontology 2026"
        ]
    
    sources_paragraph = " | ".join(sources_lines)
    story.append(Paragraph(sources_paragraph, footer_style))
    story.append(Spacer(1, 4))
    story.append(Paragraph("<b>Bio-equivalence certification basis:</b> PMBI Manufacturer Empanelment Guidelines; CDSCO Bioequivalence Guidelines 2019", footer_style))
    story.append(Spacer(1, 4))
    story.append(Paragraph("Market price comparison basis: listed retail prices across branded medicines for the same composition. Not based on real prescribing volume data.", footer_style))
    story.append(Spacer(1, 6))
    story.append(Paragraph(DISCLAIMER_TEXT, footer_style))
    
    # Build document
    doc.build(story)
    
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes
