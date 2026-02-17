import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Upload, BookOpen, Loader2 } from 'lucide-react'
import { useAuth } from '@/hooks/useAuth'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { uploadBook, listBooks, type BookListItem } from '@/lib/api'

const ACCEPT_EPUB = '.epub'

export function DashboardPage() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [uploadSuccessKey, setUploadSuccessKey] = useState(0)

  const { data: booksData, isLoading: booksLoading } = useQuery({
    queryKey: ['books'],
    queryFn: () => listBooks({ limit: 50 }),
  })

  const uploadMutation = useMutation({
    mutationFn: (file: File) => uploadBook(file),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['books'] })
      setSelectedFile(null)
      setUploadSuccessKey((k) => k + 1)
    },
  })

  const handleLogout = () => {
    logout()
    navigate('/login', { replace: true })
  }

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) {
      setSelectedFile(null)
      return
    }
    if (!file.name.toLowerCase().endsWith('.epub')) {
      setSelectedFile(null)
      e.target.value = ''
      return
    }
    setSelectedFile(file)
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!selectedFile) return
    uploadMutation.mutate(selectedFile)
  }

  const statusLabel = (status: string) => {
    switch (status) {
      case 'uploaded':
        return 'Загружена'
      case 'processing':
        return 'Обработка'
      case 'ready':
        return 'Готова'
      case 'failed':
        return 'Ошибка'
      default:
        return status
    }
  }

  return (
    <div className="min-h-screen p-6">
      <div className="mx-auto max-w-2xl space-y-6">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Дашборд</CardTitle>
            </div>
            <Button variant="outline" onClick={handleLogout}>
              Выйти
            </Button>
          </CardHeader>
          <CardContent>
            {user && (
              <p className="text-muted-foreground">
                Вы вошли как <strong>{user.email}</strong> (id: {user.id}).
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Upload className="size-5" />
              Загрузка книги
            </CardTitle>
            <CardDescription>
              Загрузите файл в формате .epub. После загрузки книга будет обработана: извлечение текста, разбиение на фрагменты и определение персонажей.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="flex flex-col gap-2">
                <Input
                  key={uploadSuccessKey}
                  type="file"
                  accept={ACCEPT_EPUB}
                  onChange={handleFileChange}
                  className="cursor-pointer"
                />
                {selectedFile && (
                  <p className="text-sm text-muted-foreground">
                    Выбран файл: {selectedFile.name}
                  </p>
                )}
              </div>
              {uploadMutation.isError && (
                <p className="text-sm text-destructive">
                  {uploadMutation.error instanceof Error
                    ? uploadMutation.error.message
                    : 'Ошибка загрузки'}
                </p>
              )}
              {uploadMutation.isSuccess && uploadMutation.data && (
                <p className="text-sm text-green-600 dark:text-green-400">
                  Книга загружена (id: {uploadMutation.data.book_id}). Статус: {uploadMutation.data.status}.
                </p>
              )}
              <Button
                type="submit"
                disabled={!selectedFile || uploadMutation.isPending}
              >
                {uploadMutation.isPending ? (
                  <>
                    <Loader2 className="size-4 animate-spin" />
                    Загрузка…
                  </>
                ) : (
                  'Загрузить'
                )}
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <BookOpen className="size-5" />
              Мои книги
            </CardTitle>
            <CardDescription>
              Список загруженных книг и их статус обработки.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {booksLoading ? (
              <p className="flex items-center gap-2 text-muted-foreground">
                <Loader2 className="size-4 animate-spin" />
                Загрузка списка…
              </p>
            ) : booksData?.items.length ? (
              <ul className="space-y-2">
                {booksData.items.map((book: BookListItem) => (
                  <li
                    key={book.id}
                    className="flex items-center justify-between rounded-md border px-3 py-2 text-sm"
                  >
                    <Link
                      to={`/books/${book.id}`}
                      className="truncate flex-1 min-w-0 hover:underline"
                    >
                      {book.title || 'Без названия'} — {book.author || 'Не указан'}
                    </Link>
                    <span className="shrink-0 text-muted-foreground ml-2">
                      {statusLabel(book.status)}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-muted-foreground">
                Пока нет загруженных книг.
              </p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
