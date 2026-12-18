export const PORTAL_PAGES = ['portal', 'intelligence-search', 'global-situation', 'weapons', 'weapon-detail', 'intel-detail', 'reports', 'report-detail', 'dataset-detail'] as const;
export type PortalPage = typeof PORTAL_PAGES[number];

export function readHash(hash: string) {
  const raw = hash.slice(1);
  const question = raw.indexOf('?');
  return {
    page: question < 0 ? raw : raw.slice(0, question),
    params: new URLSearchParams(question < 0 ? '' : raw.slice(question + 1)),
  };
}

export function inPortal(page: string): page is PortalPage {
  return !page || PORTAL_PAGES.some(item => item === page);
}

export function pageUrl(page: string, params: Record<string, string | number | undefined> = {}) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') query.set(key, String(value));
  }
  return '#' + page + (query.size ? '?' + query.toString() : '');
}

export function workbenchDocument(project: string, document: string, version = '') {
  return pageUrl('library', { project, document, version });
}

