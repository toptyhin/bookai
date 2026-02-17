const AUTH_BASE = 'http://localhost/api/v1/auth'
const LIBRARY_BASE = 'http://localhost/api/v1/library'
const DIARY_BASE = 'http://localhost/api/v1/diary'

function getToken(): string | null {
  return localStorage.getItem('token')
}

export async function authFetch(
  path: string,
  options: RequestInit = {}
): Promise<Response> {
  const token = getToken()
  const headers: HeadersInit = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string>),
  }
  if (token) {
    (headers as Record<string, string>)['Authorization'] = `Bearer ${token}`
  }
  return fetch(`${AUTH_BASE}${path}`, { ...options, headers })
}

export async function libraryFetch(
  path: string,
  options: RequestInit = {}
): Promise<Response> {
  const token = getToken()
  const headers: HeadersInit = {
    ...(options.headers as Record<string, string>),
  }
  if (token) {
    (headers as Record<string, string>)['Authorization'] = `Bearer ${token}`
  }
  return fetch(`${LIBRARY_BASE}${path}`, { ...options, headers })
}

export async function register(
  email: string,
  password: string
): Promise<{ id: number; email: string; created_at: string }> {
  const res = await authFetch('/register', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
  })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error(data.detail ?? 'Registration failed')
  }
  return res.json()
}

export async function login(
  email: string,
  password: string
): Promise<{ access_token: string; token_type: string }> {
  const body = new URLSearchParams({ username: email, password })
  const res = await fetch(`${AUTH_BASE}/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: body.toString(),
  })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error(data.detail ?? 'Login failed')
  }
  return res.json()
}

export async function fetchMe(): Promise<{ id: number; email: string; created_at: string }> {
  const res = await authFetch('/me')
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error(data.detail ?? 'Failed to fetch user')
  }
  return res.json()
}

// Library API (books)
export interface BookListItem {
  id: string
  title: string
  author: string
  status: string
  metadata?: Record<string, unknown>
}

export interface BookListResponse {
  items: BookListItem[]
  total: number
  skip: number
  limit: number
}

export interface CharacterPreview {
  id: string
  name: string
  importance_rank: number
}

export interface BookDetailResponse {
  id: string
  title: string
  author: string
  status: string
  file_url: string
  metadata?: Record<string, unknown>
  characters?: CharacterPreview[] | null
}

export async function uploadBook(file: File): Promise<{ book_id: string; status: string }> {
  const form = new FormData()
  form.append('file', file)
  const token = getToken()
  const headers: HeadersInit = {}
  if (token) {
    (headers as Record<string, string>)['Authorization'] = `Bearer ${token}`
  }
  const res = await fetch(`${LIBRARY_BASE}/books`, {
    method: 'POST',
    headers,
    body: form,
  })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error(data.detail ?? 'Upload failed')
  }
  return res.json()
}

export async function listBooks(params?: {
  skip?: number
  limit?: number
  status?: string
}): Promise<BookListResponse> {
  const sp = new URLSearchParams()
  if (params?.skip != null) sp.set('skip', String(params.skip))
  if (params?.limit != null) sp.set('limit', String(params.limit))
  if (params?.status != null) sp.set('status', params.status)
  const q = sp.toString()
  const res = await libraryFetch(`/books${q ? `?${q}` : ''}`)
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error(data.detail ?? 'Failed to list books')
  }
  return res.json()
}

export async function getBook(bookId: string): Promise<BookDetailResponse> {
  const res = await libraryFetch(`/books/${bookId}`)
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error(data.detail ?? 'Book not found')
  }
  return res.json()
}

export async function deleteBook(bookId: string): Promise<void> {
  const res = await libraryFetch(`/books/${bookId}`, { method: 'DELETE' })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error(data.detail ?? 'Delete failed')
  }
}

// Ask a question about a book (semantic search in Qdrant)
export interface ChunkScore {
  text: string
  score: number
}

export interface AskResponse {
  chunks: ChunkScore[]
}

export async function askBook(
  bookId: string,
  question: string
): Promise<AskResponse> {
  const res = await libraryFetch(`/books/${bookId}/ask`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question }),
  })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error(data.detail ?? 'Search failed')
  }
  return res.json()
}

// Diary API
export async function diaryFetch(
  path: string,
  options: RequestInit = {}
): Promise<Response> {
  const token = getToken()
  const headers: HeadersInit = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string>),
  }
  if (token) {
    (headers as Record<string, string>)['Authorization'] = `Bearer ${token}`
  }
  return fetch(`${DIARY_BASE}${path}`, { ...options, headers })
}

export interface SetupResponse {
  avatar_urls: string[]
  events: string[]
}

export async function diarySetup(bookId: string, characterId: string): Promise<SetupResponse> {
  const res = await diaryFetch('/setup', {
    method: 'POST',
    body: JSON.stringify({ book_id: bookId, character_id: characterId }),
  })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error(data.detail ?? 'Setup failed')
  }
  return res.json()
}

export interface GenerateResponse {
  diary_id: string
  entry_id?: string
}

export async function diaryGenerate(params: {
  book_id: string
  character_id: string
  avatar_id?: string
  settings?: { tone?: string; style?: string; num_entries?: number }
  events_override?: string[]
}): Promise<GenerateResponse> {
  const res = await diaryFetch('/generate', {
    method: 'POST',
    body: JSON.stringify(params),
  })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error(data.detail ?? 'Generate failed')
  }
  return res.json()
}

export interface DiaryEntryResponse {
  id: string
  order_index: number
  event_title: string
  text_content: string | null
  image_url: string | null
  status: string
}

export interface DiaryDetailResponse {
  id: string
  user_id: string
  book_id: string
  character_id: string
  character_name?: string | null
  character_avatar_url?: string | null
  visual_reference_id: string | null
  settings: Record<string, unknown> | null
  status: string
  created_at: string
  updated_at: string
  entries: DiaryEntryResponse[]
}

export async function getDiary(diaryId: string): Promise<DiaryDetailResponse> {
  const res = await diaryFetch(`/${diaryId}`)
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error(data.detail ?? 'Diary not found')
  }
  return res.json()
}

export async function regenerateDiaryEntry(diaryId: string, entryId: string): Promise<void> {
  const res = await diaryFetch(`/${diaryId}/regenerate/${entryId}`, {
    method: 'PUT',
  })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error(data.detail ?? 'Regenerate failed')
  }
}

export async function createDiaryEntry(params: {
  book_id: string
  character_id: string
}): Promise<GenerateResponse> {
  const res = await diaryFetch('/generate', {
    method: 'POST',
    body: JSON.stringify(params),
  })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error(data.detail ?? 'Create entry failed')
  }
  return res.json()
}

export async function findOrCreateDiary(params: {
  book_id: string
  character_id: string
  avatar_id?: string
  settings?: { tone?: string; style?: string; num_entries?: number }
}): Promise<GenerateResponse> {
  const res = await diaryFetch('/find-or-create', {
    method: 'POST',
    body: JSON.stringify(params),
  })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error(data.detail ?? 'Find or create diary failed')
  }
  return res.json()
}
