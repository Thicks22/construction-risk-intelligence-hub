'use strict';

(() => {
  const directory = 'https://811beforeyoudig.com/811-in-your-state/';
  const priority = ['NY','CT','MA','ME','PA','GA','FL','VI','NJ','OH'];
  const states = Object.entries({
    AL:'Alabama',AK:'Alaska',AZ:'Arizona',AR:'Arkansas',CA:'California',CO:'Colorado',CT:'Connecticut',
    DE:'Delaware',FL:'Florida',GA:'Georgia',HI:'Hawaii',ID:'Idaho',IL:'Illinois',IN:'Indiana',IA:'Iowa',
    KS:'Kansas',KY:'Kentucky',LA:'Louisiana',ME:'Maine',MD:'Maryland',MA:'Massachusetts',MI:'Michigan',
    MN:'Minnesota',MS:'Mississippi',MO:'Missouri',MT:'Montana',NE:'Nebraska',NV:'Nevada',
    NH:'New Hampshire',NJ:'New Jersey',NM:'New Mexico',NY:'New York',NC:'North Carolina',
    ND:'North Dakota',OH:'Ohio',OK:'Oklahoma',OR:'Oregon',PA:'Pennsylvania',RI:'Rhode Island',
    SC:'South Carolina',SD:'South Dakota',TN:'Tennessee',TX:'Texas',UT:'Utah',VT:'Vermont',
    VA:'Virginia',WA:'Washington',WV:'West Virginia',WI:'Wisconsin',WY:'Wyoming',VI:'U.S. Virgin Islands',
  });
  const digSafe = ['Dig Safe','https://www.digsafe.com/'];
  const references = {
    NY:{
      centers:[['New York 811 · NYC and Long Island','https://newyork-811.com/'],['UDig NY · Upstate','https://udigny.org/']],
      law:['16 NYCRR § 753-3.1 · regulation text via Cornell LII','https://www.law.cornell.edu/regulations/new-york/16-NYCRR-753-3.1'],
      agency:['New York DPS Part 753 enforcement','https://documents.dps.ny.gov/public/ExternalEnforcementRequest/ExternalEnforcementRequestForm'],
      notice:'Ordinary excavation notice is due at least two and no more than ten working days before commencement, excluding the day of the call.',
    },
    CT:{
      centers:[['Call Before You Dig','https://cbyd.com/']],
      agency:['Connecticut PURA current provisions','https://portal.ct.gov/pura/gas-pipeline-safety/call-before-you-dig/cbyd-current-provisions'],
      notice:'For nonemergency excavation, at least two full days, excluding Saturdays, Sundays and holidays, and no more than 30 days before work.',

    },
    MA:{
      centers:[digSafe],agency:['Massachusetts DPU Dig Safe','https://www.mass.gov/dig-safe'],
      law:['Massachusetts General Laws ch. 82, § 40A','https://malegislature.gov/Laws/GeneralLaws/PartI/TitleXIV/Chapter82/Section40A'],
      notice:'Generally at least 72 hours, excluding Saturdays, Sundays and legal holidays, and no more than 30 days before excavation.',
    },
    ME:{
      centers:[digSafe],agency:['Maine Public Utilities Commission','https://www.maine.gov/mpuc/'],
      law:['23 M.R.S. § 3360-A','https://legislature.maine.gov/statutes/23/title23sec3360-A.html'],
      notice:'Generally at least three business days and no more than 30 calendar days before starting excavation. The statute includes exceptions.',
    },
    PA:{
      centers:[['Pennsylvania One Call System','https://www.pa1call.org/']],
      law:['Pennsylvania Act 287','https://www.palegis.us/statutes/unconsolidated/law-information?sessYr=1974&sessInd=0&lawNum=0287'],
    },
    GA:{centers:[['Georgia 811','https://georgia811.com/']]},
    FL:{
      centers:[['Sunshine 811','https://sunshine811.com/']],
      law:['Florida Statutes § 556.105','https://www.leg.state.fl.us/statutes/index.cfm?App_mode=Display_Statute&URL=0500-0599/0556/Sections/0556.105.html'],
      notice:'Generally at least two full business days for work outside state waters and ten full business days for excavation or demolition beneath state waters.',
    },
    VI:{agency:['USVI Department of Public Works','https://dpw.vi.gov/']},
  };
  let publicReferences = {};
  const search = document.getElementById('utility-state-search');
  const select = document.getElementById('utility-jurisdiction');
  const panel = document.getElementById('utility-guidance');
  const count = document.getElementById('utility-state-count');
  const make = (tag, text) => Object.assign(document.createElement(tag), {textContent:text});
  const anchor = ([label,url]) => Object.assign(make('a',label), {href:url});
  const row = (list,label,content) => {
    const value = document.createElement('dd');
    value.append(...(Array.isArray(content) ? content : [content]));
    list.append(make('dt',label),value);
  };

  function show() {
    panel.replaceChildren();
    if (!select.value) return;
    const code = select.value;
    const territory = code === 'VI';
    const reference = references[code] || {};
    const publicReference = publicReferences[code] || {};
    const list = document.createElement('dl');
    const review = 'Needs review against the current rule and the locate center before digging.';
    const centers = reference.centers || (territory ? [] : [['Find the state one-call center',directory]]);
    if (publicReference.system && !territory) row(list,'One-call system name',publicReference.system);
    row(list,'Locate coordination',centers.length ?
      centers.flatMap((item,index) => index ? [' · ',anchor(item)] : [anchor(item)]) :
      'Territorial locate procedure requires confirmation. Contact the permitting authority and the affected facility operators directly.');
    row(list,'Statutory notice window',reference.notice || review);
    row(list,'Subcontractor ticket classification and responsibility',
      'Needs review. Confirm whether the actual excavator must hold a separate ticket or may be identified on another request under the applicable rule.');
    row(list,'Field planning guidance',territory ?
      'Confirm local procedures, facility owners, and clearances for the island and project.' :
      'Confirm the work limits, ticket responsibility, utility responses, and private facilities before excavation.');
    const authority = reference.law || publicReference.authority;
    const authorityLinks = [authority,reference.agency].filter(Boolean);
    row(list,'Statute or regulator',authorityLinks.length ?
      authorityLinks.flatMap((item,index) => index ? [' · ',anchor(item)] : [anchor(item)]) :
      [anchor(['Find the local authority through the state directory',directory])]);
    const training = [publicReference.training,['OSHA excavation guidance','https://www.osha.gov/trenching-excavation'],
      ['Utility locating toolbox talk','toolbox-talks.html#utility-locating']].filter(Boolean);
    row(list,territory ? 'Permitting and training resources' : 'Training and directions',
      training.flatMap((item,index) => index ? [' · ',anchor(item)] : [anchor(item)]));
    if (publicReference.operator) row(list,'Utility operator',[anchor(publicReference.operator)]);
    row(list,'Reference dates',reference.notice ?
      'Guide prepared August 27, 2026. Notice provision checked December 18, 2026.' :
      'Guide prepared August 27, 2026. Jurisdiction-specific requirements pending verification.');
    panel.append(make('h3',select.selectedOptions[0].textContent),list);
  }

  function filter() {
    const current = select.value || 'NY';
    const term = search.value.toLowerCase().replace(/[^a-z0-9 ]/g,'').trim();
    const ordered = [...priority,...states.map(([code]) => code).filter(code => !priority.includes(code))]
      .map(code => states.find(([key]) => key === code));
    const matches = ordered.filter(([code,name]) => !term || code.toLowerCase() === term ||
      name.toLowerCase().replace(/[^a-z0-9 ]/g,'').includes(term) ||
      (code === 'VI' && ['usvi','virgin islands','st thomas','st croix','st john'].includes(term)));
    select.replaceChildren(...matches.map(([code,name]) => new Option(name,code)));
    select.disabled = matches.length === 0;
    if (matches.some(([code]) => code === current)) select.value = current;
    count.textContent = matches.length ? matches.length + (matches.length === 1 ? ' jurisdiction' : ' jurisdictions') : 'No jurisdictions match your search.';
    show();
  }
  search.addEventListener('input',filter);
  select.addEventListener('change',show);
  filter();
  fetch('underground-public-references.json?v=1').then(response => {
    if (!response.ok) throw new Error('Public lookup links unavailable');
    return response.json();
  }).then(records => {
    publicReferences = records;
    show();
  }).catch(() => { /* Retain the built-in authority and directory links. */ });
})();
