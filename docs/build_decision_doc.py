"""Generate the VendorFlow Product Decision Document (max 2 pages) as a PDF."""
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable,
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

INK = colors.HexColor("#0B1220")
BRAND = colors.HexColor("#2E2A97")
MUTED = colors.HexColor("#5C6675")
LINE = colors.HexColor("#E2E6EC")

styles = getSampleStyleSheet()

title = ParagraphStyle("title", parent=styles["Normal"], fontName="Helvetica-Bold",
                       fontSize=19, leading=22, textColor=INK, spaceAfter=2)
subtitle = ParagraphStyle("subtitle", parent=styles["Normal"], fontName="Helvetica",
                          fontSize=9.5, leading=13, textColor=MUTED, spaceAfter=2)
h = ParagraphStyle("h", parent=styles["Normal"], fontName="Helvetica-Bold",
                   fontSize=10, leading=12, textColor=BRAND, spaceBefore=8, spaceAfter=3)
body = ParagraphStyle("body", parent=styles["Normal"], fontName="Helvetica",
                      fontSize=9.2, leading=12.6, textColor=INK, alignment=TA_LEFT, spaceAfter=3)
bullet = ParagraphStyle("bullet", parent=body, leftIndent=9, bulletIndent=0, spaceAfter=1.5)
small = ParagraphStyle("small", parent=body, fontSize=8.4, leading=11, textColor=MUTED)


def P(t, s=body):
    return Paragraph(t, s)


def B(t):
    return Paragraph(f"<bullet>&bull;</bullet>&nbsp;{t}", bullet)


def bx(label, value):
    return f"<b>{label}</b> {value}"


story = []
story.append(P("VendorFlow — Product Decision Document", title))
story.append(P("MVP for structured supplier onboarding &nbsp;·&nbsp; Full Stack Product Engineer take-home &nbsp;·&nbsp; Anjali Bansal", subtitle))
story.append(Spacer(1, 3))
story.append(HRFlowable(width="100%", thickness=1, color=LINE, spaceAfter=6))

story.append(P("The problem, as I read it", h))
story.append(P(
    "Onboarding today is spread across email, spreadsheets and shared folders. The real cost isn't a single "
    "missing feature — it's the absence of one shared source of truth. Status is unclear, documents go missing, "
    "reviewers duplicate work, approvals aren't documented, and people spend their day chasing instead of deciding. "
    "The MVP's job is to replace that scatter with one structured, guarded, auditable workflow."))

story.append(P("Key assumptions", h))
story.append(B("Internal users only for the MVP (300–1,000 employees, 100–300 suppliers). No supplier-facing portal yet; supplier information is represented internally."))
story.append(B("Onboarding is gated: collect information &rarr; three independent reviews (Operations, Finance, Compliance) &rarr; one Approver decides. Reviews are advisory inputs; approval is a separate authority (segregation of duties)."))
story.append(B("Volume is modest (tens of active cases), so clarity and correctness matter more than raw scale."))
story.append(B("No real file storage, company registry, or AI provider is required — each is represented by its metadata or a mocked service behind a clean, swappable interface."))

story.append(P("Product structure", h))
story.append(P(
    "Two objects anchor everything: the <b>Supplier</b> (the company — a verifiable identity) and the "
    "<b>Onboarding Request</b> (the case that moves through the workflow). Around the case sit a document "
    "checklist, three review tasks, an approval decision, and an append-only activity log. Separating supplier "
    "identity from process keeps registry-verifiable facts apart from workflow facts. The workflow is a guarded "
    "state machine:"))
story.append(P(
    '<font name="Courier" size=8.6 color="#2E2A97">Requested &rarr; Information Collection &rarr; Review &rarr; '
    'Approval &rarr; Completed</font>, with <b>Reject</b> (terminal) and <b>Request more info</b> '
    "(loops back to collection) as exits from the Approval gate.", body))

story.append(P("Primary user journey", h))
story.append(P(
    "A Requester creates a case; the checklist and three reviews are generated automatically. Documents are "
    "gathered and the company is verified. Each reviewer completes only their own review. Once mandatory documents "
    "and all reviews are in, the case reaches Approval, where the Approver reads the AI briefing alongside the "
    "reviews and then approves, rejects, or requests more information — always with a recorded reason. Every step "
    "lands in the activity log."))

story.append(P("Feature prioritisation", h))
story.append(P(
    "I built the spine end-to-end rather than any one screen exhaustively: a dashboard showing status at a glance, "
    "a case view with the workflow rail, reviews with explicit ownership, and a guarded decision. The rule that "
    "<b>blocks approval while mandatory reviews are incomplete</b> is the single most important behaviour — it's "
    "exactly what spreadsheets can't enforce — so it lives in both the prototype and the backend, not just the UI."))

story.append(P("AI opportunities considered", h))
story.append(P(
    "I weighed summarising submissions, flagging missing or inconsistent information, drafting an approver summary, "
    "and suggesting a risk band. I shipped an <b>approver briefing</b> that combines the first three: it reads the "
    "current documents, reviews and verification status and returns a short plain-language summary plus structured "
    "flags (missing mandatory docs, review concerns, verification mismatch, high spend). It is <b>advisory only and "
    "kept out of the workflow</b> — it never changes a stage or an outcome. Deliberately excluded: auto-approval or "
    "auto-rejection. AI shortens the reviewer's reading; it does not make the decision."))

story.append(P("Important trade-offs", h))
story.append(B("<b>Single role per user</b> (vs multi-hat): unambiguous permission checks for the MVP; upgradeable to a many-to-many without changing the permission API."))
story.append(B("<b>Supplier + request created together</b>: fewer steps for the requester now; would split once one supplier can hold several concurrent requests."))
story.append(B("<b>Rule-based AI and risk scoring</b> instead of a live model: fully explainable and offline, at the cost of nuance — the right default in a compliance setting where &lsquo;why?&rsquo; must be answerable."))
story.append(B("<b>Reviews advisory, approval authoritative</b>: mirrors real segregation of duties, at the cost of one extra gate."))

story.append(P("Intentionally excluded (for now)", h))
story.append(P(
    "Supplier-facing portal and real document upload/storage; SSO / enterprise auth; notifications and email; "
    "per-supplier-type configurable workflows; reporting and analytics; multi-tenant infrastructure; and real "
    "registry / LLM connections (both mocked behind swappable interfaces). None of these change the core decision "
    "quality of the MVP; each is additive."))

story.append(P("System at a glance", h))
cellL = ParagraphStyle("cellL", parent=body, fontSize=8.4, leading=11.4, spaceAfter=0)
cellH = ParagraphStyle("cellH", parent=body, fontName="Helvetica-Bold", fontSize=8.4,
                       leading=11, textColor=BRAND, spaceAfter=0)
left = [
    Paragraph("Core objects", cellH),
    Paragraph("<b>Supplier</b> — verifiable company identity (name, registration no., country, status).", cellL),
    Paragraph("<b>Onboarding Request</b> — the case; holds stage, department, spend, risk.", cellL),
    Paragraph("<b>Document / Review / Decision / Activity</b> — checklist, three reviews, the approval, the audit log.", cellL),
]
right = [
    Paragraph("Guardrails enforced (UI + API)", cellH),
    Paragraph("Can't enter Review while mandatory documents are missing.", cellL),
    Paragraph("Can't approve while any review is incomplete.", cellL),
    Paragraph("Reviewers act only on their own review type; only the Approver decides.", cellL),
    Paragraph("Every decision requires a recorded reason; all events are logged.", cellL),
]
tbl = Table([[left, right]], colWidths=[86 * mm, 86 * mm])
tbl.setStyle(TableStyle([
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("BOX", (0, 0), (-1, -1), 0.6, LINE),
    ("INNERGRID", (0, 0), (-1, -1), 0.6, LINE),
    ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ("TOPPADDING", (0, 0), (-1, -1), 7),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FAFBFD")),
]))
story.append(tbl)
story.append(Spacer(1, 4))

story.append(P("What I'd build next", h))
story.append(B("Supplier-facing upload so suppliers submit their own information and documents."))
story.append(B("Notifications and SLA timers to remove status-chasing entirely."))
story.append(B("Configurable review requirements by supplier type and spend threshold."))
story.append(B("Swap the mocked registry and AI services for real providers behind the existing interfaces."))
story.append(B("Reporting on cycle time and per-stage bottlenecks."))

story.append(Spacer(1, 4))
story.append(HRFlowable(width="100%", thickness=0.6, color=LINE, spaceAfter=4))
story.append(P(
    "<b>On AI tool use (as asked).</b> I used an AI assistant to scaffold boilerplate — serializers, admin, seed "
    "data — and to pressure-test the workflow guards, then reviewed and shaped every product and architecture "
    "decision myself: the two-object model, the guarded state machine, the permission boundaries, and the "
    "advisory-only limit on the AI feature.", small))

doc = SimpleDocTemplate(
    "Product_Decision_Document.pdf", pagesize=A4,
    leftMargin=17 * mm, rightMargin=17 * mm, topMargin=15 * mm, bottomMargin=14 * mm,
    title="VendorFlow — Product Decision Document", author="Anjali Bansal",
)
doc.build(story)
print("built Product_Decision_Document.pdf")
