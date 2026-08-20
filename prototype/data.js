/* ============================================================================
   data.js — configuration constants and the in-memory sample dataset.
   The brief asks for a frontend-only prototype with realistic mock data, so the
   "database" lives here. Keeping the sample data in its own module separates it
   cleanly from the application behaviour in app.js
   ========================================================================== */

const STAGES = ["requested", "information_collection", "review", "approval", "completed"];
const STAGE_LABEL = {
  requested: "Requested", information_collection: "Information Collection",
  review: "Review", approval: "Approval", completed: "Completed", rejected: "Rejected",
};
const REVIEW_TYPES = ["operations", "finance", "compliance"];
const REVIEW_LABEL = { operations: "Operations", finance: "Finance", compliance: "Compliance" };
const DOC_LABEL = {
  registration: "Company registration", insurance: "Insurance certificate",
  bank_details: "Bank details", tax_info: "Tax information",
  compliance_questionnaire: "Compliance questionnaire",
};
// [type, mandatory] — the standard checklist created for every new supplier.
const DOC_SET = [
  ["registration", true], ["insurance", true], ["bank_details", true],
  ["tax_info", true], ["compliance_questionnaire", false],
];
const PEOPLE = {
  requester: { name: "Rita Reyes", initials: "RR" },
  operations: { name: "Owen Osei", initials: "OO" },
  finance: { name: "Fiona Fitz", initials: "FF" },
  compliance: { name: "Colin Cole", initials: "CC" },
  approver: { name: "Anya Ahmed", initials: "AA" },
};
const TYPE_LABEL = {
  goods: "Goods", services: "Services", software: "Software / SaaS",
  consulting: "Consulting", other: "Other",
};

/* ---- small builders used to construct the sample data ---- */
const now = () => new Date();
const daysAgo = (n) => { const d = new Date(); d.setDate(d.getDate() - n); return d; };

let refCounter = 4;
const newRef = () => `VF-2026-${String(++refCounter).padStart(4, "0")}`;

function seedDocs(mode) {
  return DOC_SET.map(([type, mandatory]) => {
    let status = "received";
    if (mode === "partial" && (type === "insurance" || type === "bank_details")) status = "missing";
    if (mode === "none") status = "missing";
    return { type, label: DOC_LABEL[type], mandatory, status };
  });
}

function seedReviews(done) {
  return REVIEW_TYPES.map((type) => ({
    type, label: REVIEW_LABEL[type],
    status: done.includes(type) ? "complete" : "pending",
    outcome: done.includes(type) ? "pass" : "not_set",
    owner: done.includes(type) ? PEOPLE[type].name : null,
    completedAt: done.includes(type) ? now() : null,
  }));
}

/* ---- sample onboarding cases, one per workflow stage ---- */
const CASES = [
  {
    id: 1, ref: "VF-2026-0001",
    supplier: {
      legalName: "Northwind Logistics Ltd", type: "services", registrationNumber: "SC-449182",
      registeredCountry: "United Kingdom", companyStatus: "active", verificationStatus: "verified",
      contactName: "Priya Shah", contactEmail: "priya@northwind.example",
    },
    department: "Operations", spend: 42000, stage: "information_collection",
    businessReason: "Regional courier partner for the North depot to cut delivery lead times.",
    documents: seedDocs("all"), reviews: seedReviews([]), aiSummary: null, decision: null,
    activity: [
      { actor: "Rita Reyes", desc: "Onboarding request created for Northwind Logistics Ltd.", at: daysAgo(4) },
      { actor: "System", desc: "Company verification: verified (status 'active', United Kingdom).", at: daysAgo(4) },
      { actor: "Rita Reyes", desc: "Stage moved to Information Collection.", at: daysAgo(3) },
    ],
  },
  {
    id: 2, ref: "VF-2026-0002",
    supplier: {
      legalName: "Brightloom Software Inc", type: "software", registrationNumber: "SC-771020",
      registeredCountry: "United States", companyStatus: "active", verificationStatus: "verified",
      contactName: "Dan Meyer", contactEmail: "dan@brightloom.example",
    },
    department: "Engineering", spend: 128000, stage: "review",
    businessReason: "Annual licence for the analytics platform used by the data team.",
    documents: seedDocs("all"), reviews: seedReviews(["operations", "finance"]), aiSummary: null, decision: null,
    activity: [
      { actor: "Rita Reyes", desc: "Onboarding request created for Brightloom Software Inc.", at: daysAgo(8) },
      { actor: "System", desc: "Company verification: verified (status 'active', United States).", at: daysAgo(8) },
      { actor: "Rita Reyes", desc: "Stage moved to Review.", at: daysAgo(6) },
      { actor: "Owen Osei", desc: "Operations review completed (pass).", at: daysAgo(5) },
      { actor: "Fiona Fitz", desc: "Finance review completed (pass).", at: daysAgo(2) },
    ],
  },
  {
    id: 3, ref: "VF-2026-0003",
    supplier: {
      legalName: "Cedar & Vine Consulting", type: "consulting", registrationNumber: "SC-330561",
      registeredCountry: "Ireland", companyStatus: "active", verificationStatus: "verified",
      contactName: "Mara Byrne", contactEmail: "mara@cedarvine.example",
    },
    department: "Strategy", spend: 265000, stage: "approval",
    businessReason: "Market-entry advisory engagement for the EU expansion programme.",
    documents: seedDocs("all"), reviews: seedReviews(["operations", "finance", "compliance"]),
    aiSummary: null, decision: null,
    activity: [
      { actor: "Rita Reyes", desc: "Onboarding request created for Cedar & Vine Consulting.", at: daysAgo(12) },
      { actor: "System", desc: "Company verification: verified (status 'active', Ireland).", at: daysAgo(12) },
      { actor: "Rita Reyes", desc: "Stage moved to Review.", at: daysAgo(9) },
      { actor: "Owen Osei", desc: "Operations review completed (pass).", at: daysAgo(7) },
      { actor: "Fiona Fitz", desc: "Finance review completed (concerns).", at: daysAgo(5) },
      { actor: "Colin Cole", desc: "Compliance review completed (pass).", at: daysAgo(3) },
      { actor: "Rita Reyes", desc: "Stage moved to Approval.", at: daysAgo(2) },
    ],
  },
  {
    id: 4, ref: "VF-2026-0004",
    supplier: {
      legalName: "Harbour Supplies Co", type: "goods", registrationNumber: "SC-118834",
      registeredCountry: "", companyStatus: "", verificationStatus: "not_checked",
      contactName: "Leo Park", contactEmail: "leo@harboursupplies.example",
    },
    department: "Facilities", spend: 9000, stage: "requested",
    businessReason: "Office consumables and pantry supplies for the London office.",
    documents: seedDocs("partial"), reviews: seedReviews([]), aiSummary: null, decision: null,
    activity: [
      { actor: "Rita Reyes", desc: "Onboarding request created for Harbour Supplies Co.", at: daysAgo(1) },
    ],
  },
];
// Reflect the "concerns" outcome recorded in Cedar & Vine's finance review.
CASES[2].reviews.find((r) => r.type === "finance").outcome = "concerns";
