export const siteBase = import.meta.env.BASE_URL.replace(/\/$/, '');
export function sitePath(path: string) { return `${siteBase}/${path.replace(/^\/+/, '')}`; }
export function routePath(path: string) { return (siteBase && path.startsWith(`${siteBase}/`) ? path.slice(siteBase.length) : path === siteBase ? '/' : path).replace(/\/$/, '') || '/'; }
