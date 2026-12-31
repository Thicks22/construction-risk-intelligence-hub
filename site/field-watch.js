'use strict';

// Curated regulatory dates and updates from issuing agencies.
window.FIELD_WATCH = {
  // Verified December 31, 2026. Use a fixed date for a particular
  // registration/reporting year or a weekend-adjusted filing; do not roll
  // those entries forward without rechecking the issuing agency.
  dates: [
    {
      date: '2026-12-31', type: 'Registration deadline', jurisdiction: 'UCR · Covered interstate motor carriers and other UCR entities',
      title: 'Complete 2027 Unified Carrier Registration (UCR) and payment',
      action: 'Confirm whether each entity is subject to UCR and complete registration and payment before January 1, 2027. A missed cutoff does not cancel the obligation; the fee remains due.',
      url: 'https://plan.ucr.gov/fee-brackets/'
    },
    {
      date: '2026-12-31', type: 'Renewal deadline', jurisdiction: 'New York · NY-based IFTA licensees',
      title: 'Renew 2027 New York IFTA credentials',
      action: 'Renew the license and decals by December 31. Only carriers that applied for 2027 renewal may continue displaying their 2026 credentials through February 28, 2027.',
      url: 'https://www.tax.ny.gov/bus/ifta/ifta-renewal.htm'
    },
    {
      monthDay: '02-01', type: 'Posting deadline', jurisdiction: 'Federal OSHA · Covered establishments, including private-sector USVI',
      title: 'Post the OSHA Form 300A annual summary',
      action: 'Review and reconcile the prior-year OSHA 300 Log, including zero-case establishments; have a qualified company executive certify the summary and physically post it where employees can see it through April 30. This obligation is separate from electronic filing.',
      url: 'https://www.osha.gov/laws-regs/regulations/standardnumber/1904/1904.32'
    },
    {
      date: '2027-02-01', type: 'Filing deadline', jurisdiction: 'New York · HUT registrants with a return period ending December 31',
      title: 'Report New York Highway Use Tax (HUT)',
      action: 'Confirm the assigned monthly, quarterly or annual filing period and any required tax payment. The usual January 31 deadline falls on Sunday in 2027, so a return for the period ending December 31 is due Monday, February 1. File even if no tax is due when required.',
      url: 'https://www.tax.ny.gov/bus/hut/webfile.htm'
    },
    {
      date: '2027-02-01', type: 'Filing deadline', jurisdiction: 'New York · NY-based IFTA licensees',
      title: 'Submit Q4 2026 International Fuel Tax Agreement (IFTA) return',
      action: 'Reconcile qualified-vehicle mileage and fuel records; file and pay any tax due for October–December 2026, even if the return is a no-operations return. January 31 is Sunday, so the due date moves to February 1.',
      url: 'https://www.tax.ny.gov/pdf/publications/fuel/pub536.pdf#page=13'
    },
    {
      date: '2027-02-16', type: 'Permit expiration', jurisdiction: 'EPA · Covered Massachusetts projects',
      title: '2022 EPA Construction General Permit expiration',
      action: 'Confirm which Massachusetts projects use EPA permit coverage and check EPA transition instructions before changing any permit or stormwater controls.',
      url: 'https://www.epa.gov/system/files/documents/2025-04/2022-cgp-permit-as-modified.pdf'
    },
    {
      monthDay: '03-01', type: 'Filing deadline', jurisdiction: 'EPA / state and territory · Facilities subject to EPCRA Section 312',
      title: 'Annual hazardous chemical inventory (Tier II) reporting',
      action: 'Identify facilities, yards and terminals with chemicals at applicable reporting thresholds; verify local filing procedures and any lower thresholds. Submit the prior-year inventory to the state or territorial emergency response commission, local emergency planning committee and fire department as applicable.',
      url: 'https://www.epa.gov/epcra/tier-ii-forms-and-instructions'
    },
    {
      monthDay: '03-02', type: 'Filing deadline', jurisdiction: 'Federal OSHA · Covered establishments, including private-sector USVI',
      title: 'OSHA electronic injury and illness submission',
      action: 'Risk & Safety should confirm each establishment’s coverage by size and industry and submit the required prior-year data through ITA. The annual submission window opens January 2; OSHA introduced an optional fillable PDF upload in its 2027 collection guidance. See the recordkeeping guidance in the OSHA Intelligence Center; electronic filing does not replace Form 300A posting.',
      url: 'https://www.osha.gov/laws-regs/regulations/standardnumber/1904/1904.41'
    },
    {
      monthDay: '03-15', type: 'Filing deadline', jurisdiction: 'FMCSA · Employers receiving a January reporting request',
      title: 'Submit requested DOT drug and alcohol testing MIS summary',
      action: 'Check whether FMCSA sent the employer a January request under 49 CFR 382.403. If selected, certify the prior-year testing summary and ensure FMCSA receives it by March 15. This is not a universal annual submission deadline.',
      url: 'https://www.ecfr.gov/current/title-49/subtitle-B/chapter-III/subchapter-B/part-382/subpart-D/section-382.403'
    }
  ],
  updates: [
    {
      id: 'electrical-records', status: 'Agency Notice', jurisdiction: 'Federal OSHA · U.S. electrical construction',
      title: 'Electrical transmission, distribution and protective equipment records',
      action: 'Electrical Safety should review whether the existing recordkeeping and certification requirements create burdens worth raising with OSHA.',
      date: '2027-01-19', type: 'Public comment deadline',
      calendarAction: 'Send any comments on electrical recordkeeping burdens to OSHA by this date.',
      url: 'https://www.govinfo.gov/content/pkg/FR-2026-11-18/pdf/2026-23486.pdf'
    },
    {
      id: 'harlem-drawbridge', status: 'Proposed', jurisdiction: 'USCG · Harlem River, NYC',
      title: 'Macombs Dam Bridge drawbridge operating change',
      action: 'Marine Operations should track the Coast Guard decision before scheduling any vessel movements that require the drawbridge to open.',
      url: 'https://www.govinfo.gov/content/pkg/FR-2026-11-06/pdf/2026-22734.pdf'
    },
    {
      id: 'ny-work-zones', status: 'Enforcement Program', jurisdiction: 'New York · NYSDOT, Thruway, MTA and Bridge Authority properties',
      title: 'Expanded automated work-zone speed enforcement',
      action: 'Dispatch should check posted corridor deployments and remind drivers that citations can go to the registered vehicle owner.',
      url: 'https://www.ny.gov/work-zone-safety-awareness/automated-work-zone-speed-enforcement-program'
    },
    {
      id: 'fleet-ucr', status: 'Agency Announcement', jurisdiction: 'U.S. · Carriers subject to UCR',
      title: 'UCR Board recommends a January 1 start to 2027 enforcement',
      action: 'Fleet should confirm 2027 registration for covered interstate operations and check the enforcement timing in the states where vehicles run.',
      url: 'https://plan.ucr.gov/ucr-dispatch-december-2026/#2027-enforcement'
    },
    {
      id: 'epa-cgp', status: 'Proposed', jurisdiction: 'EPA · Areas where EPA administers the construction permit',
      title: 'Proposed 2027 Construction General Permit',
      action: 'Environmental leads should monitor the final permit and transition instructions for affected projects, including EPA-covered Massachusetts sites.',
      url: 'https://www.epa.gov/npdes/proposed-2027-construction-general-permit-cgp-and-related-documents'
    },
    {
      id: 'heat-rule', status: 'Proposed', jurisdiction: 'Federal OSHA · U.S., including private-sector USVI',
      title: 'Federal heat injury and illness prevention rulemaking',
      action: 'Keep existing heat controls in place and track the docket for any finalized requirements affecting outdoor and indoor crews.',
      url: 'https://www.osha.gov/heat-exposure/rulemaking'
    }
  ]
};
