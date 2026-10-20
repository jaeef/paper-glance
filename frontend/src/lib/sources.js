/** Display names and filter options for every free, keyless source. */
export const SOURCE_NAMES = {
  openaire: 'OpenAIRE',
  openreview: 'OpenReview',
  hal: 'HAL',
  arxiv: 'arXiv',
  inspire: 'INSPIRE-HEP',
  epmc: 'Europe PMC',
  doaj: 'DOAJ',
}

export const SOURCE_OPTIONS = [
  { value: 'all', label: 'All sources' },
  { value: 'openaire', label: 'OpenAIRE - broadest' },
  { value: 'openreview', label: 'OpenReview - ML conference papers' },
  { value: 'hal', label: 'HAL - direct PDFs, CS/ML' },
  { value: 'arxiv', label: 'arXiv - preprints' },
  { value: 'inspire', label: 'INSPIRE-HEP - physics' },
  { value: 'epmc', label: 'Europe PMC - life sciences' },
  { value: 'doaj', label: 'DOAJ - open-access journals' },
]
