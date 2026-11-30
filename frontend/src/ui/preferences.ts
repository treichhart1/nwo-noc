export type Theme = 'dark' | 'light'
export function preference<T>(key: string, fallback: T): T {
  try { const value = localStorage.getItem('noc.ui.' + key); return value === null ? fallback : JSON.parse(value) }
  catch { return fallback }
}
export function remember(key: string, value: unknown) {
  try { localStorage.setItem('noc.ui.' + key, JSON.stringify(value)) } catch { /* Preferences are optional in restricted browsers. */ }
}
