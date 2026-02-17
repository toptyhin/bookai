import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useMutation, useQuery } from '@tanstack/react-query'
import { ArrowLeft, BookHeart, Loader2, MessageCircle, Send } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { getBook, askBook, diarySetup, findOrCreateDiary, type CharacterPreview } from '@/lib/api'

function statusLabel(status: string) {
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

export function BookDetailPage() {
  const { bookId } = useParams<{ bookId: string }>()
  const navigate = useNavigate()
  const [question, setQuestion] = useState('')
  const [selectedCharacterId, setSelectedCharacterId] = useState<string>('')

  const { data: book, isLoading: bookLoading, error: bookError } = useQuery({
    queryKey: ['book', bookId],
    queryFn: () => getBook(bookId!),
    enabled: !!bookId,
  })

  const askMutation = useMutation({
    mutationFn: (q: string) => askBook(bookId!, q),
  })

  const diaryNavigateMutation = useMutation({
    mutationFn: async (characterId: string) => {
      // Setup: trigger avatar generation if needed and get events
      try {
        await diarySetup(bookId!, characterId)
      } catch {
        // Proceed even if setup fails (e.g. avatar will generate later)
      }
      // Find or create diary without generating entries
      const { diary_id } = await findOrCreateDiary({
        book_id: bookId!,
        character_id: characterId,
      })
      return diary_id
    },
    onSuccess: (diaryId) => {
      navigate(`/diary/${diaryId}`)
    },
  })

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    const q = question.trim()
    if (!q) return
    askMutation.mutate(q)
  }

  if (!bookId) {
    return (
      <div className="min-h-screen p-6">
        <p className="text-muted-foreground">Не указана книга.</p>
        <Button variant="link" onClick={() => navigate('/')}>
          На дашборд
        </Button>
      </div>
    )
  }

  if (bookLoading || !book) {
    return (
      <div className="min-h-screen p-6 flex items-center justify-center">
        <Loader2 className="size-8 animate-spin text-muted-foreground" />
      </div>
    )
  }

  if (bookError) {
    return (
      <div className="min-h-screen p-6">
        <p className="text-destructive">
          {bookError instanceof Error ? bookError.message : 'Ошибка загрузки книги'}
        </p>
        <Button variant="link" onClick={() => navigate('/')}>
          На дашборд
        </Button>
      </div>
    )
  }

  const canAsk = book.status === 'ready'
  const hasCharacters = book.characters && book.characters.length > 0
  const canCreateDiary = book.status === 'ready' && hasCharacters

  return (
    <div className="min-h-screen p-6">
      <div className="mx-auto max-w-2xl space-y-6">
        <Button
          variant="ghost"
          size="sm"
          className="gap-1 -ml-2"
          onClick={() => navigate('/')}
        >
          <ArrowLeft className="size-4" />
          К списку книг
        </Button>

        <Card>
          <CardHeader>
            <CardTitle>{book.title || 'Без названия'}</CardTitle>
            <CardDescription>
              {book.author || 'Не указан'} · {statusLabel(book.status)}
            </CardDescription>
          </CardHeader>
        </Card>

        {canCreateDiary && (
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <BookHeart className="size-5" />
                Дневник персонажа
              </CardTitle>
              <CardDescription>
                Выберите персонажа и создайте дневник от его лица — ИИ сгенерирует записи по ключевым событиям книги.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div>
                <label className="text-sm font-medium mb-2 block">Персонаж</label>
                <select
                  value={selectedCharacterId}
                  onChange={(e) => setSelectedCharacterId(e.target.value)}
                  className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                >
                  <option value="">— выберите —</option>
                  {book.characters!.map((c: CharacterPreview) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </div>
              {diaryNavigateMutation.isError && (
                <p className="text-sm text-destructive">
                  {diaryNavigateMutation.error instanceof Error
                    ? diaryNavigateMutation.error.message
                    : 'Ошибка перехода в дневник'}
                </p>
              )}
              <Button
                disabled={!selectedCharacterId || diaryNavigateMutation.isPending}
                onClick={() => diaryNavigateMutation.mutate(selectedCharacterId)}
                className="gap-1"
              >
                {diaryNavigateMutation.isPending ? (
                  <>
                    <Loader2 className="size-4 animate-spin" />
                    Загрузка…
                  </>
                ) : (
                  <>
                    <BookHeart className="size-4" />
                    Перейти в дневник
                  </>
                )}
              </Button>
            </CardContent>
          </Card>
        )}

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <MessageCircle className="size-5" />
              Вопрос по книге
            </CardTitle>
            <CardDescription>
              Задайте вопрос — сервис найдёт наиболее релевантные фрагменты текста по смыслу.
              {!canAsk && ' Доступно только для книг со статусом «Готова».'}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="flex gap-2">
                <Input
                  placeholder="Например: где главный герой впервые встречает возлюбленную?"
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  disabled={!canAsk}
                  className="flex-1"
                />
                <Button
                  type="submit"
                  disabled={!canAsk || !question.trim() || askMutation.isPending}
                  className="gap-1"
                >
                  {askMutation.isPending ? (
                    <Loader2 className="size-4 animate-spin" />
                  ) : (
                    <>
                      <Send className="size-4" />
                      Спросить
                    </>
                  )}
                </Button>
              </div>
              {askMutation.isError && (
                <p className="text-sm text-destructive">
                  {askMutation.error instanceof Error
                    ? askMutation.error.message
                    : 'Ошибка поиска'}
                </p>
              )}
            </form>

            {askMutation.data && (
              <div className="mt-6 space-y-4">
                <h3 className="text-sm font-medium text-muted-foreground">
                  Найденные фрагменты ({askMutation.data.chunks.length})
                </h3>
                <ul className="space-y-3">
                  {askMutation.data.chunks.map((chunk, i) => (
                    <li
                      key={i}
                      className="rounded-lg border bg-muted/40 p-3 text-sm"
                    >
                      <p className="text-muted-foreground text-xs mb-1">
                        Релевантность: {(chunk.score * 100).toFixed(0)}%
                      </p>
                      <p className="whitespace-pre-wrap">{chunk.text}</p>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
