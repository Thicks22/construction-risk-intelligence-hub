'use strict';

// Curated from issuing agencies. Keep statistics in rotation order and add new entries at the end.
window.FIELD_WATCH = {
  statistics: [
    {
      value: '450', period: '2024', geography: 'New York · NYSDOT and Thruway roads',
      measure: 'Work-zone intrusions on state roads maintained by NYSDOT or the Thruway Authority.',
      takeaway: 'At the shift briefing, walk the traffic-control boundary and identify where crews can move if a vehicle enters the closed area.',
      url: 'https://www.ny.gov/work-zone-safety-awareness/automated-work-zone-speed-enforcement-program'
    },
    {
      value: '50', period: '2024', geography: 'New York State, including NYC',
      measure: 'Fatal workplace injuries in the private construction sector.',
      takeaway: 'Ask each crew lead to name the highest-consequence task for the shift and confirm the controls before starting it.',
      url: 'https://www.bls.gov/regions/northeast/news-release/fatalworkinjuries_newyork.htm'
    },
    {
      value: '12 of 24', period: '2023', geography: 'New York City',
      measure: 'Private construction-sector fatalities caused by falls, slips, or trips.',
      takeaway: 'Inspect access routes, leading edges, and temporary openings before crews move to a new work level.',
      url: 'https://www.bls.gov/regions/northeast/news-release/fatalworkinjuries_newyorkcity.htm'
    },
    {
      value: '104', period: '2011–2016', geography: 'United States',
      measure: 'Fatalities in private construction trenching and excavation, out of 130 across all industries.',
      takeaway: 'Confirm the competent person has evaluated the excavation and that required protection is in place before anyone enters.',
      url: 'https://www.osha.gov/enforcement/directives/cpl-02-00-161'
    },
    {
      value: '12.5', period: '2024', geography: 'United States',
      measure: 'Fatal work injuries per 100,000 full-time equivalent workers in transportation and material-moving occupations.',
      takeaway: 'Agree on pedestrian routes and backing procedures before trucks and equipment begin moving.',
      url: 'https://www.bls.gov/news.release/archives/cfoi_02192026.htm'
    },
    {
      value: '370', period: '2024', geography: 'United States',
      measure: 'Fatal falls, slips, and trips among workers in construction and extraction occupations.',
      takeaway: 'Check walking surfaces, ladder access, and fall protection before crews begin elevated work.',
      url: 'https://www.bls.gov/news.release/archives/cfoi_02192026.htm'
    }
  ],
  dates: [
    {
      monthDay: '03-02', type: 'Filing deadline', jurisdiction: 'Federal OSHA · Covered establishments, including private-sector USVI',
      title: 'OSHA electronic injury and illness submission',
      action: 'Risk & Safety should confirm which establishments are covered and submit their required prior-year records through the Injury Tracking Application.',
      url: 'https://www.osha.gov/laws-regs/regulations/standardnumber/1904/1904.41'
    },
    {
      date: '2027-02-16', type: 'Permit expiration', jurisdiction: 'EPA · Covered Massachusetts projects',
      title: '2022 EPA Construction General Permit expiration',
      action: 'Confirm which Massachusetts projects use EPA permit coverage and check EPA transition instructions before changing any permit or stormwater controls.',
      url: 'https://www.epa.gov/system/files/documents/2025-04/2022-cgp-permit-as-modified.pdf'
    },
    {
      monthDay: '02-01', type: 'Posting deadline', jurisdiction: 'Federal OSHA · Covered establishments, including private-sector USVI',
      title: 'Post the OSHA Form 300A annual summary',
      action: 'Have the company executive certify the prior-year summary for each covered establishment and keep it posted through April 30.',
      url: 'https://www.osha.gov/laws-regs/regulations/standardnumber/1904/1904.32'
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
